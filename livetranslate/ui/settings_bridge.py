"""Qt signal wrapper around the pure settings persistence layer.

SettingsStore owns the runtime settings dict, persists atomically on
save() and emits a granular changed(key, value) signal per write. File I/O
helpers live in livetranslate.core.settings (no Qt) so non-UI callers can
load/save settings without importing PyQt6.
"""

from pathlib import Path

from PyQt6.QtCore import QObject, pyqtSignal

from livetranslate.core.settings import load_settings_from, save_settings_to
from livetranslate.modeling.registry import migrate_funasr_settings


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
