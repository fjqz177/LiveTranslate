"""Platform degradation notes (§3.7 detect-degrade-guide).

Returns the i18n keys of the live capability degradations so the
settings page can show the same guidance as the diagnostics cards
(no silent failures — every degraded capability has an explanation).
"""

from __future__ import annotations

import os

from PyQt6.QtWidgets import QSystemTrayIcon

from livetranslate.platform.registry import create_hotkey_backend


def platform_notes() -> list[str]:
    """Detected degradations as i18n keys (empty list = all nominal)."""
    notes: list[str] = []
    if not QSystemTrayIcon.isSystemTrayAvailable():
        notes.append("err_gnome_tray")
    if os.environ.get("WAYLAND_DISPLAY"):
        notes.append("note_wayland_positioning")
        status = create_hotkey_backend().capability()
        if not status.ok:
            notes.append("err_wayland_hotkeys")
    return notes
