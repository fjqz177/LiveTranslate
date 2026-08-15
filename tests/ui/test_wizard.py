"""Offscreen smoke test for the business wizard."""

from livetranslate.ui.wizard import BusinessWizardDialog


def test_wizard_flow_and_skip(qapp):
    assert qapp is not None
    dlg = BusinessWizardDialog()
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
    # skip path
    dlg._accept_skipped()
    data = dlg.data()
    assert data["skipped"] is True
    assert data["translation"] is None
    assert data["source_language"] == "auto"
    assert data["target_language"] in ("zh", "en")


def test_wizard_collects_translation(qapp):
    assert qapp is not None
    dlg = BusinessWizardDialog()
    dlg._go_next()
    dlg._provider.setCurrentIndex(0)  # DeepSeek template
    dlg._on_provider_changed(0)
    dlg._api_key.setText("sk-test")
    dlg._accept_configured()
    data = dlg.data()
    assert data["translation"]["api_base"] == "https://api.deepseek.com/v1"
    assert data["translation"]["api_key"] == "sk-test"
    assert data["skipped"] is False
