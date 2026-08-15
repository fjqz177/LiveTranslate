"""Torch-free accelerator detection.

The base install has no torch, so CUDA/Metal presence must be probed without
it: nvcuda.dll on Windows, nvidia-smi / procfs on Linux, machine arch on
macOS. Engine extras may later cross-check with torch.cuda when available,
but the pipeline never depends on that.
"""

from __future__ import annotations

import ctypes
import platform
import shutil
import subprocess
import sys

from livetranslate.platform.system import AcceleratorInfo


def _run(argv: list[str], timeout: float = 5.0) -> str:
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, check=False)
        return proc.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def _cuda_windows() -> tuple[bool, str]:
    try:
        ctypes.WinDLL("nvcuda.dll")  # raises OSError when absent
    except OSError:
        return False, ""
    name = _run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], timeout=5.0)
    return True, name.splitlines()[0] if name else "NVIDIA GPU"


def _cuda_linux() -> tuple[bool, str]:
    name = _run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], timeout=5.0)
    if name:
        return True, name.splitlines()[0]
    try:
        with open("/proc/driver/nvidia/version", encoding="utf-8") as fh:
            header = fh.readline()
    except OSError:
        return False, ""
    return bool(header), "NVIDIA GPU"


def detect_accelerator() -> AcceleratorInfo:
    """Best-effort accelerator probe; always fast and never raises."""
    if sys.platform == "win32":
        ok, name = _cuda_windows()
        return AcceleratorInfo("cuda", name) if ok else AcceleratorInfo("cpu")
    if sys.platform == "darwin":
        if platform.machine() == "arm64":
            return AcceleratorInfo("metal", "Apple Silicon")
        return AcceleratorInfo("cpu")
    ok, name = _cuda_linux()
    return AcceleratorInfo("cuda", name) if ok else AcceleratorInfo("cpu")


def nvidia_smi_available() -> bool:
    """True when the nvidia-smi CLI is on PATH (used for richer probing)."""
    return shutil.which("nvidia-smi") is not None
