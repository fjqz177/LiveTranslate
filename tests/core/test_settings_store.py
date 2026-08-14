"""Tests for settings_store.py — the single source of truth for settings."""

import json

import pytest

from settings_store import (
    SettingsStore,
    load_settings_from,
    save_settings_to,
)


@pytest.fixture
def store(tmp_path):
    return SettingsStore(tmp_path / "user_settings.json")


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


class TestStoreBasics:
    def test_load_missing_file_gives_empty(self, store):
        assert store.load() == {}
        assert store.exists() is False

    def test_load_from_disk(self, tmp_path):
        path = tmp_path / "s.json"
        path.write_text(json.dumps({"target_language": "ja"}), encoding="utf-8")
        store = SettingsStore(path)
        data = store.load()
        assert data["target_language"] == "ja"
        # migration normalizes the engine selection on every load
        assert data["asr_engine"] == "funasr"
        assert data["funasr_model"] == "sensevoice-small"

    def test_load_migrates_legacy_engine(self, tmp_path):
        path = tmp_path / "s.json"
        path.write_text(json.dumps({"asr_engine": "sensevoice"}), encoding="utf-8")
        store = SettingsStore(path)
        data = store.load()
        assert data["asr_engine"] == "funasr"
        assert data["funasr_model"] == "sensevoice-small"

    def test_seed_skips_disk(self, store):
        store.seed({"asr_engine": "sensevoice"})
        assert store.snapshot()["asr_engine"] == "funasr"
        assert store.exists() is False  # never persisted

    def test_snapshot_is_a_copy(self, store):
        store.update({"a": 1})
        snap = store.snapshot()
        snap["a"] = 999
        assert store.get("a") == 1


class TestStoreUpdate:
    def test_update_persists_and_signals(self, store):
        seen = []
        store.changed.connect(lambda k, v: seen.append((k, v)))
        store.update({"a": 1, "b": {"nested": True}})
        assert seen == [("a", 1), ("b", {"nested": True})]
        on_disk = json.loads(store.path.read_text(encoding="utf-8"))
        assert on_disk["a"] == 1

    def test_update_same_value_no_signal_no_save(self, store):
        store.update({"a": 1})
        seen = []
        store.changed.connect(lambda k, v: seen.append((k, v)))
        store.update({"a": 1})
        assert seen == []

    def test_update_without_save(self, store):
        store.update({"a": 1}, save=False)
        assert store.get("a") == 1
        assert store.path.exists() is False

    def test_data_reference_mutations_need_explicit_save(self, store):
        store.load()
        store.data["x"] = 5
        assert store.path.exists() is False
        store.save()
        assert json.loads(store.path.read_text(encoding="utf-8"))["x"] == 5
