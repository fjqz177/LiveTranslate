"""Regression tests for model_cache detection logic.

Reproduces the three historical cache-layout bugs:
- ModelScope 1.38+ snapshot layout change (2026-07-11)
- HF empty-dir / interrupted-download false positives (2026-04-18)
- Qwen3-0.6B weights missing from nano models (2026-07-11)
"""

from pathlib import Path

import pytest

from livetranslate.modeling.cache import (
    _hf_repo_complete,
    _ms_model_path,
    get_local_model_path,
    is_asr_cached,
    list_local_faster_whisper_models,
    qwen_weights_present,
    resolve_custom_whisper_model,
)


def _write(path, content: bytes = b"x"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


# ── ModelScope cache layouts ──


class TestModelScopeLayouts:
    @pytest.mark.parametrize(
        "layout",
        [
            "iic/SenseVoiceSmall",  # <=1.37 explicit cache_dir
            "models/iic/SenseVoiceSmall",  # 1.34~1.37 env-default
            "hub/models/iic/SenseVoiceSmall",  # hub tree
            "hub/iic/SenseVoiceSmall",  # older hub tree
        ],
    )
    def test_legacy_layouts_detected(self, tmp_path, layout):
        target = tmp_path / "modelscope" / layout
        target.mkdir(parents=True)
        assert _ms_model_path("iic", "SenseVoiceSmall", tmp_path).exists()

    def test_ms_138_snapshot_layout_detected(self, tmp_path):
        snap = (
            tmp_path
            / "modelscope"
            / "models"
            / "iic--SenseVoiceSmall"
            / "snapshots"
            / "abc123"
        )
        snap.mkdir(parents=True)
        found = _ms_model_path("iic", "SenseVoiceSmall", tmp_path)
        assert found == snap

    def test_ms_fallback_path_when_nothing_cached(self, tmp_path):
        found = _ms_model_path("iic", "SenseVoiceSmall", tmp_path)
        assert not found.exists()
        assert found.name == "SenseVoiceSmall"

    def test_is_asr_cached_funasr_via_ms_layout(self, tmp_path):
        (tmp_path / "modelscope" / "iic" / "SenseVoiceSmall").mkdir(parents=True)
        assert is_asr_cached(
            "funasr", "sensevoice-small", "ms", models_dir=tmp_path
        )

    def test_is_asr_cached_not_cached_when_empty(self, tmp_path):
        assert not is_asr_cached(
            "funasr", "sensevoice-small", "ms", models_dir=tmp_path
        )


# ── HuggingFace interrupted downloads ──


class TestHfRepoComplete:
    def test_complete_snapshot_over_min_bytes(self, tmp_path):
        _write(
            tmp_path / "huggingface" / "hub" / "models--a--b" / "snapshots" / "s1" / "model.bin",
            b"x" * 100,
        )
        assert _hf_repo_complete("a", "b", min_bytes=10, models_dir=tmp_path)

    def test_below_min_bytes_not_complete(self, tmp_path):
        _write(
            tmp_path / "huggingface" / "hub" / "models--a--b" / "snapshots" / "s1" / "model.bin",
            b"x" * 5,
        )
        assert not _hf_repo_complete("a", "b", min_bytes=10, models_dir=tmp_path)

    def test_incomplete_blob_not_complete(self, tmp_path):
        # .incomplete blobs from an aborted download must not count as cached
        _write(
            tmp_path
            / "huggingface"
            / "hub"
            / "models--a--b"
            / "snapshots"
            / "s1"
            / "model.bin.incomplete",
            b"x" * 100,
        )
        assert not _hf_repo_complete("a", "b", min_bytes=10, models_dir=tmp_path)

    def test_broken_symlink_not_complete(self, tmp_path):
        snap = tmp_path / "huggingface" / "hub" / "models--a--b" / "snapshots" / "s1"
        snap.mkdir(parents=True)
        try:
            (snap / "blob").symlink_to(tmp_path / "does-not-exist")
        except (OSError, NotImplementedError):
            pytest.skip("symlinks unavailable on this system")
        assert not _hf_repo_complete("a", "b", min_bytes=10, models_dir=tmp_path)

    def test_empty_snapshot_dir_not_complete(self, tmp_path):
        (tmp_path / "huggingface" / "hub" / "models--a--b" / "snapshots" / "s1").mkdir(
            parents=True
        )
        assert not _hf_repo_complete("a", "b", models_dir=tmp_path)


# ── Qwen weights for nano models ──


class TestQwenWeights:
    def test_no_qwen_subdir_counts_as_present(self, tmp_path):
        assert qwen_weights_present(tmp_path)

    def test_empty_qwen_subdir_missing(self, tmp_path):
        (tmp_path / "Qwen3-0.6B").mkdir()
        assert not qwen_weights_present(tmp_path)

    def test_qwen_safetensors_present(self, tmp_path):
        _write(tmp_path / "Qwen3-0.6B" / "model.safetensors")
        assert qwen_weights_present(tmp_path)

    def test_nano_not_cached_without_qwen_weights(self, tmp_path):
        (tmp_path / "modelscope" / "FunAudioLLM" / "Fun-ASR-Nano-2512").mkdir(
            parents=True
        )
        (tmp_path / "modelscope" / "FunAudioLLM" / "Fun-ASR-Nano-2512" / "Qwen3-0.6B").mkdir()
        assert not is_asr_cached(
            "funasr", "funasr-nano-2512", "ms", models_dir=tmp_path
        )

    def test_nano_cached_with_qwen_weights(self, tmp_path):
        model_dir = tmp_path / "modelscope" / "FunAudioLLM" / "Fun-ASR-Nano-2512"
        _write(model_dir / "Qwen3-0.6B" / "model.safetensors")
        assert is_asr_cached(
            "funasr", "funasr-nano-2512", "ms", models_dir=tmp_path
        )


# ── Anime-Whisper ──


class TestAnimeWhisper:
    def test_cached_with_weights_and_config(self, tmp_path):
        snap = (
            tmp_path
            / "huggingface"
            / "hub"
            / "models--litagin--anime-whisper"
            / "snapshots"
            / "s1"
        )
        _write(snap / "model.safetensors")
        _write(snap / "config.json")
        assert is_asr_cached("anime-whisper", hub="hf", models_dir=tmp_path)

    def test_not_cached_without_weights(self, tmp_path):
        snap = (
            tmp_path
            / "huggingface"
            / "hub"
            / "models--litagin--anime-whisper"
            / "snapshots"
            / "s1"
        )
        _write(snap / "config.json")
        assert not is_asr_cached("anime-whisper", hub="hf", models_dir=tmp_path)


# ── get_local_model_path ──


class TestGetLocalModelPath:
    def test_ms_preferred(self, tmp_path):
        ms = tmp_path / "modelscope" / "iic" / "SenseVoiceSmall"
        ms.mkdir(parents=True)
        hf_snap = (
            tmp_path
            / "huggingface"
            / "hub"
            / "models--FunAudioLLM--SenseVoiceSmall"
            / "snapshots"
            / "s1"
        )
        hf_snap.mkdir(parents=True)
        result = get_local_model_path(
            "funasr", hub="ms", funasr_model="sensevoice-small", models_dir=tmp_path
        )
        assert Path(result) == ms

    def test_hf_fallback(self, tmp_path):
        hf_snap = (
            tmp_path
            / "huggingface"
            / "hub"
            / "models--FunAudioLLM--SenseVoiceSmall"
            / "snapshots"
            / "s1"
        )
        hf_snap.mkdir(parents=True)
        result = get_local_model_path(
            "funasr", hub="ms", funasr_model="sensevoice-small", models_dir=tmp_path
        )
        assert Path(result) == hf_snap

    def test_none_when_missing(self, tmp_path):
        assert (
            get_local_model_path(
                "funasr", hub="ms", funasr_model="sensevoice-small", models_dir=tmp_path
            )
            is None
        )


# ── Local faster-whisper discovery ──


class TestLocalWhisperDiscovery:
    def test_finds_custom_model_dir(self, tmp_path):
        _write(tmp_path / "my-whisper" / "model.bin")
        _write(tmp_path / "my-whisper" / "config.json")
        entries = list_local_faster_whisper_models(tmp_path)
        assert [e["name"] for e in entries] == ["my-whisper"]

    def test_ignores_builtin_cache(self, tmp_path):
        _write(
            tmp_path
            / "huggingface"
            / "hub"
            / "models--Systran--faster-whisper-tiny"
            / "snapshots"
            / "s1"
            / "model.bin"
        )
        _write(
            tmp_path
            / "huggingface"
            / "hub"
            / "models--Systran--faster-whisper-tiny"
            / "snapshots"
            / "s1"
            / "config.json"
        )
        assert list_local_faster_whisper_models(tmp_path) == []

    def test_requires_both_bin_and_config(self, tmp_path):
        _write(tmp_path / "half" / "model.bin")
        assert list_local_faster_whisper_models(tmp_path) == []

    def test_resolve_custom_relative_path(self, tmp_path):
        # Mirror production layout: models/ sits next to the custom dir,
        # relative paths resolve against models_dir.parent (the app root).
        app = tmp_path / "app"
        models_dir = app / "models"
        _write(app / "rel-whisper" / "model.bin")
        _write(app / "rel-whisper" / "config.json")
        resolved = resolve_custom_whisper_model("rel-whisper", models_dir=models_dir)
        assert resolved == str((app / "rel-whisper").resolve())

    def test_resolve_builtin_size_returns_none(self, tmp_path):
        assert resolve_custom_whisper_model("tiny", models_dir=tmp_path) is None
