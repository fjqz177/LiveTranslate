"""Offscreen smoke test for the first-run wizard."""

from livetranslate.ui.wizard import FirstRunWizard


def test_wizard_flow_and_skip(qapp, monkeypatch):
    assert qapp is not None
    dlg = FirstRunWizard()
    assert dlg._stack.currentIndex() == 0
    # language page has the combos populated
    assert dlg._source_lang.count() > 5
    assert dlg._target_lang.count() > 5
    # next -> translation page
    dlg._go_next()
    assert dlg._stack.currentIndex() == 1
    # provider template fills base/model
    assert dlg._api_base.text()
    assert dlg._model.text()

    # skip path (capture the settings write, do not touch disk)
    saved = {}
    monkeypatch.setattr("livetranslate.ui.wizard.save_user_settings", lambda s: saved.update(s))
    dlg._accept_skipped()
    data = dlg.data()
    assert data["skipped"] is True
    assert data["translation"] is None
    assert data["source_language"] == "auto"
    assert data["target_language"] in ("zh", "en")

    # save_first_run is the single write path; hub/proxy defaults present.
    dlg.save_first_run()
    assert saved["asr_language"] == data["source_language"]
    assert saved["target_language"] == data["target_language"]
    assert saved["hub"] in ("ms", "hf")
    assert saved["download_proxy"] == "system"  # default follows system proxy
    assert saved["asr_engine"] == "funasr"
    assert "models" not in saved  # skipped translation


def test_wizard_collects_translation(qapp, monkeypatch):
    assert qapp is not None
    dlg = FirstRunWizard()
    dlg._go_next()
    dlg._provider.setCurrentIndex(0)  # DeepSeek template
    dlg._on_provider_changed(0)
    dlg._api_key.setText("sk-test")
    saved = {}
    monkeypatch.setattr("livetranslate.ui.wizard.save_user_settings", lambda s: saved.update(s))
    dlg._accept_configured()
    data = dlg.data()
    assert data["translation"]["api_base"] == "https://api.deepseek.com/v1"
    assert data["translation"]["api_key"] == "sk-test"
    assert data["skipped"] is False

    dlg.save_first_run()
    assert saved["models"] == [data["translation"]]
    assert saved["active_model"] == 0


def test_wizard_sets_engine_runtime_mirrors(qapp, monkeypatch):
    """The wizard persists the pypi/torch mirror sources into engine_runtime."""
    assert qapp is not None
    dlg = FirstRunWizard()
    data = dlg.data()
    # Advanced folded default: pypi=auto, torch=official
    assert data["pypi_mirror"] == "auto"
    assert data["torch_mirror"] == "official"

    saved = {}
    monkeypatch.setattr("livetranslate.ui.wizard.save_user_settings", lambda s: saved.update(s))
    dlg.save_first_run()
    assert saved["engine_runtime"] == {
        "variant": "auto",
        "mirror": "auto",
        "torch_mirror": "official",
    }

    # Switch to the NJU mirror (pypi + torch) and re-save
    saved2 = {}
    monkeypatch.setattr("livetranslate.ui.wizard.save_user_settings", lambda s: saved2.update(s))
    dlg._pypi_mirror_combo.setCurrentIndex(dlg._pypi_mirror_combo.findData("nju"))
    dlg._torch_mirror_combo.setCurrentIndex(dlg._torch_mirror_combo.findData("nju"))
    dlg.save_first_run()
    assert saved2["engine_runtime"]["mirror"] == "nju"
    assert saved2["engine_runtime"]["torch_mirror"] == "nju"
