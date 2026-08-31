"""First-launch wizard (plan §5.1): recognition/target language + download-source
defaults. It is purely an *environment-setup* dialog: it does NOT collect the
LLM translation config (that is prompted at runtime by the overlay 'translation'
guide when no model is configured or it fails). One write path (`save_first_run`).

Model download is NOT this dialog's job: it writes the chosen hub/proxy/mirror
into settings, and the unified missing-model check that follows feeds them to
`ModelDownloadDialog`.
"""

from __future__ import annotations

import logging

from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from livetranslate.core.i18n import LANGUAGES, get_lang, t
from livetranslate.core.settings import save_user_settings

log = logging.getLogger("LiveTranslate.Wizard")


class FirstRunWizard(QDialog):
    """Single first-launch dialog: languages + download-source defaults."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("window_setup"))
        self.setMinimumWidth(560)
        self.setMinimumHeight(420)

        layout = QVBoxLayout(self)
        layout.addWidget(self._build_language_page(), 1)
        layout.addWidget(self._build_advanced_group())
        layout.addStretch(1)

        nav = QHBoxLayout()
        self._skip_btn = QPushButton(t("wizard_skip"))
        self._skip_btn.clicked.connect(self._accept_skipped)
        nav.addWidget(self._skip_btn)
        nav.addStretch(1)
        self._start_btn = QPushButton(t("wizard_finish"))
        self._start_btn.clicked.connect(self._accept_start)
        nav.addWidget(self._start_btn)
        layout.addLayout(nav)

        self._skipped = False

    # -- pages -----------------------------------------------------------------

    def _build_language_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        intro = QLabel(t("wizard_lang_intro"))
        intro.setWordWrap(True)
        layout.addWidget(intro)

        form = QFormLayout()
        self._source_lang = QComboBox()
        self._source_lang.addItem(t("wizard_lang_auto"), "auto")
        for code, name in LANGUAGES:
            if code == "auto":
                continue
            self._source_lang.addItem(name, code)
        form.addRow(t("wizard_source_lang"), self._source_lang)

        self._target_lang = QComboBox()
        for code, name in LANGUAGES:
            if code == "auto":
                continue
            self._target_lang.addItem(name, code)
        default_target = "zh" if get_lang() == "zh" else "en"
        idx = self._target_lang.findData(default_target)
        if idx >= 0:
            self._target_lang.setCurrentIndex(idx)
        form.addRow(t("wizard_target_lang"), self._target_lang)
        layout.addLayout(form)
        layout.addStretch(1)
        return page

    def _build_advanced_group(self) -> QWidget:
        """Download source / proxy / mirror, collapsed by default with sane
        language-aware defaults: zh -> modelscope + tsinghua pypi + nju torch;
        en -> huggingface + official pypi + official torch."""
        group = QGroupBox(t("wizard_advanced"))
        group.setCheckable(True)
        group.setChecked(False)  # collapsed: ordinary users never need these
        group.toggled.connect(self._on_advanced_toggled)
        self._advanced_group = group

        zh = get_lang() == "zh"
        outer = QVBoxLayout(group)
        form = QFormLayout()
        self._hub_combo = QComboBox()
        self._hub_combo.addItems([t("hub_modelscope_full"), t("hub_huggingface_full")])
        self._hub_combo.setCurrentIndex(0 if zh else 1)
        form.addRow(t("group_download_source"), self._hub_combo)

        self._proxy_mode = QComboBox()
        self._proxy_mode.addItems([t("proxy_none"), t("proxy_system"), t("proxy_custom")])
        self._proxy_mode.setCurrentIndex(1)  # follow the system proxy by default
        self._proxy_mode.currentIndexChanged.connect(self._on_proxy_mode_changed)
        self._proxy_url = QLineEdit()
        self._proxy_url.setPlaceholderText("http://127.0.0.1:7890")
        self._proxy_url.setEnabled(False)
        form.addRow(t("label_proxy"), self._proxy_mode)
        form.addRow(t("label_proxy_url"), self._proxy_url)

        # Optional pypi / torch mirror sources for the env-fill download.
        self._pypi_mirror_combo = QComboBox()
        self._pypi_mirror_combo.addItem(t("runtime_mirror_auto"), "auto")
        for _mirror, _label in (
            ("official", t("runtime_mirror_official")),
            ("tsinghua", t("runtime_mirror_tsinghua")),
            ("aliyun", t("runtime_mirror_aliyun")),
            ("nju", t("runtime_mirror_nju")),
            ("ustc", t("runtime_mirror_ustc")),
        ):
            self._pypi_mirror_combo.addItem(_label, _mirror)
        self._pypi_mirror_combo.setCurrentIndex(
            self._pypi_mirror_combo.findData("tsinghua" if zh else "official")
        )
        form.addRow(t("label_pypi_mirror"), self._pypi_mirror_combo)

        self._torch_mirror_combo = QComboBox()
        self._torch_mirror_combo.addItem(t("torch_mirror_official"), "official")
        self._torch_mirror_combo.addItem(t("torch_mirror_nju"), "nju")
        self._torch_mirror_combo.setCurrentIndex(
            self._torch_mirror_combo.findData("nju" if zh else "official")
        )
        form.addRow(t("label_torch_mirror"), self._torch_mirror_combo)
        outer.addLayout(form)

        # Show the fields the instant the collapsed group is expanded.
        group.setVisible(True)
        return group

    def _on_advanced_toggled(self, checked: bool) -> None:
        self._proxy_url.setEnabled(checked and self._proxy_mode.currentIndex() == 2)
        log.info("Advanced download defaults %s", "expanded" if checked else "collapsed")

    def _on_proxy_mode_changed(self, index: int) -> None:
        self._proxy_url.setEnabled(self._advanced_group_checked() and index == 2)

    def _advanced_group_checked(self) -> bool:
        return bool(self._advanced_group.isChecked())

    # -- flow --------------------------------------------------------------------

    def _accept_start(self) -> None:
        self._skipped = False
        self.accept()

    def _accept_skipped(self) -> None:
        self._skipped = True
        self.accept()

    # -- result --------------------------------------------------------------------

    def data(self) -> dict:
        """Collected answers: source/target languages + download-source defaults."""
        return {
            "source_language": self._source_lang.currentData(),
            "target_language": self._target_lang.currentData(),
            "skipped": self._skipped,
            "hub": "ms" if self._hub_combo.currentIndex() == 0 else "hf",
            "download_proxy": self._download_proxy(),
            "pypi_mirror": self._pypi_mirror_combo.currentData(),
            "torch_mirror": self._torch_mirror_combo.currentData(),
        }

    def _download_proxy(self) -> str:
        index = self._proxy_mode.currentIndex()
        if index == 1:
            return "system"
        if index == 2:
            return self._proxy_url.text().strip() or "system"
        return "none"

    def save_first_run(self) -> dict:
        """The single settings write path for first launch (§5.1).

        Persists languages + engine/VAD defaults the later missing-model check
        needs. Deliberately writes NO translation models — the LLM config is
        asked for at runtime, not in the setup wizard.
        """
        answers = self.data()
        settings = {
            "hub": answers["hub"],
            "download_proxy": answers["download_proxy"],
            "engine_runtime": {
                "variant": "auto",
                "mirror": answers["pypi_mirror"],
                "torch_mirror": answers["torch_mirror"],
            },
            "asr_engine": "funasr",
            "funasr_model": "sensevoice-small",
            "vad_mode": "silero",
            "vad_threshold": 0.3,
            "energy_threshold": 0.02,
            "min_speech_duration": 1.0,
            "max_speech_duration": 8.0,
            "silence_mode": "auto",
            "silence_duration": 0.8,
            "asr_language": answers["source_language"],
            "target_language": answers["target_language"],
        }
        save_user_settings(settings)
        log.info("First-run settings saved (engine=funasr, hub=%s)", answers["hub"])
        return settings
