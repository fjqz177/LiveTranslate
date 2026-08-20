"""ASR engine registry: capabilities, extras and per-platform defaults.

The GUI/panel reads this table to render engine choices (name, tier,
download size, required extras); recommend_engine() drives the first-run
wizard defaults from the detected accelerator (core/systeminfo.py).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from livetranslate.platform.system import AcceleratorInfo

EngineTier = Literal["recommended", "normal", "advanced", "legacy"]


@dataclass(frozen=True)
class EngineSpec:
    id: str
    display_name: str
    tier: EngineTier
    extras: tuple[str, ...] = ()  # engine-* groups required at runtime
    platforms: tuple[str, ...] = ()  # "win32" / "darwin" / "linux"
    download_gb: float = 0.0  # first-run model download estimate
    # ASR-1: whether the ASR worker actually has a factory for this engine
    # (asr/worker._ENGINE_FACTORIES). False = declared but not wired up yet
    # (binding lands with D13) — the UI must say so instead of pretending
    # the extras are missing.
    worker_ready: bool = True


ENGINE_REGISTRY: dict[str, EngineSpec] = {
    "faster-whisper": EngineSpec(
        id="faster-whisper",
        display_name="Whisper (faster-whisper)",
        tier="normal",
        extras=("engine-whisper",),
        platforms=("win32", "linux"),
        download_gb=1.5,  # medium; tiny ~0.08, large-v3 ~3
    ),
    "sensevoice-funasr": EngineSpec(
        id="sensevoice-funasr",
        display_name="FunASR (SenseVoice, legacy torch path)",
        tier="legacy",
        extras=("engine-funasr",),
        platforms=("win32", "linux", "darwin"),
        download_gb=1.0,
    ),
    "sensevoice-onnx": EngineSpec(
        id="sensevoice-onnx",
        display_name="SenseVoice (ONNX)",
        tier="recommended",
        extras=("engine-sensevoice-onnx",),
        platforms=("win32", "linux", "darwin"),
        download_gb=0.9,  # onnx export of SenseVoiceSmall
    ),
    "whisper-cpp": EngineSpec(
        id="whisper-cpp",
        display_name="Whisper (whisper.cpp)",
        tier="recommended",
        extras=("engine-whispercpp",),
        platforms=("darwin", "linux", "win32"),
        download_gb=1.5,
        worker_ready=False,  # binding lands with D13
    ),
    "mlx-whisper": EngineSpec(
        id="mlx-whisper",
        display_name="Whisper (MLX)",
        tier="recommended",
        extras=("engine-mlx",),
        platforms=("darwin",),
        download_gb=1.5,
        worker_ready=False,  # binding lands with D13
    ),
    "funasr-nano": EngineSpec(
        id="funasr-nano",
        display_name="Fun-ASR-Nano (GGUF)",
        tier="advanced",
        extras=("engine-nano",),
        platforms=("win32", "linux", "darwin"),
        download_gb=0.4,
    ),
    "anime-whisper": EngineSpec(
        id="anime-whisper",
        display_name="Anime-Whisper (ja)",
        tier="normal",
        extras=("engine-whisper",),
        platforms=("win32", "linux"),
        download_gb=3.0,
    ),
    "remote": EngineSpec(
        id="remote",
        display_name="Remote Whisper (LAN GPU server)",
        tier="normal",
        platforms=("win32", "linux", "darwin"),
        download_gb=0.0,
    ),
}


def recommend_engine(platform: str, accel: AcceleratorInfo) -> str:
    """First-run default per platform + accelerator (调研结论, §4.5)."""
    if platform == "win32":
        return "faster-whisper" if accel.kind == "cuda" else "sensevoice-onnx"
    if platform == "darwin":
        # D13 spike picks whisper-cpp vs mlx-whisper as the default;
        # SenseVoice-onnx (CoreML/CPU) is the safe common denominator.
        return "sensevoice-onnx"
    # Linux
    return "faster-whisper" if accel.kind == "cuda" else "sensevoice-onnx"
