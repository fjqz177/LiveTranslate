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
    if sys.platform == "win32":
        from livetranslate.platform.hotkey_backends.win32 import Win32HotkeyBackend

        return Win32HotkeyBackend()
    if sys.platform == "darwin":
        from livetranslate.platform.hotkey_backends.macos import MacHotkeyBackend

        return MacHotkeyBackend()
    if sys.platform.startswith("linux"):
        from livetranslate.platform.session import is_wayland_session

        # Wayland has no XGrabKey; the GlobalShortcuts portal backend is not
        # implemented yet (remaining work). Report the precise limitation.
        if is_wayland_session():
            from livetranslate.platform.hotkey_backends.unavailable import (
                UnavailableHotkeyBackend,
            )

            return UnavailableHotkeyBackend(
                "linux/wayland (GlobalShortcuts portal lands in Phase 4)"
            )
        from livetranslate.platform.hotkey_backends.x11 import X11HotkeyBackend

        return X11HotkeyBackend()
    from livetranslate.platform.hotkey_backends.unavailable import (
        UnavailableHotkeyBackend,
    )

    return UnavailableHotkeyBackend(sys.platform)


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
