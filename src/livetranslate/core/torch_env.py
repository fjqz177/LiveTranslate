"""Validation of the recorded torch variant vs the installed torch build.

The .venv/.torch-index marker (written by install.ps1 / bootstrap.ps1) is
the only record of which PyTorch variant the environment was synced with.
A silent mismatch (e.g. a stray `uv run` without the index flag) reinstalls
torch and changes the variant; check_variant() detects that at startup.
"""

import logging
from pathlib import Path

from livetranslate.core.paths import PROJECT_ROOT

log = logging.getLogger("LiveTranslate.TorchEnv")

# Recorded variant -> CUDA version prefix reported by torch.version.cuda
EXPECTED_CUDA = {"cu126": "12.6", "cu128": "12.8", "cpu": None}

# Written by install.ps1 / bootstrap.ps1; must stay inside the venv.
DEFAULT_MARKER_PATH = PROJECT_ROOT / ".venv" / ".torch-index"


def read_recorded_variant(marker_path: Path | str | None = None) -> str | None:
    path = Path(marker_path) if marker_path is not None else DEFAULT_MARKER_PATH
    try:
        text = path.read_text(encoding="ascii").strip()
    except OSError:
        return None
    return text or None


def installed_cuda_version() -> str | None:
    import torch

    try:
        return torch.version.cuda or None
    except AttributeError:
        return None


def variant_matches(recorded: str | None, cuda_version: str | None) -> bool:
    """True when the installed torch build matches the recorded variant."""
    if recorded == "cpu":
        return cuda_version is None
    expected = EXPECTED_CUDA.get(recorded or "")
    if expected is None:
        return False  # unknown recorded variant
    return cuda_version is not None and cuda_version.startswith(expected)


def check_variant(marker_path=None) -> tuple[str | None, str | None, bool]:
    """Read the marker, inspect torch and compare.

    Returns (recorded_variant, installed_cuda_version, matches).
    """
    recorded = read_recorded_variant(marker_path)
    cuda_version = installed_cuda_version()
    return recorded, cuda_version, variant_matches(recorded, cuda_version)
