# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

LiveTranslate is a real-time audio translation system for video players. It captures system audio via loopback, runs speech recognition, and translates via LLM APIs, displaying results in a transparent overlay.

**Current phase**: full rewrite on the `rewrite` branch per 重做执行计划.md (Windows-only prototype → three-platform product). Executed so far: Phase 0 (baseline fix, CI skeleton), Phase 1 (src layout, uv workspace, torch-free base deps with engine extras, platformdirs data dirs, quality tooling). Phase 2 (platform abstraction layer) is next.

## Running

All environment management goes through uv (Python, dependencies, venv managed from `pyproject.toml` + `uv.lock`; no system Python needed):

```bash
# Base deps + default engines (Windows/Linux; torch comes from the pytorch index)
uv sync --extra engine-funasr --extra engine-torch-vad --extra engine-whisper
uv run livetranslate        # console-script entry (src/livetranslate/__main__.py)

# CPU-only torch variant:
uv sync --extra engine-funasr --extra engine-torch-vad --extra engine-whisper \
  --index "pytorch=https://download.pytorch.org/whl/cpu" --index-strategy unsafe-best-match
```

- The **base dependency set is deliberately torch-free**: VAD (Phase 2) and SenseVoice (Phase 5) move to onnxruntime, whisper runs on ctranslate2/whisper.cpp/mlx. `engine-*` extras own the backends; `engine-torch-vad` is temporary (Phase 1 only, deleted when VAD switches to onnx).
- The old launcher family (install.bat/ps1, start.bat, update.bat, build_release.ps1, release_templates/) and the `.torch-index` variant mechanism are **deleted**. Never resurrect them; the installers arrive in Phase 7 and the update model is signed manifests, not git pull.
- Never mix in `pip install` — `uv sync` prunes packages that are not in the lockfile. Ad-hoc tools: `uvx` (e.g. `uvx ruff`).

Quality gates (all must be green; run before committing):

```bash
uv run ruff check . && uv run ruff format --check .
uv run pytest tests/
uv run mypy src       # progressive: core is strict, see [tool.mypy] overrides
```

## Architecture

Layered package under `src/livetranslate/` (all `__init__.py` files are empty; dependency direction enforced by `tests/test_architecture.py`):

```
src/livetranslate/__main__.py    The ONLY entry point. Owns the import order:
                                 apply_cache_env() before torch; torch before
                                 PyQt6 (Windows-only DLL conflict, gated by
                                 sys.platform).
  |-- src/livetranslate/app.py    Composition root: setup_logging, MainApp, main()
  |-- src/livetranslate/core/     Pure core — no Qt, no engines
  |   |-- paths.py                Runtime paths: portable mode > platformdirs >
  |   |                           legacy ./models/ fallback; PROJECT_ROOT anchor
  |   |-- settings.py             Pure persistence: atomic writes, canonical
  |   |                           SETTINGS_FILE, legacy user_settings.json
  |   |                           one-way migration on first load
  |   |-- i18n.py / theme.py / segment_text.py / translator.py /
  |   |   pipeline.py / transcript_writer.py / benchmark.py
  |-- src/livetranslate/modeling/ Model tables / cache / download (models_dir
  |                              parameterized; manager re-exports registry/cache)
  |-- src/livetranslate/audio/    capture.py (WASAPI via pyaudiowpatch; Phase 2
  |                              splits it into AudioBackend + backends/) and
  |                              vad/ (processor / scorer / segmenter; Phase 2
  |                              switches Silero to onnxruntime)
  |-- src/livetranslate/asr/      protocol.py (engine contract) / worker.py (ASR
  |                              subprocess entry) / client.py / controller.py /
  |                              remote.py / engines/ (whisper, sensevoice,
  |                              funasr, funasr_nano, anime_whisper) / vendor/
  |-- src/livetranslate/ui/       All Qt code: app_shell, overlay,
  |                              subtitle_window/settings, settings_bridge,
  |                              dialogs, log_window, hotkeys (Win32), panel/
  |-- src/livetranslate/platform/ Phase 2: hotkeys/system/window/permissions
  |                              protocols with per-OS backends
  ```

Dependency rules (asserted in `tests/test_architecture.py`): `core` never imports Qt; `modeling`/`audio`/`asr` never import Qt or `ui`; `ui` never imports `asr/engines` (only the worker process loads engine backends); `livetranslate.app` is the composition root and nothing inside the package imports it (except `__main__.py`); the repository root contains **no .py modules**.

### Threading / Process Model

- **Main thread**: Qt event loop (all UI)
- **Capture thread**: `Pipeline._capture_loop` reads audio and runs VAD
- **ASR queue thread**: `Pipeline._asr_loop` drains VAD segments and calls `AsrController.transcribe()`
- **ASR worker process**: `livetranslate/asr/worker.py` owns the concrete ASR backend/model and runs inference over `multiprocessing.Pipe`
- Cross-thread UI updates use **Qt signals**; ASR readiness tracked by `AsrController.ready`

### Configuration & Data

- `config.yaml` - shipped defaults (audio, ASR, translation, subtitle)
- `settings.json` - runtime settings at `user_config_dir("LiveTranslate")/settings.json` (Windows: `%APPDATA%\LiveTranslate`); pre-rewrite `user_settings.json` at the repo root is **migrated one-way on first load** and kept as a backup
- Models at `models_dir()`: portable root if portable mode, else legacy repo-root `./models/` when present (never moved), else `user_data_dir/LiveTranslate/models`. `apply_cache_env()` sets MODELSCOPE_CACHE/HF_HOME/TORCH_HOME before torch import
- Transcripts at `user_data_dir/LiveTranslate/transcripts`, logs at `user_log_dir/LiveTranslate`
- Portable mode: `LIVETRANSLATE_PORTABLE=1` or a `portable.ini` next to the executable/repo root puts all data back next to the app

### Model Config (unchanged user-facing shape)

Each model in settings has: `name`, `api_base`, `api_key`, `model`, `proxy` ("none"/"system"/custom URL), and optional per-model flags: `no_system_role`, `no_think` (DeepSeek `extra_body={"thinking":{"type":"disabled"}}`, Qwen `{"enable_thinking":False}`), `streaming`, `json_response`, `context_turns`, `input_price`/`output_price`, `overrides` (temperature/top_p/max_tokens/frequency_penalty/presence_penalty/seed), `extra_body`. `Translator._build_request_kwargs()` is the single request-assembly point.

## Key Patterns

- `torch` must be imported before PyQt6 **on Windows only** (pytorch#166628); the shim gates it by `sys.platform`, and `app.py` treats torch as optional (`torch = None` fallback)
- Engine groups (`engine-*` extras) may be absent at runtime: the GUI must never hard-import torch/funasr/faster_whisper; workers fail gracefully with a user-facing "install engine" message
- Settings writes are atomic (tmp + replace); load failures recover to defaults and keep a backup
- Changelog: `i18n/CHANGELOG_{lang}.md` rendered as HTML in the settings changelog page
- Commit messages: Conventional Commits in English, no Co-Authored-By; quality gates must be green before committing

## Language & Style

- Respond in Chinese
- Code comments in English only where critical
- Commit messages without Co-Authored-By
