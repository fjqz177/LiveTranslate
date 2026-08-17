"""Generate runtime variant requirements (SelfServe P0-A7).

The frozen bundle ships pinned variant requirements so the embedded uv can
install engines on any hardware without re-resolving:

    runtime/requirements/cpu.txt    PyTorch CPU wheels
    runtime/requirements/cu126.txt  PyTorch cu126 wheels (the pyproject default)
    runtime/requirements/cu128.txt  PyTorch cu128 wheels (if torch publishes them)

Each file is `uv export` output: every package pinned with hashes, plus
per-package `--index-url` lines where uv resolved from the pytorch index.
The engine manager installs with
`uv pip install -r runtime/requirements/<variant>.txt --python <venv python>`
(mirror switching rewrites the index-url lines). Variants that fail to
resolve are skipped — the manager only offers variants whose file exists.
CI regenerates these on every release and diffs them for drift.

Usage:  uv run python scripts/build_runtime_variants.py
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REQ_DIR = ROOT / "runtime" / "requirements"

VARIANTS = [
    # (name, pytorch index override; None = pyproject default, cu126)
    ("cpu", "https://download.pytorch.org/whl/cpu"),
    ("cu126", None),
    ("cu128", "https://download.pytorch.org/whl/cu128"),
]


def build_variant(name: str, index_url: str | None) -> bool:
    out = REQ_DIR / f"{name}.txt"
    cmd = [
        "uv",
        "export",
        "--extra",
        "engine-funasr",
        "--extra",
        "engine-whisper",
        "--format",
        "requirements-txt",
        # The engine venv must contain engine deps ONLY. Without this, uv
        # emits "-e ." for the workspace project itself, and the install
        # resolves it against the calling process's CWD — which is
        # C:\Windows\system32 for Explorer-launched apps ("...does not
        # appear to be a Python project", measured on a user machine).
        "--no-emit-project",
        "-o",
        str(out),
    ]
    if index_url:
        cmd += ["--index", f"pytorch={index_url}"]
    cmd += ["--index-strategy", "unsafe-best-match"]
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        tail = (proc.stderr or "").strip().splitlines()[-3:]
        print(f"[skip] {name}: export failed ({'; '.join(tail)})")
        out.unlink(missing_ok=True)
        return False
    text = out.read_text(encoding="utf-8")
    if re.search(r"^\s*-e\s", text, flags=re.MULTILINE):
        print(f"[skip] {name}: export leaked an editable entry (-e .)")
        out.unlink(missing_ok=True)
        return False
    lines = text.count("\n")
    print(f"[ok]   {name}: {out.relative_to(ROOT)} ({lines} lines)")
    return True


def main() -> int:
    REQ_DIR.mkdir(parents=True, exist_ok=True)
    ok = True
    for name, index_url in VARIANTS:
        ok = build_variant(name, index_url) and ok
    if not ok:
        print(
            "WARNING: one or more variants were skipped. The engine manager "
            "only offers variants whose requirements file exists."
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
