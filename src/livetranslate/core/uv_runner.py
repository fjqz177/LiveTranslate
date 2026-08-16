"""Embedded uv runner (SelfServe P1-B2): install engine variants.

Frozen builds ship `tools/uv.exe` next to `app\\` and `data\\`; dev runs use
the uv on PATH. Variant requirements (runtime/requirements/<variant>.txt,
bundled into the frozen app) are pinned + hashed exports, so installing is
`uv pip install -r` into the staging venv — no resolution drift on user
machines, exactly the "networked but never re-resolved" contract.

Mirror selection rewrites the PyPI index URL; the pytorch wheel index
follows the variant (cpu / cu126 / cu128). All state changes go through
engine_runtime's staging protocol (begin/complete/abort).
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from livetranslate.core import engine_runtime as er
from livetranslate.core.paths import PROJECT_ROOT

log = logging.getLogger("LiveTranslate.UvRunner")

ProgressCb = Callable[[str], None]

PYPI_MIRRORS = {
    "official": "https://pypi.org/simple",
    "tsinghua": "https://pypi.tuna.tsinghua.edu.cn/simple",
    "aliyun": "https://mirrors.aliyun.com/pypi/simple",
}
# pytorch wheel index per variant: official vs aliyun pytorch-wheels mirror
# (availability verified during P2-C3; official is the safe default).
PYTORCH_WHEELS = {
    "official": "https://download.pytorch.org/whl/{cu}",
    "aliyun": "https://mirrors.aliyun.com/pytorch-wheels/{cu}",
}
VARIANTS = ("cpu", "cu126", "cu128")
DEFAULT_MIRROR = "official"


class UvRunnerError(RuntimeError):
    """uv invocation failed (missing binary, bad variant, install error)."""


def uv_binary() -> Path | None:
    """Frozen: <install root>\\tools\\uv(.exe); dev: uv on PATH."""
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent  # <install>\app
        for name in ("uv.exe", "uv"):
            candidate = exe_dir.parent / "tools" / name
            if candidate.exists():
                return candidate
        return None
    found = shutil.which("uv")
    return Path(found) if found else None


def venv_python(staging: Path) -> Path:
    if os.name == "nt":
        return staging / ".venv" / "Scripts" / "python.exe"
    return staging / ".venv" / "bin" / "python"


def requirements_file(variant: str) -> Path:
    if variant not in VARIANTS:
        raise UvRunnerError(f"unknown variant: {variant!r}")
    path = PROJECT_ROOT / "runtime" / "requirements" / f"{variant}.txt"
    if not path.exists():
        raise UvRunnerError(f"variant requirements missing: {path}")
    return path


def _resolve_mirror(mirror: str) -> str:
    if mirror == "auto":
        mirror = DEFAULT_MIRROR
    if mirror not in PYPI_MIRRORS:
        raise UvRunnerError(f"unknown pypi mirror: {mirror!r}")
    return PYPI_MIRRORS[mirror]


def _resolve_torch_index(variant: str, torch_mirror: str) -> str:
    if torch_mirror == "auto":
        torch_mirror = DEFAULT_MIRROR
    if torch_mirror not in PYTORCH_WHEELS:
        raise UvRunnerError(f"unknown torch mirror: {torch_mirror!r}")
    return PYTORCH_WHEELS[torch_mirror].format(cu=variant)


def _emit(cb: ProgressCb | None, message: str) -> None:
    if cb:
        cb(message)
    log.info("%s", message)


def install_variant(
    variant: str,
    *,
    app_version: str,
    pypi_mirror: str = "auto",
    torch_mirror: str = "auto",
    python_version: str = "3.12",
    progress_cb: ProgressCb | None = None,
) -> Path:
    """Install one engine variant into the engine area (staging protocol).

    Returns the installed variant dir. Raises UvRunnerError on failure; the
    engine area is rolled back (abort_install) and resumable.
    """
    uv = uv_binary()
    if uv is None:
        raise UvRunnerError(
            "uv not found: frozen builds need tools/uv(.exe) next to app\\; "
            "dev runs need uv on PATH (https://docs.astral.sh/uv/)"
        )
    req = requirements_file(variant)
    pypi_url = _resolve_mirror(pypi_mirror)
    torch_url = _resolve_torch_index(variant, torch_mirror)

    staging = er.begin_install(variant, app_version)
    _emit(progress_cb, f"creating venv: {variant}")

    venv_cmd = [str(uv), "venv", str(staging / ".venv"), "--python", python_version]
    proc = subprocess.run(venv_cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        er.abort_install(variant)
        raise UvRunnerError(f"uv venv failed: {proc.stderr.strip()[-400:]}")

    python = venv_python(staging)
    if not python.exists():
        er.abort_install(variant)
        raise UvRunnerError(f"venv python missing: {python}")

    install_cmd = [
        str(uv),
        "pip",
        "install",
        "-r",
        str(req),
        "--python",
        str(python),
        "--index-url",
        pypi_url,
        "--extra-index-url",
        torch_url,
    ]
    _emit(progress_cb, f"installing {variant} (pypi: {pypi_url}, torch: {torch_url})")

    proc = subprocess.run(install_cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        tail = proc.stderr.strip()[-400:]
        er.abort_install(variant)
        raise UvRunnerError(f"uv pip install failed: {tail}")

    er.complete_install(variant)
    _emit(progress_cb, f"variant ready: {variant}")
    return er.variant_dir(variant)
