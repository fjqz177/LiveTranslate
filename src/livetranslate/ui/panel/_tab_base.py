"""Shared base for control panel tabs.

Each tab owns its widgets; shared state (settings dict, store, signals)
lives on the owning ControlPanel and is reached via ``self.panel``.
"""

from pathlib import Path

from PyQt6.QtCore import QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import QWidget


class TabBase(QWidget):
    """A settings tab with access to the owning ControlPanel."""

    def __init__(self, panel):
        super().__init__()
        self.panel = panel

    @property
    def settings(self) -> dict:
        """Direct reference to the runtime settings dict (mutated in place)."""
        return self.panel._current_settings

    @property
    def config(self) -> dict:
        """The config.yaml-derived configuration dict."""
        return self.panel._config

    def auto_save(self):
        """Request the panel's debounced auto-save."""
        self.panel._auto_save()

    def store_save(self):
        """Persist immediately through the settings store."""
        self.panel._store.save()

    def open_path(self, path: Path) -> None:
        """Open a file/directory with the OS default handler (plan §2:
        never os.startfile — the platform backend owns this)."""
        from livetranslate.platform.registry import create_system_integration

        try:
            create_system_integration().open_path(path)
        except Exception:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
