"""About-tab update check flow tests (plan §4.9 wiring)."""

import time

import pytest
from PyQt6.QtWidgets import QMessageBox

from livetranslate.core.updater import UpdateCheckResult, UpdateInfo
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
    monkeypatch.setattr("livetranslate.ui.panel.panel.SETTINGS_FILE", tmp_path / "s.json")
    p = ControlPanel(CONFIG)
    yield p
    p.close()


def _update_info() -> UpdateInfo:
    return UpdateInfo(
        version="9.9.9",
        channel="stable",
        url="https://example.com/setup.exe",
        sha256="a" * 64,
        size=1,
        notes="faster subtitles",
    )


def test_check_update_reports_new_version(panel, qapp, monkeypatch):
    monkeypatch.setattr(
        "livetranslate.core.updater.fetch_and_check",
        lambda *a, **k: UpdateCheckResult(kind="new", info=_update_info()),
    )
    shown = []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: shown.append(a)))
    panel._about_tab._check_update()
    deadline = time.monotonic() + 5
    while not shown and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    assert shown, "update dialog never appeared"
    assert "9.9.9" in str(shown[0])
    assert panel._about_tab._check_btn.isEnabled()


def test_check_update_reports_failure(panel, qapp, monkeypatch):
    monkeypatch.setattr(
        "livetranslate.core.updater.fetch_and_check",
        lambda *a, **k: UpdateCheckResult(kind="error", detail="boom"),
    )
    warned = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: warned.append(a)))
    panel._about_tab._check_update()
    deadline = time.monotonic() + 5
    while not warned and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    assert warned, "failure dialog never appeared"
    assert "boom" in str(warned[0])
