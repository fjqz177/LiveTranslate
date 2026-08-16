"""Light/dark chrome toggle tests (设置 → 常规 → 外观)."""

import pytest

from livetranslate.ui.panel.panel import ControlPanel

CONFIG = {
    "translation": {
        "model": "gpt-test",
        "api_base": "https://example.com/v1",
        "api_key": "sk-test",
        "target_language": "zh",
    },
    "asr": {
        "vad_threshold": 0.5,
        "min_speech_duration": 0.3,
        "max_speech_duration": 20.0,
        "language": "auto",
        "device": "cpu",
    },
}


@pytest.fixture
def panel(qapp, tmp_path, monkeypatch):
    assert qapp is not None
    monkeypatch.setattr("livetranslate.ui.panel.panel.SETTINGS_FILE", tmp_path / "settings.json")
    p = ControlPanel(CONFIG)
    yield p
    p.close()


def test_default_theme_is_dark(panel):
    assert panel._theme_mode == "dark"
    assert panel.get_settings()["theme"] == "dark"
    assert "#0E1116" in panel.styleSheet()


def test_light_radio_switches_chrome_and_persists(panel):
    panel._general_tab._theme_light.setChecked(True)
    assert panel._theme_mode == "light"
    assert panel.get_settings()["theme"] == "light"
    assert "#F6F8FA" in panel.styleSheet()
    # and back
    panel._general_tab._theme_dark.setChecked(True)
    assert panel._theme_mode == "dark"
    assert "#0E1116" in panel.styleSheet()


def test_saved_light_theme_applied_on_construction(qapp, tmp_path, monkeypatch):
    assert qapp is not None
    monkeypatch.setattr("livetranslate.ui.panel.panel.SETTINGS_FILE", tmp_path / "s.json")
    p = ControlPanel(CONFIG, saved_settings={"theme": "light"})
    assert p._theme_mode == "light"
    assert "#F6F8FA" in p.styleSheet()
    assert p._general_tab._theme_light.isChecked()
    p.close()


def test_invalid_saved_theme_falls_back_to_dark(qapp, tmp_path, monkeypatch):
    assert qapp is not None
    monkeypatch.setattr("livetranslate.ui.panel.panel.SETTINGS_FILE", tmp_path / "s.json")
    p = ControlPanel(CONFIG, saved_settings={"theme": "neon"})
    assert p._theme_mode == "dark"
    assert p._general_tab._theme_dark.isChecked()
    p.close()
