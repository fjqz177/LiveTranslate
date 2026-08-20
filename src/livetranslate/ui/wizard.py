"""First-launch business wizard (plan §3.3): languages + translation API.

Replaces the old hub-selection-first flow: technical questions (download
source / proxy) stay on the download stage that follows; this dialog only
asks what the user actually knows — recognition language, target language
and their translation service. Skippable at both steps.
"""

from __future__ import annotations

import logging
import threading

from PyQt6.QtCore import pyqtSignal, pyqtSlot
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from livetranslate.core.i18n import LANGUAGES, get_lang, t

log = logging.getLogger("LiveTranslate.Wizard")

# (label, api_base, model) templates for the well-known providers.
_PROVIDERS = (
    ("DeepSeek", "https://api.deepseek.com/v1", "deepseek-chat"),
    (t("wizard_provider_qwen"), "https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen-plus"),
    ("OpenAI", "https://api.openai.com/v1", "gpt-4o-mini"),
    ("Ollama", "http://127.0.0.1:11434/v1", "qwen2.5:7b"),
    (t("wizard_provider_custom"), "", ""),
)


class BusinessWizardDialog(QDialog):
    """Two-page onboarding: languages, then translation service."""

    test_finished = pyqtSignal(bool, str)  # (ok, detail) from the probe thread

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("window_setup"))
        self.setMinimumWidth(560)
        self.setMinimumHeight(380)

        layout = QVBoxLayout(self)
        self._stack = QStackedWidget()
        layout.addWidget(self._stack, 1)
        self._stack.addWidget(self._build_language_page())
        self._stack.addWidget(self._build_translation_page())
        self._stack.setCurrentIndex(0)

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
        # UI-1: the network probe used to run on the main thread, freezing
        # the wizard for the full 8s timeout. It now runs on a daemon worker
        # and reports back over a queued signal (never touch widgets from
        # the worker).
        self.test_finished.connect(self._on_test_finished)

        def _probe() -> None:
            try:
                client = make_openai_client(base, key or "test", timeout=8)
                resp = client.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "user", "content": "Say OK"},
                    ],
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
        }
