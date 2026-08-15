"""§3.7 platform degradation notes tests (detect-degrade-guide)."""

from PyQt6.QtWidgets import QSystemTrayIcon

from livetranslate.ui.platform_notes import platform_notes


def test_no_degradations_on_normal_desktop(qapp, monkeypatch):
    assert qapp is not None
    monkeypatch.setattr(QSystemTrayIcon, "isSystemTrayAvailable", staticmethod(lambda: True))
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    assert platform_notes() == []


def test_wayland_and_missing_tray_notes(qapp, monkeypatch):
    assert qapp is not None
    monkeypatch.setattr(QSystemTrayIcon, "isSystemTrayAvailable", staticmethod(lambda: False))
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")

    class FakeStatus:
        ok = False

    class FakeBackend:
        def capability(self):
            return FakeStatus()

    monkeypatch.setattr(
        "livetranslate.ui.platform_notes.create_hotkey_backend",
        lambda: FakeBackend(),
    )
    notes = platform_notes()
    assert "err_gnome_tray" in notes
    assert "note_wayland_positioning" in notes
    assert "err_wayland_hotkeys" in notes
