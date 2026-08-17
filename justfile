# LiveTranslate developer task runner (SelfServe P0-A6).
# One entry point for every common workflow: `just <recipe>`.
# Requires: uv (https://docs.astral.sh/uv/) — just itself is optional sugar
# over the same commands; see README for the plain-uv equivalents.

_default:
    @just --list

# --- environment -------------------------------------------------------------

# Interactive-ish setup: pick the hardware variant, then sync.
#   CPU-only:      just setup-cpu
#   NVIDIA (CUDA): just setup-cuda
# Mirrors (China): UV_DEFAULT_INDEX=https://pypi.tuna.tsinghua.edu.cn/simple just setup-*
setup-cpu:
    uv sync --extra engine-funasr --extra engine-whisper \
        --index "pytorch=https://download.pytorch.org/whl/cpu" \
        --index-strategy unsafe-best-match

setup-cuda:
    uv sync --extra engine-funasr --extra engine-whisper

# --- daily development --------------------------------------------------------

dev:
    uv run livetranslate

test:
    uv run ruff check .
    uv run ruff format --check .
    uv run pytest tests/
    uv run mypy src

# --- packaging ----------------------------------------------------------------

# One-command Windows packaging (builds app + sidecar + Inno setup + portable
# zip, then runs the frozen smoke test).
package:
    pwsh -File scripts/package_windows.ps1

# Minimal Windows installer only (setup.exe): sync + onedir + tools\uv.exe +
# iscc. Skips sidecar/portable/smoke/preload — engines install on demand.
installer:
    pwsh -File scripts/package_windows.ps1 -SetupOnly

smoke:
    uv run pyinstaller packaging/livetranslate.spec --noconfirm
    dist/LiveTranslate/LiveTranslate.exe --smoke

# Regenerate the cpu/cu126/cu128 variant requirements (pinned + hashed).
engine-variants:
    uv run python scripts/build_runtime_variants.py
