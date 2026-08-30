"""Forced engine-runtime install dialog (SelfServe P1-B6, KISS gate).

The integrity gate refuses to open the main UI while a venv-backed engine
has no runtime variant installed. This dialog runs the embedded-uv install
with live progress, auto-selects the recommended variant (switchable),
offers retry on failure and never silently skips.
"""

from __future__ import annotations

import logging
import threading

from PyQt6.QtCore import QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)

from livetranslate.core.i18n import t

log = logging.getLogger("LiveTranslate.RuntimeGate")

# Rough installed sizes per variant (uncompressed); shown as a hint only.
_VARIANT_SIZE_HINT = {"cpu": "1.5 GB", "cu126": "4.5 GB"}


class RuntimeInstallDialog(QDialog):
    """Blocking install dialog: auto-detected (switchable) variant + progress."""

    _progress_signal = pyqtSignal(str)

    def __init__(self, variant: str, mirror: str = "auto", parent=None):
        super().__init__(parent)
        self.setWindowTitle(t("runtime_gate_title"))
        self.setMinimumWidth(520)
        self._variants = ("cpu", "cu126")
        self._mirror = mirror
        self._ok = False
        self._error = ""
        self._thread: threading.Thread | None = None

        layout = QVBoxLayout(self)
        intro = QLabel(
            t("runtime_gate_intro").format(
                variant=variant, size=_VARIANT_SIZE_HINT.get(variant, "?")
            )
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        # Switchable target variant: auto-detected default, user may pick.
        row = QHBoxLayout()
        row.addWidget(QLabel(t("runtime_variant")))
        self._variant_combo = QComboBox()
        for v in self._variants:
            self._variant_combo.addItem(f"{v} ({_VARIANT_SIZE_HINT.get(v, '?')})", v)
        idx = self._variant_combo.findData(variant)
        self._variant_combo.setCurrentIndex(max(idx, 0))
        row.addWidget(self._variant_combo, 1)
        layout.addLayout(row)

        self._status = QLabel(t("runtime_gate_starting"))
        self._status.setWordWrap(True)
        layout.addWidget(self._status)

        self._bar = QProgressBar()
        self._bar.setRange(0, 0)  # indeterminate while the install runs
        self._bar.hide()
        layout.addWidget(self._bar)

        buttons = QHBoxLayout()
        self._retry_btn = QPushButton(t("runtime_gate_retry"))
        self._retry_btn.clicked.connect(self._start_install)
        self._retry_btn.hide()
        buttons.addWidget(self._retry_btn)
        buttons.addStretch(1)
        self._quit_btn = QPushButton(t("runtime_gate_quit"))
        self._quit_btn.clicked.connect(self.reject)
        buttons.addWidget(self._quit_btn)
        layout.addLayout(buttons)

        self._progress_signal.connect(self._on_progress)
        QTimer.singleShot(100, self._start_install)

    def _start_install(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._retry_btn.hide()
        self._error = ""
        self._status.setText(t("runtime_gate_starting"))
        self._bar.setRange(0, 0)
        self._bar.show()
        variant = self._variant_combo.currentData()
        self._variant_combo.setEnabled(False)

        def _run() -> None:
            from livetranslate.core.uv_runner import install_variant
            from livetranslate.core.version import app_version

            try:
                install_variant(
                    variant,
                    app_version=app_version(),
                    pypi_mirror=self._mirror,
                    progress_cb=self._progress_signal.emit,
                )
                self._ok = True
                self._progress_signal.emit("__done__")
            except Exception as exc:  # UvRunnerError etc. -> visible retry
                log.error("runtime install failed: %s", exc)
                self._error = str(exc)[-400:]
                self._progress_signal.emit("__failed__")

        self._thread = threading.Thread(target=_run, daemon=True)
        self._thread.start()

    def _on_progress(self, message: str) -> None:
        if message == "__done__":
            self.accept()
            return
        if message == "__failed__":
            self._status.setText(
                t("runtime_gate_failed").format(error=self._error)
                + "\n"
                + t("runtime_gate_full_package")
            )
            self._retry_btn.show()
            self._bar.hide()
            return
        # Live stage text + a bounded busy bar once pip installs (the heavy,
        # bounded part) — a real progress readout rather than a silent label.
        self._status.setText(message)
        if any(k in message.lower() for k in ("pip install", "installing", "wheels")):
            self._bar.setRange(0, 0)
