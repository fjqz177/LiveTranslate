"""Settings and monitoring panel.

ControlPanel owns the SettingsStore lifecycle, the per-page widgets and the
cross-page signals. Navigation follows plan §3.2: a 200px left list plus a
stacked content area with seven pages (常规/翻译/识别/字幕/数据与存储/诊断/
关于); the benchmark moved into an independent tool window opened from the
recognition page. Shared state is reached from pages via
TabBase.settings / TabBase.config, and collected back here through each
page's collect() when settings are applied.
"""

import logging

from PyQt6.QtCore import QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from livetranslate.core.i18n import t
from livetranslate.core.settings import SETTINGS_FILE
from livetranslate.modeling.manager import (
    DEFAULT_FUNASR_MODEL,
    normalize_funasr_model_key,
)
from livetranslate.ui.panel.tabs.about_tab import AboutTab
from livetranslate.ui.panel.tabs.benchmark_dialog import BenchmarkDialog
from livetranslate.ui.panel.tabs.cache_tab import CacheTab
from livetranslate.ui.panel.tabs.diagnostics_tab import DiagnosticsTab
from livetranslate.ui.panel.tabs.general_tab import GeneralTab
from livetranslate.ui.panel.tabs.style_tab import StyleTab
from livetranslate.ui.panel.tabs.subtitle_tab import SubtitleTab
from livetranslate.ui.panel.tabs.translation_tab import TranslationTab
from livetranslate.ui.panel.tabs.vad_tab import VadTab
from livetranslate.ui.settings_bridge import SettingsStore

log = logging.getLogger("LiveTranslate.Panel")

# Plan §3.5.2 palette: cold off-black surfaces, one accent, neutral text.
PANEL_QSS = """
QListWidget#panelNav {
    background: #0E1116;
    border: none;
    outline: none;
    font-size: 13px;
}
QListWidget#panelNav::item {
    color: #8B949E;
    padding: 10px 14px;
    border-radius: 6px;
    margin: 2px 10px;
}
QListWidget#panelNav::item:hover {
    background: #161B22;
    color: #C9D1D9;
}
QListWidget#panelNav::item:selected {
    background: #1F6FEB;
    color: #FFFFFF;
}
"""


class ControlPanel(QWidget):
    """Settings and monitoring panel."""

    settings_changed = pyqtSignal(dict)
    model_changed = pyqtSignal(dict)
    models_list_changed = pyqtSignal(list, int)
    subtitle_settings_changed = pyqtSignal(dict)
    asr_language_changed = pyqtSignal(str)
    _bench_result = pyqtSignal(str)
    _cache_result = pyqtSignal(list)
    reset_positions = pyqtSignal()

    def __init__(self, config, saved_settings=None):
        super().__init__()
        self._config = config
        self._app = None  # attached by app.py; feeds the diagnostics page
        self.setWindowTitle(t("window_control_panel"))
        self.setMinimumSize(720, 520)
        self.resize(820, 620)
        self.setStyleSheet(PANEL_QSS)

        # SettingsStore is the single source of truth; _current_settings is
        # a direct reference to its dict (transitional in-place collection).
        self._store = SettingsStore(SETTINGS_FILE, parent=self)
        if saved_settings is not None:
            saved = self._store.seed(saved_settings)
        else:
            saved = self._store.load()
        if saved:
            self._current_settings = self._store.data
        else:
            tc = config["translation"]
            self._current_settings = {
                "vad_mode": "silero",
                "vad_threshold": config["asr"]["vad_threshold"],
                "energy_threshold": 0.02,
                "min_speech_duration": config["asr"]["min_speech_duration"],
                "max_speech_duration": config["asr"]["max_speech_duration"],
                "silence_mode": "auto",
                "silence_duration": 0.8,
                "asr_language": config["asr"].get("language", "auto"),
                "asr_engine": "funasr",
                "funasr_model": config["asr"].get("funasr_model", DEFAULT_FUNASR_MODEL),
                "asr_device": "cuda",
                "sensevoice_pad_seconds": config["asr"].get("sensevoice_pad_seconds", 0.5),
                "whisper_pad_seconds": config["asr"].get("whisper_pad_seconds", 0.5),
                "models": [
                    {
                        "name": f"{tc['model']}",
                        "api_base": tc["api_base"],
                        "api_key": tc["api_key"],
                        "model": tc["model"],
                    }
                ],
                "active_model": 0,
                "hub": "ms",
            }

        if "models" not in self._current_settings:
            tc = config["translation"]
            self._current_settings["models"] = [
                {
                    "name": f"{tc['model']}",
                    "api_base": tc["api_base"],
                    "api_key": tc["api_key"],
                    "model": tc["model"],
                }
            ]
            self._current_settings["active_model"] = 0

        self._current_settings.setdefault(
            "funasr_model",
            config["asr"].get("funasr_model", DEFAULT_FUNASR_MODEL),
        )
        self._current_settings["funasr_model"] = normalize_funasr_model_key(
            self._current_settings.get("funasr_model")
        )
        self._current_settings.setdefault(
            "sensevoice_pad_seconds",
            config["asr"].get("sensevoice_pad_seconds", 0.5),
        )
        self._current_settings.setdefault(
            "whisper_pad_seconds",
            config["asr"].get("whisper_pad_seconds", 0.5),
        )

        # When no settings file existed yet, the defaults built above are a
        # separate dict — re-attach them to the store so the very first
        # auto-save persists the defaults instead of an empty object.
        if self._current_settings is not self._store.data:
            self._store.seed(self._current_settings)
            self._current_settings = self._store.data

        # -- Pages -----------------------------------------------------------
        self._general_tab = GeneralTab(self)
        self._translation_tab = TranslationTab(self)
        self._vad_tab = VadTab(self)
        self._recognition_page = self._build_recognition_page()
        self._subtitle_page = self._build_subtitle_page()
        self._cache_tab = CacheTab(self)
        self._diagnostics_tab = DiagnosticsTab(self)
        self._about_tab = AboutTab(self)

        self._pages = [
            (t("nav_general"), self._general_tab),
            (t("nav_translation"), self._translation_tab),
            (t("nav_recognition"), self._recognition_page),
            (t("nav_subtitles"), self._subtitle_page),
            (t("nav_data"), self._cache_tab),
            (t("nav_diagnostics"), self._diagnostics_tab),
            (t("nav_about"), self._about_tab),
        ]
        self._cache_index = next(
            i for i, (label, _) in enumerate(self._pages) if label == t("nav_data")
        )
        self._diagnostics_index = next(
            i for i, (label, _) in enumerate(self._pages) if label == t("nav_diagnostics")
        )

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self._nav = QListWidget()
        self._nav.setObjectName("panelNav")
        self._nav.setFixedWidth(200)
        self._nav.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        for label, _page in self._pages:
            item = QListWidgetItem(label)
            item.setSizeHint(QSize(0, 38))
            self._nav.addItem(item)
        self._nav.currentRowChanged.connect(self._on_nav_changed)
        self._nav.setCurrentRow(0)

        self._stack = QStackedWidget()
        for _label, page in self._pages:
            self._stack.addWidget(page)

        outer.addWidget(self._nav)
        outer.addWidget(self._stack, 1)

        self._cache_result.connect(self._cache_tab.on_result)

        self._save_timer = QTimer()
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(300)
        self._save_timer.timeout.connect(self._do_auto_save)

        # Fit initial height based on the tallest page
        QTimer.singleShot(0, lambda: self.resize(self.width(), self.sizeHint().height() + 20))

    def _build_recognition_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        bench_btn = QPushButton(t("btn_open_benchmark"))
        bench_btn.clicked.connect(self._open_benchmark)
        row.addWidget(bench_btn)
        row.addStretch(1)
        layout.addLayout(row)
        layout.addWidget(self._vad_tab, 1)
        return page

    def _build_subtitle_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        content = QWidget()
        content_layout = QVBoxLayout(content)
        self._style_tab = StyleTab(self)
        self._subtitle_tab = SubtitleTab(self)
        content_layout.addWidget(self._style_tab)
        content_layout.addWidget(self._subtitle_tab)
        content_layout.addStretch(1)
        scroll.setWidget(content)
        layout.addWidget(scroll)
        return page

    def _open_benchmark(self):
        dlg = BenchmarkDialog(self, parent=self)
        dlg.exec()

    # ── Shared save / apply machinery ──

    def _auto_save(self):
        self._save_timer.start()

    def _do_auto_save(self):
        self._apply_settings()
        self._store.save()

    def apply_settings(self):
        """Public alias used by the app shell's deferred init."""
        self._apply_settings()

    def _apply_settings(self):
        self._general_tab.collect()
        self._vad_tab.collect()
        self._translation_tab.collect()
        self._style_tab.collect()
        self._cache_tab.collect()
        safe = {
            k: v for k, v in self._current_settings.items() if k not in ("models", "system_prompt")
        }
        log.info(f"Settings applied: {safe}")
        self.settings_changed.emit(dict(self._current_settings))

    def get_settings(self):
        return dict(self._current_settings)

    def _on_nav_changed(self, row):
        if row == self._cache_index:
            self._cache_tab.refresh()
        elif row == self._diagnostics_index:
            self._diagnostics_tab.ensure_built(self._app)

    def attach_app(self, app_ref):
        """Give the panel a live app reference for the diagnostics page."""
        self._app = app_ref
        self._diagnostics_tab.ensure_built(app_ref)

    # --- Public settings API (replaces cross-module dict writes) ---

    @property
    def store(self) -> SettingsStore:
        return self._store

    def update_settings(self, items: dict):
        """Merge + persist several settings keys through the store."""
        self._store.update(items)

    def refresh_model_list(self):
        """Re-render the translation tab's model list (called from the tray)."""
        self._translation_tab.refresh_model_list()

    def set_asr_language(self, code: str):
        """Update the ASR language setting and sync the panel combo."""
        self._store.update({"asr_language": code})
        self._vad_tab.sync_asr_language(code)

    def set_subtitle_click_through(self, checked: bool):
        """Update the subtitle click-through setting and sync the settings
        tab checkbox (the tray action calls this instead of reaching into
        private widgets)."""
        sm = dict(self._current_settings.get("subtitle_mode") or {})
        sm["click_through"] = bool(checked)
        self._store.update({"subtitle_mode": sm})
        self._subtitle_tab.sync_click_through(checked)

    def update_subtitle_settings(self, s):
        self._current_settings["subtitle_mode"] = s
        self._subtitle_tab.update_settings(s)

    def get_active_model(self) -> dict | None:
        models = self._current_settings.get("models", [])
        idx = self._current_settings.get("active_model", 0)
        if 0 <= idx < len(models):
            return models[idx]
        return None

    def has_saved_settings(self) -> bool:
        return SETTINGS_FILE.exists()
