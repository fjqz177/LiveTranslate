"""Settings and monitoring panel.

ControlPanel owns the SettingsStore lifecycle, the per-tab widgets and the
cross-tab signals; each tab's UI lives in livetranslate.ui.panel.tabs.
Shared state is reached from tabs via TabBase.settings / TabBase.config,
and collected back here through each tab's collect() when settings are
applied.
"""

import logging

from PyQt6.QtCore import QTimer, pyqtSignal
from PyQt6.QtWidgets import QTabWidget, QVBoxLayout, QWidget

from livetranslate.core.i18n import t
from livetranslate.core.settings import SETTINGS_FILE
from livetranslate.modeling.manager import (
    DEFAULT_FUNASR_MODEL,
    normalize_funasr_model_key,
)
from livetranslate.ui.panel.tabs.benchmark_tab import BenchmarkTab
from livetranslate.ui.panel.tabs.cache_tab import CacheTab
from livetranslate.ui.panel.tabs.changelog_tab import ChangelogTab
from livetranslate.ui.panel.tabs.style_tab import StyleTab
from livetranslate.ui.panel.tabs.subtitle_tab import SubtitleTab
from livetranslate.ui.panel.tabs.translation_tab import TranslationTab
from livetranslate.ui.panel.tabs.vad_tab import VadTab
from livetranslate.ui.settings_bridge import SettingsStore

log = logging.getLogger("LiveTranslate.Panel")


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
        self.setWindowTitle(t("window_control_panel"))
        self.setMinimumSize(480, 560)
        self.resize(520, 650)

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
                "funasr_model": config["asr"].get(
                    "funasr_model", DEFAULT_FUNASR_MODEL
                ),
                "asr_device": "cuda",
                "sensevoice_pad_seconds": config["asr"].get(
                    "sensevoice_pad_seconds", 0.5
                ),
                "whisper_pad_seconds": config["asr"].get(
                    "whisper_pad_seconds", 0.5
                ),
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

        layout = QVBoxLayout(self)
        tabs = QTabWidget()

        self._vad_tab = VadTab(self)
        self._translation_tab = TranslationTab(self)
        self._style_tab = StyleTab(self)
        self._subtitle_tab = SubtitleTab(self)
        self._benchmark_tab = BenchmarkTab(self)
        self._cache_tab = CacheTab(self)
        self._changelog_tab = ChangelogTab(self)

        tabs.addTab(self._vad_tab, t("tab_vad_asr"))
        tabs.addTab(self._translation_tab, t("tab_translation"))
        tabs.addTab(self._style_tab, t("tab_style"))
        tabs.addTab(self._subtitle_tab, t("tab_subtitle"))
        tabs.addTab(self._benchmark_tab, t("tab_benchmark"))
        self._cache_tab_index = tabs.addTab(self._cache_tab, t("tab_cache"))
        tabs.addTab(self._changelog_tab, t("tab_changelog"))
        tabs.currentChanged.connect(self._on_tab_changed)

        layout.addWidget(tabs)

        self._bench_result.connect(self._benchmark_tab.on_result)
        self._cache_result.connect(self._cache_tab.on_result)

        self._save_timer = QTimer()
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(300)
        self._save_timer.timeout.connect(self._do_auto_save)

        # Fit initial height based on whisper group visibility
        QTimer.singleShot(
            0, lambda: self.resize(self.width(), self.sizeHint().height() + 20)
        )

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
        self._vad_tab.collect()
        self._translation_tab.collect()
        self._style_tab.collect()
        self._cache_tab.collect()
        safe = {
            k: v
            for k, v in self._current_settings.items()
            if k not in ("models", "system_prompt")
        }
        log.info(f"Settings applied: {safe}")
        self.settings_changed.emit(dict(self._current_settings))

    def get_settings(self):
        return dict(self._current_settings)

    def _on_tab_changed(self, index):
        if index == self._cache_tab_index:
            self._cache_tab.refresh()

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
