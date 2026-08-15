"""Cross-platform window tricks used by the overlay and subtitle window.

Qt-first: WindowTransparentForInput / WindowStaysOnTopHint cover the
simple cases. The Win32 native path exists only for the granularity Qt
lacks — header-interactive click-through (WS_EX_TRANSPARENT toggled by
region) — and is fenced to Windows so the rest of the platform is pure Qt.
"""

from __future__ import annotations

import ctypes
import os
import sys
from typing import TYPE_CHECKING, Literal

from PyQt6.QtCore import Qt

if TYPE_CHECKING:
    from PyQt6.QtWidgets import QWidget

ClickRegion = Literal["all", "header-interactive"]

_GWL_EXSTYLE = -20
_WS_EX_TRANSPARENT = 0x20


def _win32_style(win: QWidget) -> int:
    return int(ctypes.windll.user32.GetWindowLongW(int(win.winId()), _GWL_EXSTYLE))


def _win32_set_style(win: QWidget, style: int) -> None:
    ctypes.windll.user32.SetWindowLongW(int(win.winId()), _GWL_EXSTYLE, style)


def set_click_through(win: QWidget, region: ClickRegion = "all") -> None:
    """Make the window click-through.

    "all" is pure Qt everywhere. "header-interactive" keeps the window
    clickable only via Win32 ex-style toggling; on other platforms it
    degrades to "all" (the caller re-enables interaction via hotkeys/tray).
    """
    if region == "all" or sys.platform != "win32":
        win.setWindowFlag(Qt.WindowType.WindowTransparentForInput, True)
        return
    _win32_set_style(win, _win32_style(win) | _WS_EX_TRANSPARENT)


def clear_click_through(win: QWidget) -> None:
    """Restore normal input handling."""
    win.setWindowFlag(Qt.WindowType.WindowTransparentForInput, False)
    if sys.platform == "win32":
        style = _win32_style(win)
        if style & _WS_EX_TRANSPARENT:
            _win32_set_style(win, style & ~_WS_EX_TRANSPARENT)


def is_click_through(win: QWidget) -> bool:
    if win.windowFlags() & Qt.WindowType.WindowTransparentForInput:
        return True
    if sys.platform == "win32":
        return bool(_win32_style(win) & _WS_EX_TRANSPARENT)
    return False


def set_topmost(win: QWidget, enabled: bool) -> None:
    """Toggle always-on-top (Qt native; Wayland compositors may ignore it)."""
    flags = win.windowFlags()
    if enabled:
        flags |= Qt.WindowType.WindowStaysOnTopHint
    else:
        flags &= ~Qt.WindowType.WindowStaysOnTopHint
    win.setWindowFlags(flags)
    win.show()


def raise_for_fullscreen_overlay(win: QWidget) -> None:
    """Raise the overlay above native fullscreen video.

    macOS native fullscreen lives in its own Space; the Phase 3 spike
    verifies which window level works (NSScreenSaverWindowLevel candidate)
    before enabling this. No-op elsewhere.
    """
    # Phase 3: macOS implementation; Windows/Linux keep Qt top-most only.


def wayland_positioning_supported() -> bool:
    """Wayland ignores move()/setGeometry(); disable position persistence."""
    return os.environ.get("XDG_SESSION_TYPE", "").lower() != "wayland"
