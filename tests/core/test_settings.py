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
    @staticmethod
    def _isolate(tmp_path, monkeypatch):
        """Point both the canonical and legacy settings paths at tmp files so
        the real machine state can never leak into these tests."""
        settings = tmp_path / "settings.json"
        legacy = tmp_path / "user_settings.json"
        monkeypatch.setattr(settings_module, "SETTINGS_FILE", settings)
        monkeypatch.setattr(settings_module, "LEGACY_SETTINGS_FILE", legacy)
        return settings, legacy

    def test_load_user_settings_migrates_and_returns(self, tmp_path, monkeypatch):
        settings, _ = self._isolate(tmp_path, monkeypatch)
        settings.write_text(json.dumps({"asr_engine": "sensevoice"}), encoding="utf-8")
        data = settings_module.load_user_settings()
        assert data["asr_engine"] == "funasr"
        assert data["funasr_model"] == "sensevoice-small"

    def test_load_user_settings_missing_file_returns_none(self, tmp_path, monkeypatch):
        self._isolate(tmp_path, monkeypatch)
        assert settings_module.load_user_settings() is None

    def test_legacy_file_is_copied_on_first_load(self, tmp_path, monkeypatch):
        settings, legacy = self._isolate(tmp_path, monkeypatch)
        legacy.write_text(json.dumps({"target_language": "ja"}), encoding="utf-8")
        data = settings_module.load_user_settings()
        # migration is one-way: new file created, legacy kept in place
        assert data["target_language"] == "ja"
        assert json.loads(settings.read_text(encoding="utf-8"))["target_language"] == "ja"
        assert legacy.exists()

    def test_legacy_migration_never_overwrites_existing_settings(
        self, tmp_path, monkeypatch
    ):
        settings, legacy = self._isolate(tmp_path, monkeypatch)
        settings.write_text(json.dumps({"target_language": "en"}), encoding="utf-8")
        legacy.write_text(json.dumps({"target_language": "ja"}), encoding="utf-8")
        data = settings_module.load_user_settings()
        assert data["target_language"] == "en"

    def test_save_user_settings_roundtrip(self, tmp_path, monkeypatch):
        settings, _ = self._isolate(tmp_path, monkeypatch)
        settings_module.save_user_settings({"target_language": "ja"})
        assert json.loads(settings.read_text(encoding="utf-8"))["target_language"] == "ja"

    def test_settings_file_lives_in_the_platform_config_dir(self):
        from livetranslate.core.paths import CONFIG_DIR, PROJECT_ROOT

        assert settings_module.SETTINGS_FILE == CONFIG_DIR / "settings.json"
        assert settings_module.LEGACY_SETTINGS_FILE == PROJECT_ROOT / "user_settings.json"
