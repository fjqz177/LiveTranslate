"""UI-10: Wayland session detection must be a single source of truth —
the hotkey backend (WAYLAND_DISPLAY) and window positioning
(XDG_SESSION_TYPE) historically disagreed under XWayland."""

import pytest

from livetranslate.platform.session import is_wayland_session


@pytest.mark.parametrize(
    "env,expected",
    [
        ({}, False),
        ({"WAYLAND_DISPLAY": "wayland-0"}, True),
        ({"XDG_SESSION_TYPE": "wayland"}, True),
        ({"XDG_SESSION_TYPE": "x11"}, False),
        ({"XDG_SESSION_TYPE": "WAYLAND"}, True),  # case-insensitive
        # XWayland: the display var is present even if the session type is x11.
        ({"WAYLAND_DISPLAY": "wayland-0", "XDG_SESSION_TYPE": "x11"}, True),
    ],
)
def test_is_wayland_session(monkeypatch, env, expected):
    for key in ("WAYLAND_DISPLAY", "XDG_SESSION_TYPE"):
        monkeypatch.delenv(key, raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    assert is_wayland_session() is expected
