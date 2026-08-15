"""Platform dispatch for hotkey backends.

Imports the concrete backend lazily so macOS/Linux environments never touch
ctypes.windll (the win32 module itself is import-safe, but dispatch keeps
platform code behind one door).
"""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from livetranslate.platform.hotkeys import HotkeyBackend


def create_hotkey_backend() -> HotkeyBackend:
    if sys.platform == "win32":
        from livetranslate.platform.hotkey_backends.win32 import Win32HotkeyBackend

        return Win32HotkeyBackend()
    # macOS (Carbon) and Linux (X11/Wayland portal) backends arrive in
    # Phase 3/4; until then report unavailable instead of silently missing.
    from livetranslate.platform.hotkey_backends.unavailable import (
        UnavailableHotkeyBackend,
    )

    return UnavailableHotkeyBackend(sys.platform)
