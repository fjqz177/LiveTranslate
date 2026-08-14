"""Tests for hotkeys.py dispatch logic (no actual global registration)."""

import ctypes
from ctypes import wintypes

import pytest

from livetranslate.ui.hotkeys import WM_HOTKEY, HotkeyManager

if not hasattr(ctypes, "windll"):
    pytest.skip("Windows only", allow_module_level=True)


def _msg(message, wparam=0):
    msg = wintypes.MSG()
    msg.message = message
    msg.wParam = wparam
    return msg


class TestDispatch:
    def test_known_hotkey_emits_and_consumes(self):
        mgr = HotkeyManager()
        mgr._hotkeys[7] = "pause"
        seen = []
        mgr.triggered.connect(seen.append)
        assert mgr.handle_native_message(_msg(WM_HOTKEY, 7)) is True
        assert seen == ["pause"]

    def test_unknown_hotkey_not_consumed(self):
        mgr = HotkeyManager()
        mgr._hotkeys[7] = "pause"
        assert mgr.handle_native_message(_msg(WM_HOTKEY, 99)) is False

    def test_non_hotkey_message_ignored(self):
        mgr = HotkeyManager()
        mgr._hotkeys[7] = "pause"
        assert mgr.handle_native_message(_msg(0x0200, 7)) is False  # WM_MOUSEMOVE


class TestRegistry:
    def test_register_and_unregister_bookkeeping(self, monkeypatch):
        calls = []

        def fake_register(hwnd, hk_id, mods, vk):
            calls.append(("register", hk_id, mods, vk))
            return 1  # success

        def fake_unregister(hwnd, hk_id):
            calls.append(("unregister", hk_id))
            return 1

        monkeypatch.setattr(ctypes.windll.user32, "RegisterHotKey", fake_register)
        monkeypatch.setattr(ctypes.windll.user32, "UnregisterHotKey", fake_unregister)

        mgr = HotkeyManager()
        assert mgr.register("pause", 0x0003, ord("P")) is True
        assert calls[0][1] == 1  # first id
        mgr.unregister_all()
        assert ("unregister", 1) in calls
        assert mgr._hotkeys == {}

    def test_failed_registration_returns_false(self, monkeypatch):
        monkeypatch.setattr(
            ctypes.windll.user32, "RegisterHotKey", lambda *a: 0
        )
        mgr = HotkeyManager()
        assert mgr.register("pause", 0x0003, ord("P")) is False
        assert mgr._hotkeys == {}
