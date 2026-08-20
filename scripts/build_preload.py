"""Pre-build engine variants for the offline installer (SelfServe P2-C1).

The full installer optionally ships ready-made engine venvs under
dist/preload/<variant>/ so an offline machine can run faster-whisper right
after install (the web installer channel downloads the same content instead).

This mirrors core/uv_runner's install command (same pinned requirements,
same official pytorch index), but writes a plain venv + meta.json — no
engine_runtime staging, because this runs once in CI, not on user machines.

Usage:  uv run python scripts/build_preload.py [--variants cpu,cu126] [--uv <path>]
Output: dist/preload/<variant>/.venv + meta.json (+ sha256 sidecar per dir)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
REQ_DIR = ROOT / "runtime" / "requirements"
PYPI_INDEX = "https://pypi.org/simple"
TORCH_INDEX = "https://download.pytorch.org/whl/{cu}"
APP_VERSION = os.environ.get("VERSION", "0.2.0").lstrip("v")


def _uv() -> str:
    if sys.platform == "win32":
        for candidate in (shutil.which("uv"), str(ROOT / ".tools" / "uv.exe")):
            if candidate:
                return candidate
    found = shutil.which("uv")
    if not found:
        raise SystemExit("uv not found on PATH")
    return found


def _venv_python(target: Path) -> Path:
    if sys.platform == "win32":
        return target / ".venv" / "Scripts" / "python.exe"
    return target / ".venv" / "bin" / "python"


def _run_uv(argv: list[str]) -> subprocess.CompletedProcess[str]:
    """uv emits UTF-8; locale-based text=True decoding (GBK) can crash the
    reader thread and leave stderr None — decode as UTF-8 with replacement."""
    return subprocess.run(argv, capture_output=True, encoding="utf-8", errors="replace")


def build_variant(variant: str, uv: str) -> Path:
    req = REQ_DIR / f"{variant}.txt"
    if not req.exists():
        raise SystemExit(f"missing requirements: {req}")
    target = DIST / "preload" / variant
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)

    venv_cmd = [uv, "venv", str(target / ".venv"), "--python", "3.12"]
    proc = _run_uv(venv_cmd)
    if proc.returncode != 0:
        raise SystemExit(f"uv venv failed: {(proc.stderr or '').strip()[-400:]}")

    install_cmd = [
        uv,
        "pip",
        "install",
        "-r",
        str(req),
        "--python",
        str(_venv_python(target)),
        "--index-url",
        PYPI_INDEX,
        "--extra-index-url",
        TORCH_INDEX.format(cu=variant),
        # Requirements carry per-package index annotations; first-index-wins
        # dead-ends otherwise (certifi on the pytorch mirror, measured).
        "--index-strategy",
        "unsafe-best-match",
    ]
    proc = _run_uv(install_cmd)
    if proc.returncode != 0:
        raise SystemExit(f"uv pip install failed: {(proc.stderr or '').strip()[-400:]}")
    print(f"[ok] preload/{variant} ready")
    return target


def write_meta(active: str, variants: list[str]) -> None:
    meta = {
        "schema": 1,
        "state": "ready",
        "active": active,
        "variants": {
            v: {"version": APP_VERSION, "complete": True, "installed_at": 0} for v in variants
        },
    }
    (DIST / "preload" / "meta.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def _zip_dir(zf: zipfile.ZipFile, src: Path, arc_prefix: str) -> None:
    for path in sorted(src.rglob("*")):
        if path.is_file():
            zf.write(path, f"{arc_prefix}/{path.relative_to(src).as_posix()}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--variants", default="cpu,cu126")
    parser.add_argument("--uv", default="")
    args = parser.parse_args()

    uv = args.uv or _uv()
    variants = [v.strip() for v in args.variants.split(",") if v.strip()]
    for variant in variants:
        build_variant(variant, uv)
    write_meta(variants[0], variants)

    # zip each preload dir for the web installer channel (C5), with sha256.
    # Zips live under dist/preload/ so release artifact globs (dist/*.zip)
    # never pick up these multi-GB bundles — latest.json does not reference
    # them; they are consumed by the offline/web-installer channels only.
    for variant in variants:
        src = DIST / "preload" / variant
        out = DIST / "preload" / f"LiveTranslate-preload-{variant}-{APP_VERSION}.zip"
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            _zip_dir(zf, src, variant)
        digest = hashlib.sha256(out.read_bytes()).hexdigest()
        (out.parent / f"{out.name}.sha256").write_text(digest + "\n", encoding="ascii")
        size_mb = out.stat().st_size / 1048576
        print(f"{out.name}  ({size_mb:.0f} MB, sha256 {digest})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
