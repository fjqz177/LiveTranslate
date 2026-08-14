"""Persistent settings storage — single source of truth for user settings.

SettingsStore owns the runtime settings dict, persists atomically on
save() and emits a granular changed(key, value) signal per write. The
module-level load_settings_from/save_settings_to helpers back the legacy
_load_saved_settings/_save_settings module functions.
"""

import json
import logging
from pathlib import Path

from PyQt6.QtCore import QObject, pyqtSignal

from livetranslate.modeling.registry import migrate_funasr_settings

log = logging.getLogger("LiveTranslate.Settings")


def load_settings_from(path: Path) -> dict | None:
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        log.warning(f"Failed to load settings from {path}: {e}")
    return None


def save_settings_to(path: Path, settings: dict):
    try:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(settings, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        tmp.replace(path)
        log.info(f"Settings saved to {path}")
    except Exception as e:
        log.warning(f"Failed to save settings to {path}: {e}")


# Canonical location of the user settings file. This constant replaces the
# per-module SETTINGS_FILE definitions that used to live in control_panel.
SETTINGS_FILE = Path(__file__).parent / "user_settings.json"


def load_user_settings() -> dict | None:
    """Load user_settings.json with legacy funasr settings migration applied.

    Returns None when the file is missing or unreadable. Entry points
    (main.py, dialogs.py) use this instead of reaching into control_panel's
    module-level helpers.
    """
    data = load_settings_from(SETTINGS_FILE)
    if data is not None:
        migrate_funasr_settings(data)
        log.info(f"Loaded saved settings from {SETTINGS_FILE}")
    return data


def save_user_settings(settings: dict):
    """Persist the user settings dict atomically to user_settings.json."""
    save_settings_to(SETTINGS_FILE, settings)


class SettingsStore(QObject):
    """Owns the user settings dict and its persistence."""

    changed = pyqtSignal(str, object)  # key, new value

    def __init__(self, path: Path, parent=None):
        super().__init__(parent)
        self._path = Path(path)
        self._settings: dict = {}
        self._loaded = False

    @property
    def path(self) -> Path:
        return self._path

    @property
    def data(self) -> dict:
        """Direct reference to the underlying dict.

        Transitional access: ControlPanel mutates it in place while
        collecting UI state; callers must still call save() to persist.
        """
        return self._settings

    def exists(self) -> bool:
        return self._path.exists()

    def load(self) -> dict:
        """Load from disk once; returns a copy of the settings."""
        if not self._loaded:
            self._settings = migrate_funasr_settings(load_settings_from(self._path)) or {}
            self._loaded = True
        return dict(self._settings)

    def seed(self, data: dict | None) -> dict:
        """Seed from an already-loaded dict (skips disk I/O)."""
        self._settings = migrate_funasr_settings(data) or {}
        self._loaded = True
        return dict(self._settings)

    def snapshot(self) -> dict:
        return dict(self._settings)

    def get(self, key, default=None):
        return self._settings.get(key, default)

    def setdefault(self, key, value):
        return self._settings.setdefault(key, value)

    def update(self, items: dict, save: bool = True):
        """Merge several keys: one save plus a changed() signal per key."""
        changed = False
        for key, value in items.items():
            if self._settings.get(key) != value:
                self._settings[key] = value
                self.changed.emit(key, value)
                changed = True
        if changed and save:
            self.save()

    def save(self):
        save_settings_to(self._path, self._settings)
