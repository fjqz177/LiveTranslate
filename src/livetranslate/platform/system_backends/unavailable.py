"""Explicitly-unavailable system integration for platforms whose backend
has not landed yet (macOS/Linux in Phase 3/4). Every call fails or no-ops
loudly instead of pretending to work.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from livetranslate.core.systeminfo import detect_accelerator

if TYPE_CHECKING:
    from pathlib import Path

    from livetranslate.platform.system import AcceleratorInfo


class UnavailableSystemIntegration:
    name = "unavailable"

    def __init__(self, platform: str) -> None:
        self._platform = platform

    def open_path(self, path: Path) -> None:
        raise OSError(f"open_path is not supported on {self._platform} yet")

    def set_autostart(self, enabled: bool) -> None:
        raise OSError(f"autostart is not supported on {self._platform} yet")

    def autostart_enabled(self) -> bool:
        return False

    def try_acquire_single_instance(self, key: str) -> bool:
        # Single-instance enforcement is optional; being unavailable must
        # never block startup.
        return True

    def release_single_instance(self) -> None:
        pass

    def accelerator(self) -> AcceleratorInfo:
        return detect_accelerator()
