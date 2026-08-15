"""Tests for the ASR engine registry and per-platform recommendation."""

from livetranslate.asr.registry import ENGINE_REGISTRY, recommend_engine
from livetranslate.platform.system import AcceleratorInfo


class TestRegistry:
    def test_all_planned_engines_present(self):
        assert set(ENGINE_REGISTRY) == {
            "faster-whisper",
            "sensevoice-funasr",
            "sensevoice-onnx",
            "whisper-cpp",
            "mlx-whisper",
            "funasr-nano",
            "anime-whisper",
            "remote",
        }

    def test_extras_only_declared_where_needed(self):
        assert ENGINE_REGISTRY["sensevoice-onnx"].extras == (
            "engine-sensevoice-onnx",
        )  # torchaudio frontend
        assert ENGINE_REGISTRY["faster-whisper"].extras == ("engine-whisper",)
        assert ENGINE_REGISTRY["mlx-whisper"].platforms == ("darwin",)

    def test_every_engine_supports_at_least_one_platform(self):
        for spec in ENGINE_REGISTRY.values():
            assert spec.platforms


class TestRecommend:
    def test_windows_cuda(self):
        assert recommend_engine("win32", AcceleratorInfo("cuda", "RTX 4090")) == "faster-whisper"

    def test_windows_cpu(self):
        assert recommend_engine("win32", AcceleratorInfo("cpu")) == "sensevoice-onnx"

    def test_macos(self):
        assert recommend_engine("darwin", AcceleratorInfo("metal")) == "sensevoice-onnx"

    def test_linux_cuda(self):
        assert recommend_engine("linux", AcceleratorInfo("cuda")) == "faster-whisper"

    def test_linux_cpu(self):
        assert recommend_engine("linux", AcceleratorInfo("cpu")) == "sensevoice-onnx"
