"""Permission state queries and system-settings navigation.

macOS is the only platform with user-facing permission gates for this app
(microphone / screen recording / accessibility); the Phase 3 implementation
lives in platform/permission_backends/macos.py. The protocol stays
platform-neutral so the diagnostics panel can render one permission card
shape everywhere.
"""

from __future__ import annotations

from typing import Literal, Protocol

PermissionState = Literal["granted", "denied", "unknown"]


class PermissionStatus(Protocol):
    """Query and guide OS permission grants."""

    name: str

    def microphone(self) -> PermissionState: ...
    def screen_recording(self) -> PermissionState: ...
    def accessibility(self) -> PermissionState: ...

    def open_system_settings(self, pane: str) -> None:
        """Jump to the OS settings page for a permission ('microphone' /
        'screen-recording' / 'accessibility')."""
        ...


class NullPermissionStatus:
    """Platforms without permission gates: everything is granted, no-op
    navigation."""

    name = "null"

    def microphone(self) -> PermissionState:
        return "granted"

    def screen_recording(self) -> PermissionState:
        return "granted"

    def accessibility(self) -> PermissionState:
        return "granted"

    def open_system_settings(self, pane: str) -> None:
        pass
