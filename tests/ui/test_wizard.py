"""Offscreen smoke test for the first-run wizard (environment-setup only)."""

from livetranslate.core.i18n import get_lang
from livetranslate.ui.wizard import FirstRunWizard


def test_wizard_defaults_and_skip(qapp, monkeypatch):
    assert qapp is not None
    dlg = FirstRunWizard()
    # language page combos are populated
    assert dlg._source_lang.count() > 5
    assert dlg._target_lang.count() > 5
    data = dlg.data()
    assert data["source_language"] == "auto"
    assert data["target_language"] in ("zh", "en")
    # download-source defaults follow the UI language
    zh = get_lang() == "zh"
    assert data["hub"] == ("ms" if zh else "hf")
    assert data["pypi_mirror"] == ("tsinghua" if zh else "official")
    assert data["torch_mirror"] == ("nju" if zh else "official")

    saved = {}
    monkeypatch.setattr("livetranslate.ui.wizard.save_user_settings", lambda s: saved.update(s))
    dlg._accept_skipped()
    data = dlg.data()
    assert data["skipped"] is True

    dlg.save_first_run()
    assert saved["asr_language"] == data["source_language"]
    assert saved["target_language"] == data["target_language"]
    assert saved["hub"] == data["hub"]
    assert saved["download_proxy"] == "system"
    assert saved["asr_engine"] == "funasr"
    # wizard does NOT collect an LLM translation config (asked at runtime)
    assert "models" not in saved
    assert saved["engine_runtime"] == {
        "variant": "auto",
        "mirror": data["pypi_mirror"],
        "torch_mirror": data["torch_mirror"],
    }


def test_wizard_mirrors_writable(qapp, monkeypatch):
    assert qapp is not None
    dlg = FirstRunWizard()
    dlg._pypi_mirror_combo.setCurrentIndex(dlg._pypi_mirror_combo.findData("nju"))
    dlg._torch_mirror_combo.setCurrentIndex(dlg._torch_mirror_combo.findData("nju"))
    saved = {}
    monkeypatch.setattr("livetranslate.ui.wizard.save_user_settings", lambda s: saved.update(s))
    dlg._accept_start()
    dlg.save_first_run()
    assert saved["engine_runtime"]["mirror"] == "nju"
    assert saved["engine_runtime"]["torch_mirror"] == "nju"
