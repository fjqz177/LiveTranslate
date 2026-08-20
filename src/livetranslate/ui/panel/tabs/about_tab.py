"""About tab (关于): version, update channel, project links, license
and the changelog (plan §3.2 item 7).
"""

from __future__ import annotations

import threading

from PyQt6.QtCore import Qt, QUrl, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QDesktopServices, QFont
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
)

from livetranslate.core.i18n import t
from livetranslate.core.version import app_version
from livetranslate.ui.dialogs import _load_latest_changelog
from livetranslate.ui.panel._tab_base import TabBase

PROJECT_URL = "https://github.com/fjqz177/LiveTranslate"
ISSUES_URL = f"{PROJECT_URL}/issues"


def _portable_update_available() -> bool:
    """The sidecar-based in-place update exists only in the portable zip."""
    import sys
    from pathlib import Path

    if not getattr(sys, "frozen", False):
        return False
    root = Path(sys.executable).resolve().parent.parent
    return (root / "tools" / "update_sidecar.exe").exists()


class AboutTab(TabBase):
    # kind, payload (UpdateInfo for "new", detail str otherwise)
    update_result = pyqtSignal(str, object)
    apply_ready = pyqtSignal(str)  # staging dir, verified + unpacked
    apply_failed = pyqtSignal(str)

    def __init__(self, panel):
        super().__init__(panel)
        layout = QVBoxLayout(self)

        name = QLabel(f"LiveTranslate  ·  {t('about_version').format(version=app_version())}")
        name.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        layout.addWidget(name)
        desc = QLabel(t("about_desc"))
        desc.setWordWrap(True)
        layout.addWidget(desc)

        # -- Updates --
        update_group = QGroupBox(t("group_update"))
        update_layout = QHBoxLayout(update_group)
        update_layout.addWidget(QLabel(t("label_update_channel")))
        self._update_channel = QComboBox()
        self._update_channel.addItem(t("update_channel_stable"), "stable")
        self._update_channel.addItem(t("update_channel_beta"), "beta")
        stored = self.settings.get("update_channel", "stable")
        idx = self._update_channel.findData(stored)
        self._update_channel.setCurrentIndex(max(idx, 0))
        self._update_channel.currentIndexChanged.connect(self.auto_save)
        update_layout.addWidget(self._update_channel)
        update_layout.addStretch(1)
        self._check_btn = QPushButton(t("btn_check_update"))
        self._check_btn.clicked.connect(self._check_update)
        self.update_result.connect(self._on_update_result)
        self.apply_ready.connect(self._on_apply_ready)
        self.apply_failed.connect(self._on_apply_failed)
        update_layout.addWidget(self._check_btn)
        layout.addWidget(update_group)

        # -- Links --
        links_group = QGroupBox(t("group_links"))
        links_layout = QHBoxLayout(links_group)
        repo_btn = QPushButton(t("btn_open_repo"))
        repo_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(PROJECT_URL)))
        links_layout.addWidget(repo_btn)
        issues_btn = QPushButton(t("btn_open_issues"))
        issues_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(ISSUES_URL)))
        links_layout.addWidget(issues_btn)
        links_layout.addStretch(1)
        layout.addWidget(links_group)

        # -- License & privacy --
        license_group = QGroupBox(t("group_license"))
        license_layout = QVBoxLayout(license_group)
        license_label = QLabel(t("about_license_text"))
        license_label.setWordWrap(True)
        license_label.setTextInteractionFlags(
            license_label.textInteractionFlags() | Qt.TextInteractionFlag.TextSelectableByMouse
        )
        license_layout.addWidget(license_label)
        layout.addWidget(license_group)

        # -- Changelog --
        cl_group = QGroupBox(t("group_changelog"))
        cl_layout = QVBoxLayout(cl_group)
        _, html = _load_latest_changelog()
        browser = QTextBrowser()
        browser.setOpenExternalLinks(True)
        browser.setHtml(html)
        cl_layout.addWidget(browser)
        layout.addWidget(cl_group, 1)

    def collect(self):
        self.settings["update_channel"] = self._update_channel.currentData()

    def _check_update(self):
        """§4.9: fetch latest.json + detached Ed25519 signature, verify,
        compare — all off the UI thread."""
        from livetranslate.core.updater import (
            UPDATE_MANIFEST_URL,
            fetch_and_check,
            release_public_key,
        )

        public_key = release_public_key()
        if public_key is None:
            QMessageBox.information(
                self,
                t("btn_check_update"),
                t("update_check_failed").format(detail="public key not bundled"),
            )
            return
        channel = self.settings.get("update_channel", "stable")
        self._check_btn.setEnabled(False)
        self._check_btn.setText(t("checking_update"))

        def _run() -> None:
            import sys

            from livetranslate.core.paths import is_portable
            from livetranslate.core.updater import platform_tag

            # Only packaged builds may self-tag the portable channel: it drives
            # the sidecar swap, which dev runs lack. (The install-vs-portable
            # channel split itself is pending the C4 updater regression.)
            portable = is_portable() and getattr(sys, "frozen", False)
            tag = platform_tag() + ("-portable" if portable else "")
            result = fetch_and_check(
                UPDATE_MANIFEST_URL, public_key, app_version(), channel, tag=tag
            )
            payload: object = result.info if result.kind == "new" and result.info else result.detail
            self.update_result.emit(result.kind, payload)

        threading.Thread(target=_run, daemon=True).start()

    @pyqtSlot(str, object)
    def _on_update_result(self, kind: str, payload: object) -> None:
        self._check_btn.setEnabled(True)
        self._check_btn.setText(t("btn_check_update"))
        if kind == "new":
            from livetranslate.core.updater import UpdateInfo

            info = payload if isinstance(payload, UpdateInfo) else None
            if info is None:
                return
            channel_label = (
                t("update_channel_beta") if info.channel == "beta" else t("update_channel_stable")
            )
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Icon.Information)
            box.setWindowTitle(t("update_available_title"))
            box.setText(
                t("update_available_msg").format(
                    version=info.version,
                    channel=channel_label,
                    notes=info.notes or "—",
                    url=info.url,
                )
            )
            install_btn = None
            if _portable_update_available():
                install_btn = box.addButton(
                    t("update_download_install"), QMessageBox.ButtonRole.AcceptRole
                )
            open_btn = box.addButton(t("update_open_download"), QMessageBox.ButtonRole.ActionRole)
            box.addButton(QMessageBox.StandardButton.Close)
            box.exec()
            clicked = box.clickedButton()
            if install_btn is not None and clicked is install_btn:
                self._download_and_apply(info)
            elif clicked is open_btn:
                QDesktopServices.openUrl(QUrl(info.url))
        elif kind == "uptodate":
            QMessageBox.information(
                self,
                t("btn_check_update"),
                t("update_uptodate").format(version=app_version()),
            )
        elif kind == "none":
            QMessageBox.information(
                self,
                t("btn_check_update"),
                t("update_not_available").format(version=app_version()),
            )
        else:
            QMessageBox.warning(
                self,
                t("btn_check_update"),
                t("update_check_failed").format(detail=str(payload)),
            )

    def _download_and_apply(self, info) -> None:
        """Portable channel: stream -> verify -> unpack in the background,
        then hand the swap over to the sidecar."""
        import sys
        from pathlib import Path

        from livetranslate.core.updater import download_and_unpack

        root = Path(sys.executable).resolve().parent.parent
        self._check_btn.setEnabled(False)
        self._check_btn.setText(t("update_downloading"))

        def _run() -> None:
            try:
                staging = download_and_unpack(info, root)
                self.apply_ready.emit(str(staging))
            except Exception as e:
                self.apply_failed.emit(str(e))

        threading.Thread(target=_run, daemon=True).start()

    @pyqtSlot(str)
    def _on_apply_ready(self, staging_dir: str) -> None:
        import os
        import secrets
        import subprocess
        import sys
        from pathlib import Path

        from livetranslate.updater.swap import write_checksums

        root = Path(sys.executable).resolve().parent.parent
        app_dir = Path(sys.executable).resolve().parent
        staging = Path(staging_dir)
        new_dir = staging / app_dir.name
        sidecar = root / "tools" / "update_sidecar.exe"
        # SEC-6: one-time token + full-tree checksum manifest written right
        # after unpacking; the sidecar re-verifies before the swap (closes
        # the verify→swap TOCTOU window against staged tampering).
        token = secrets.token_hex(16)
        checksums = staging / "checksums.json"
        try:
            write_checksums(new_dir, checksums)
        except OSError as e:
            self._on_apply_failed(f"failed to build checksum manifest: {e}")
            return
        cmd = [
            str(sidecar),
            "--protocol",
            "2",
            "--token",
            token,
            "--app-dir",
            str(app_dir),
            "--new-dir",
            str(new_dir),
            "--wait-pid",
            str(os.getpid()),
            "--restart",
            str(app_dir / Path(sys.executable).name),
            "--checksums",
            str(checksums),
        ]
        creationflags = getattr(subprocess, "DETACHED_PROCESS", 0) if os.name == "nt" else 0
        subprocess.Popen(cmd, cwd=str(root), creationflags=creationflags, close_fds=True)
        QApplication.quit()

    @pyqtSlot(str)
    def _on_apply_failed(self, detail: str) -> None:
        self._check_btn.setEnabled(True)
        self._check_btn.setText(t("btn_check_update"))
        QMessageBox.warning(
            self,
            t("btn_check_update"),
            t("update_download_failed").format(detail=detail),
        )
