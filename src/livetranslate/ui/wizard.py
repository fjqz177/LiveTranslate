"""First-launch wizard (plan §5.1): languages + translation API (+ advanced).

Merges the old business (languages + translation service) and setup
(hub/proxy) dialogs into one `FirstRunWizard`: two pages the user actually
knows about — recognition language, target language and translation service —
plus a collapsed "advanced" group holding download source / proxy defaults.
Skippable at both steps.

Model download is NOT this dialog's job: it writes the chosen hub/proxy into
settings, and the unified missing-model check that follows feeds them to
`ModelDownloadDialog`. The wizard only persists configuration — exactly one
write path (`save_first_run`).
"""

from __future__ import annotations

import logging
import threading

from PyQt6.QtCore import pyqtSignal, pyqtSlot
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from livetranslate.core.i18n import LANGUAGES, get_lang, t
from livetranslate.core.settings import save_user_settings

log = logging.getLogger("LiveTranslate.Wizard")

# (label, api_base, model) templates for the well-known providers.
_PROVIDERS = (
    ("DeepSeek", "https://api.deepseek.com/v1", "deepseek-chat"),
    (t("wizard_provider_qwen"), "https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen-plus"),
    ("OpenAI", "https://api.openai.com/v1", "gpt-4o-mini"),
    ("Ollama", "http://127.0.0.1:11434/v1", "qwen2.5:7b"),
    (t("wizard_provider_custom"), "", ""),
)


class FirstRunWizard(QDialog):
    """Single first-launch dialog: languages, translation, advanced defaults."""

    test_finished = pyqtSignal(bool, str)  # (ok, detail) from the probe thread

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("window_setup"))
        self.setMinimumWidth(560)
        self.setMinimumHeight(420)

        layout = QVBoxLayout(self)
        self._stack = QStackedWidget()
        layout.addWidget(self._stack, 1)
        self._stack.addWidget(self._build_language_page())
        self._stack.addWidget(self._build_translation_page())
        self._stack.setCurrentIndex(0)

        # Advanced (collapsible) download source / proxy defaults: ordinary
        # users never touch these, so they ship closed with sane values.
        layout.addWidget(self._build_advanced_group())

        nav = QHBoxLayout()
        self._back_btn = QPushButton(t("wizard_back"))
        self._back_btn.clicked.connect(lambda: self._stack.setCurrentIndex(0))
        self._back_btn.setEnabled(False)
        nav.addWidget(self._back_btn)
        nav.addStretch(1)
        self._skip_btn = QPushButton(t("wizard_skip"))
        self._skip_btn.clicked.connect(self._accept_skipped)
        nav.addWidget(self._skip_btn)
        self._next_btn = QPushButton(t("wizard_next"))
        self._next_btn.clicked.connect(self._go_next)
        nav.addWidget(self._next_btn)
        layout.addLayout(nav)

        self._skipped = False
        self._translation: dict[str, str] | None = None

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

    def _build_translation_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        intro = QLabel(t("wizard_api_intro"))
        intro.setWordWrap(True)
        layout.addWidget(intro)
        # Manage expectations: tell the user the model download + engine install are next.
        preview = QLabel(t("wizard_env_preview"))
        preview.setWordWrap(True)
        preview.setStyleSheet("color: #9AA3B2;")
        layout.addWidget(preview)

        form = QFormLayout()
        self._provider = QComboBox()
        for label, _base, _model in _PROVIDERS:
            self._provider.addItem(label)
        self._provider.currentIndexChanged.connect(self._on_provider_changed)
        form.addRow(t("wizard_provider"), self._provider)

        self._api_base = QLineEdit()
        self._api_key = QLineEdit()
        self._api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self._model = QLineEdit()
        form.addRow(t("wizard_api_base"), self._api_base)
        form.addRow(t("wizard_api_key"), self._api_key)
        form.addRow(t("wizard_model"), self._model)
        layout.addLayout(form)

        self._test_btn = QPushButton(t("wizard_test_connection"))
        self._test_btn.clicked.connect(self._test_connection)
        layout.addWidget(self._test_btn)
        self._test_result = QLabel("")
        self._test_result.setWordWrap(True)
        layout.addWidget(self._test_result)
        layout.addStretch(1)
        self._on_provider_changed(0)
        return page

    def _build_advanced_group(self) -> QWidget:
        """Download source / proxy, collapsed by default with sane values."""
        group = QGroupBox(t("wizard_advanced"))
        group.setCheckable(True)
        group.setChecked(False)  # collapsed: ordinary users never need these
        group.toggled.connect(self._on_advanced_toggled)
        self._advanced_group = group

        outer = QVBoxLayout(group)
        form = QFormLayout()
        self._hub_combo = QComboBox()
        self._hub_combo.addItems([t("hub_modelscope_full"), t("hub_huggingface_full")])
        _sys_lang = get_lang()
        self._hub_combo.setCurrentIndex(0 if _sys_lang == "zh" else 1)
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

        # Optional pypi / torch mirror sources for the env-fill download; defaults official/auto.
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
        form.addRow(t("label_pypi_mirror"), self._pypi_mirror_combo)

        self._torch_mirror_combo = QComboBox()
        self._torch_mirror_combo.addItem(t("torch_mirror_official"), "official")
        self._torch_mirror_combo.addItem(t("torch_mirror_nju"), "nju")
        form.addRow(t("label_torch_mirror"), self._torch_mirror_combo)
        outer.addLayout(form)

        # Show the fields the instant the collapsed group is expanded.
        group.setVisible(True)
        return group

    def _on_advanced_toggled(self, checked: bool) -> None:
        # The group itself is the container; its body is always present but the
        # checkbox labeled accordingly. Fields stay editable regardless.
        self._proxy_url.setEnabled(checked and self._proxy_mode.currentIndex() == 2)
        log.info("Advanced download defaults %s", "expanded" if checked else "collapsed")

    def _on_proxy_mode_changed(self, index: int) -> None:
        self._proxy_url.setEnabled(self._advanced_group_checked() and index == 2)

    def _advanced_group_checked(self) -> bool:
        return bool(self._advanced_group.isChecked())

    # -- flow --------------------------------------------------------------------

    def _on_provider_changed(self, index: int) -> None:
        if index < 0 or index >= len(_PROVIDERS):
            return
        _label, base, model = _PROVIDERS[index]
        self._api_base.setText(base)
        self._model.setText(model)
        self._api_base.setEnabled(index == len(_PROVIDERS) - 1)
        self._test_result.setText("")

    def _go_next(self) -> None:
        if self._stack.currentIndex() == 0:
            self._stack.setCurrentIndex(1)
            self._back_btn.setEnabled(True)
            self._next_btn.setText(t("wizard_finish"))
            return
        self._accept_configured()

    def _test_connection(self) -> None:
        from livetranslate.core.translator import make_openai_client

        base = self._api_base.text().strip()
        key = self._api_key.text().strip()
        model = self._model.text().strip()
        if not base or not model:
            self._test_result.setStyleSheet("color: #F85149;")
            self._test_result.setText(t("wizard_test_fill_fields"))
            return
        self._test_btn.setEnabled(False)
        self._test_result.setStyleSheet("color: #9AA3B2;")
        self._test_result.setText(t("wizard_testing"))
        # The network probe runs on a daemon worker and reports back over a
        # queued signal (never touch widgets from the worker).
        self.test_finished.connect(self._on_test_finished)

        def _probe() -> None:
            try:
                client = make_openai_client(base, key or "test", timeout=8)
                resp = client.chat.completions.create(
                    model=model,
                    messages=[{"role": "user", "content": "Say OK"}],
                    max_tokens=8,
                )
                text = resp.choices[0].message.content or ""
                self.test_finished.emit(True, text[:30])
            except Exception as e:
                self.test_finished.emit(False, str(e)[:120])

        threading.Thread(target=_probe, daemon=True).start()

    @pyqtSlot(bool, str)
    def _on_test_finished(self, ok: bool, detail: str) -> None:
        # The dialog may already be closing when the probe lands.
        if not self.isVisible():
            return
        if ok:
            self._test_result.setStyleSheet("color: #3FB950;")
            self._test_result.setText(t("wizard_test_ok").format(text=detail))
        else:
            self._test_result.setStyleSheet("color: #F85149;")
            self._test_result.setText(t("wizard_test_failed").format(error=detail))
        self._test_btn.setEnabled(True)

    def _accept_configured(self) -> None:
        base = self._api_base.text().strip()
        model = self._model.text().strip()
        if base and model:
            self._translation = {
                "name": self._provider.currentText(),
                "api_base": base,
                "api_key": self._api_key.text().strip(),
                "model": model,
            }
        self._skipped = False
        self.accept()

    def _accept_skipped(self) -> None:
        self._skipped = True
        self._translation = None
        self.accept()

    # -- result --------------------------------------------------------------------

    def data(self) -> dict:
        """Collected answers: source/target languages, optional translation."""
        return {
            "source_language": self._source_lang.currentData(),
            "target_language": self._target_lang.currentData(),
            "translation": self._translation,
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

        Persists language/translation plus the engine + VAD defaults the later
        missing-model check needs. Called once by the wizard; `main()` must not
        merge/write again.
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
        if answers["translation"]:
            settings["models"] = [answers["translation"]]
            settings["active_model"] = 0
        save_user_settings(settings)
        log.info(
            "First-run settings saved (engine=funasr, hub=%s): %s",
            answers["hub"],
            answers["translation"]["name"] if answers["translation"] else "skipped",
        )
        return settings
