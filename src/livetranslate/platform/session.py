"""Desktop-session detection (UI-10): one source of truth for Wayland.

The hotkey backend keyed on WAYLAND_DISPLAY while window positioning
keyed on XDG_SESSION_TYPE — under XWayland those disagree and behavior
became inconsistent. Every consumer reads is_wayland_session() here.
"""

from __future__ import annotations

import os


def is_wayland_session() -> bool:
    """True on native Wayland sessions (and XWayland-on-Wayland)."""
    return (
        bool(os.environ.get("WAYLAND_DISPLAY"))
        or os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland"
    )
