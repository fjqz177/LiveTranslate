"""Offscreen smoke test for the diagnostics dialog."""

from livetranslate.ui.diagnostics import DiagnosticsDialog


class FakeAudio:
    name = "wasapi"

    def diagnostics(self):
        return {
            "backend": "wasapi",
            "device": None,
            "rate": 16000,
            "status": "stopped",
            "last_error": None,
        }


class FakeApp:
    def __init__(self):
        self._audio = FakeAudio()
        self._hotkeys = None
        self._asr_ctl = None

    def get_settings(self):
        return {"api_key": "sk-secret-value", "target_language": "zh"}


def test_dialog_builds_all_cards(qapp):
    assert qapp is not None  # pytest-qt fixture (offscreen QApplication)
    dlg = DiagnosticsDialog(FakeApp())
    assert dlg.windowTitle()
    # seven cards + stretch
    assert dlg._cards.count() == 8
    dlg._refresh_summary()
    assert dlg._summary["app"] == "LiveTranslate"
    # settings secrets are masked in the summary
    assert "sk-secret-value" not in str(dlg._summary)
    dlg.close()
