"""Tests for livetranslate.core.settings — pure persistence, no Qt."""

import json

import livetranslate.core.settings as settings_module
from livetranslate.core.settings import (
    load_settings_from,
    save_settings_to,
)


class TestLoadSaveHelpers:
    def test_load_missing_file_returns_none(self, tmp_path):
        assert load_settings_from(tmp_path / "nope.json") is None

    def test_save_then_load_roundtrip(self, tmp_path):
        path = tmp_path / "s.json"
        save_settings_to(path, {"a": 1})
        assert load_settings_from(path) == {"a": 1}

    def test_save_is_atomic(self, tmp_path):
        path = tmp_path / "s.json"
        save_settings_to(path, {"a": 1})
        assert not path.with_suffix(".tmp").exists()
        assert path.exists()

    def test_load_malformed_returns_none(self, tmp_path):
        path = tmp_path / "bad.json"
        path.write_text("{not json", encoding="utf-8")
        assert load_settings_from(path) is None


class TestUserSettingsEntryPoints:
    def test_load_user_settings_migrates_and_returns(self, tmp_path, monkeypatch):
        path = tmp_path / "user_settings.json"
        path.write_text(json.dumps({"asr_engine": "sensevoice"}), encoding="utf-8")
        monkeypatch.setattr(settings_module, "SETTINGS_FILE", path)
        data = settings_module.load_user_settings()
        assert data["asr_engine"] == "funasr"
        assert data["funasr_model"] == "sensevoice-small"

    def test_load_user_settings_missing_file_returns_none(self, tmp_path, monkeypatch):
        monkeypatch.setattr(settings_module, "SETTINGS_FILE", tmp_path / "nope.json")
        assert settings_module.load_user_settings() is None

    def test_save_user_settings_roundtrip(self, tmp_path, monkeypatch):
        path = tmp_path / "user_settings.json"
        monkeypatch.setattr(settings_module, "SETTINGS_FILE", path)
        settings_module.save_user_settings({"target_language": "ja"})
        assert json.loads(path.read_text(encoding="utf-8"))["target_language"] == "ja"

    def test_settings_file_lives_at_project_root(self):
        from livetranslate.core.paths import PROJECT_ROOT

        assert settings_module.SETTINGS_FILE == PROJECT_ROOT / "user_settings.json"
