"""Tests for the ASR engine registry and per-platform recommendation."""

from livetranslate.asr.registry import ENGINE_REGISTRY, recommend_engine
from livetranslate.platform.system import AcceleratorInfo


class TestRegistry:
    def test_all_planned_engines_present(self):
        assert set(ENGINE_REGISTRY) == {
            "faster-whisper",
            "sensevoice-funasr",
            "sensevoice-onnx",
            "funasr-nano",
            "anime-whisper",
            "remote",
        }

    def test_extras_only_declared_where_needed(self):
        assert ENGINE_REGISTRY["sensevoice-onnx"].extras == (
            "engine-sensevoice-onnx",
        )  # numpy fbank frontend lives in base; the ONNX model gates status
        assert ENGINE_REGISTRY["faster-whisper"].extras == ("engine-whisper",)

    def test_every_engine_supports_at_least_one_platform(self):
        for spec in ENGINE_REGISTRY.values():
            assert spec.platforms

    def test_worker_ready_matches_worker_factories(self):
        """ASR-1: worker_ready must mirror asr/worker._ENGINE_FACTORIES
        (plus the in-process remote engine). A declared-but-unwired engine
        must be flagged, never selectable as if the extras were merely missing."""
        from livetranslate.asr.worker import _ENGINE_FACTORIES

        id_to_worker = {
            "faster-whisper": "whisper",
            "sensevoice-funasr": "funasr",
            "sensevoice-onnx": "sensevoice-onnx",
            "funasr-nano": "funasr",
            "anime-whisper": "anime-whisper",
            "remote": "remote",  # in-process HTTP client, no worker process
        }
        worker_ids = set(_ENGINE_FACTORIES) | {"remote"}
        for engine_id, spec in ENGINE_REGISTRY.items():
            effective = id_to_worker.get(engine_id, engine_id)
            if effective in worker_ids:
                assert spec.worker_ready, f"{engine_id} has a factory but is not worker_ready"
            else:
                assert not spec.worker_ready, f"{engine_id} claims worker_ready but has none"


class TestRecommend:
    def test_windows_cuda(self):
        assert recommend_engine(AcceleratorInfo("cuda", "RTX 4090")) == "faster-whisper"

    def test_windows_cpu(self):
        assert recommend_engine(AcceleratorInfo("cpu")) == "sensevoice-onnx"
