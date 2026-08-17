"""One-command dev workflows via uv (no extra tools, no justfile).

    uv run livetranslate-check      # full quality gate: ruff + format + pytest + mypy
    uv run livetranslate-package    # Windows packaging (args pass through to scripts/package_windows.ps1)

Everything else is plain uv:

    uv sync --extra engine-funasr --extra engine-whisper   # setup (NVIDIA; CPU variant in README)
    uv run livetranslate                                   # dev run
    uv run livetranslate --smoke                           # dev smoke (offscreen, auto-quit)
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

# src/livetranslate/devtools.py -> repository root
ROOT = Path(__file__).resolve().parents[2]

# Quality gate steps, in commit order (ruff -> format -> pytest -> mypy).
_GATE: list[list[str]] = [
    ["ruff", "check", "."],
    ["ruff", "format", "--check", "."],
    ["pytest", "tests/"],
    ["mypy", "src"],
]


def _run(argv: list[str]) -> int:
    print(f"$ {' '.join(argv)}")
    proc = subprocess.run(argv, cwd=ROOT)
    return proc.returncode


def check_main() -> int:
    for step in _GATE:
        code = _run(step)
        if code != 0:
            print(f"\nFAILED: {' '.join(step)} (exit {code})")
            return code
    print("\nAll checks passed.")
    return 0


def package_main() -> int:
    if sys.platform != "win32":
        print("Windows packaging runs on Windows only (scripts/package_windows.ps1).")
        return 1
    # Prefer PowerShell 7; Windows 10 ships Windows PowerShell 5.1 only.
    shell = shutil.which("pwsh") or shutil.which("powershell")
    if shell is None:
        print("PowerShell not found — install PowerShell 7 or use Windows PowerShell.")
        return 1
    return _run([shell, "-File", "scripts/package_windows.ps1", *sys.argv[1:]])


if __name__ == "__main__":
    sys.exit(check_main())
