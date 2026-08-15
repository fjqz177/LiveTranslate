"""Explicitly-unavailable hotkey backend for platforms whose backend has
not landed yet (macOS in Phase 3, Linux in Phase 4). Every register() call
fails loudly with a user-facing reason instead of pretending to work.
"""

from __future__ import annotations

from livetranslate.platform.hotkeys import HotkeyBackend, HotkeyCombo, HotkeyStatus


class UnavailableHotkeyBackend:
    name = "unavailable"

    def __init__(self, platform: str) -> None:
        self._platform = platform

    def capability(self) -> HotkeyStatus:
        return HotkeyStatus(
            ok=False,
            reason=f"global hotkeys are not supported on {self._platform} yet",
        )

    def register(self, name: str, combo: HotkeyCombo, callback: object) -> HotkeyStatus:
        return HotkeyStatus(
            ok=False,
            reason=f"global hotkeys are not supported on {self._platform} yet",
        )

    def unregister(self, name: str) -> None:
        pass

    def stop(self) -> None:
        pass
