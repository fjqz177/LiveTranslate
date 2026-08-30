"""Platform dispatch for the integration backends.

Imports concrete backends lazily so each platform never touches another
platform's native modules. Unsupported combinations report unavailable
instead of silently missing.
"""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from livetranslate.platform.hotkeys import HotkeyBackend
    from livetranslate.platform.system import SystemIntegration


def create_hotkey_backend() -> HotkeyBackend:
    """Windows-only: return the Win32 backend directly."""
    from livetranslate.platform.hotkey_backends.win32 import Win32HotkeyBackend

    return Win32HotkeyBackend()


def create_system_integration() -> SystemIntegration:
    from livetranslate.core.paths import CONFIG_DIR

    lock_path = CONFIG_DIR / "single-instance.lock"
    if sys.platform == "win32":
        from livetranslate.platform.system_backends.win32 import Win32SystemIntegration

        return Win32SystemIntegration(lock_path)
    if sys.platform == "darwin":
        from livetranslate.platform.system_backends.macos import MacSystemIntegration

        return MacSystemIntegration(lock_path)
    if sys.platform.startswith("linux"):
        from livetranslate.platform.system_backends.linux import LinuxSystemIntegration

        return LinuxSystemIntegration(lock_path)
    from livetranslate.platform.system_backends.unavailable import (
        UnavailableSystemIntegration,
    )

    return UnavailableSystemIntegration(sys.platform)
