"""Platform dispatch for the integration backends.

Imports concrete backends lazily so each platform never touches another
platform's native modules. macOS/Linux backends land in Phase 3/4; until
then their slots report unavailable instead of silently missing.
"""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from livetranslate.platform.hotkeys import HotkeyBackend
    from livetranslate.platform.system import SystemIntegration


def create_hotkey_backend() -> HotkeyBackend:
    if sys.platform == "win32":
        from livetranslate.platform.hotkey_backends.win32 import Win32HotkeyBackend

        return Win32HotkeyBackend()
    if sys.platform == "darwin":
        from livetranslate.platform.hotkey_backends.macos import MacHotkeyBackend

        return MacHotkeyBackend()
    from livetranslate.platform.hotkey_backends.unavailable import (
        UnavailableHotkeyBackend,
    )

    return UnavailableHotkeyBackend(sys.platform)


def create_system_integration() -> SystemIntegration:
    if sys.platform == "win32":
        from livetranslate.core.paths import CONFIG_DIR
        from livetranslate.platform.system_backends.win32 import Win32SystemIntegration

        return Win32SystemIntegration(CONFIG_DIR / "single-instance.lock")
    from livetranslate.platform.system_backends.unavailable import (
        UnavailableSystemIntegration,
    )

    return UnavailableSystemIntegration(sys.platform)
