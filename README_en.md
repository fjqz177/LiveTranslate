# LiveTranslate · Real-Time Subtitle Translation

**Play any video, stream or call — see bilingual subtitles in real time.**

LiveTranslate captures system audio (speaker loopback) → speech recognition (VAD + ASR) → LLM translation → floating bilingual subtitles. Built for watching foreign videos, live streams, OBS capture and cross-border meetings.

The Chinese README is the primary one: [README.md](README.md).

## Features

- **System audio capture**: Windows WASAPI loopback — no mic-to-speaker hack, works for background playback
- **Real-time dual subtitles**: overlay with original + translation, standalone subtitle window for OBS, streaming output, context memory
- **Multiple ASR engines**: SenseVoice-ONNX (torch-free inference, recommended default on CPU), Whisper (faster-whisper, recommended default on CUDA), SenseVoice (zh/ja/ko/yue/en, legacy torch path), Anime-Whisper (JP-anime specialized), remote GPU server
- **Any OpenAI-compatible API**: DeepSeek, Qwen (Alibaba Cloud Bailian), OpenAI, local Ollama, custom endpoints; prompt presets (daily/esports/anime/WebID), streaming, JSON mode, thinking-model disable, per-model cost tracking
- **Built for watching**: global hotkeys, click-through, always-on-top, compact mode, 14 terminal themes, reduced motion (follows OS preference), memory/GPU monitor, eight-card diagnostics with redacted zip export
- **All data local**: settings/models/transcripts/logs stay on your machine; diagnostics archives are auto-redacted (no keys, paths or subtitle content)

## Platform support

- **Target platform: Windows 10/11** (primary dev + acceptance platform; WASAPI loopback + Win32 hotkeys verified locally). macOS/Linux are no longer targets (2026-08-30 saw the end of cross-platform scope).

Every degraded capability has a detect → degrade → guide path (Settings → General "Platform notes", Diagnostics panel). Nothing fails silently.

## Install

### Installers (final users)

- **Windows**: setup.exe `LiveTranslate-<version>-setup.exe` from the Release page. All data lives under `<install>\data\`. On first open the engine runtime (cpu/cu126 variant) is downloaded on-demand into `data\engines` based on your hardware and network — no pre-bundled offline engine.

The About page has a single "Check for updates" button: it reads the GitHub Releases API (`api.github.com/repos/fjqz177/LiveTranslate/releases/latest`) and compares it against the current version by semver. When a newer version exists a dialog appears with a "Go to download" link to `github.com/fjqz177/LiveTranslate/releases/latest`, so you download and overwrite-install manually (overwriting does not lose your data — the program and data live separately in `app\` and `data\`). Current release artifacts are **unsigned** (no code-signing certificate yet; winget submission pending), so Windows SmartScreen may show an "unknown publisher" warning — expected.

### Development build

Requires [uv](https://docs.astral.sh/uv/) (manages Python + deps; no system Python needed):

```bash
# Default engines (torch from the PyTorch index)
uv sync --extra engine-funasr --extra engine-whisper
uv run livetranslate
uv run livetranslate --smoke        # smoke self-check (offscreen, auto-quit after 10s)
uv run livetranslate-pr             # authoritative quality gate (lock --check + ruff + mypy + pytest; --smoke / --git-audit extend it)
uv run livetranslate-package -SetupOnly   # build the Windows installer (dist\LiveTranslate-0.1.0-setup.exe)
uv run livetranslate-package -QuickOnedir # local quick onedir (skips variants/Inno/smoke; testing only)

# CPU-only torch variant
uv sync --extra engine-funasr --extra engine-whisper \
  --index "pytorch=https://download.pytorch.org/whl/cpu" --index-strategy unsafe-best-match

# Slow mirror first? set UV_DEFAULT_INDEX before syncing:
#   $env:UV_DEFAULT_INDEX="https://pypi.tuna.tsinghua.edu.cn/simple"
```

The base dependency set is deliberately torch-free: VAD and the SenseVoice-ONNX engine run on onnxruntime; engine backends live in extras.

The dev build keeps its runtime data (settings.json / models / transcripts / logs) in the repository root (`LIVETRANSLATE_PLATFORM_DIRS=1` falls back to platform dirs); the installer build keeps all of it under `<install>\data\`.

## Quick start (5 minutes)

1. First launch runs the wizard: recognition language (auto-detect by default) → target language → pick a translation provider template and paste credentials (or "configure later") → models and the engine runtime download as needed (the main UI opens only once that finishes)
2. Play a foreign video; subtitles appear in the overlay within ~30 seconds

| Hotkey | Action |
|---|---|
| Ctrl+Alt+P | Pause / resume |
| Ctrl+Alt+H | Show / hide overlay |
| Ctrl+Alt+S | Show / hide subtitle window |
| Ctrl+Alt+C | Clear subtitles |

(All rebindable in Settings → Recognition → Global hotkeys; conflicts are reported and reverted)

## Common scenarios

- **OBS streaming/recording**: enable the subtitle window (standalone, transparent background) and capture it in OBS; themes, outline and font size live in Settings → Subtitles
- **Watching raws**: recognition language "auto-detect", translate to your language; SenseVoice is strongest for zh/ja/ko/yue/en
- **Meetings / KYC calls**: the "WebID" prompt preset handles document/camera references better
- **Low-end machines**: switch the engine to SenseVoice-ONNX (no torch) or a small Whisper model; device → CPU

## Translation service configuration

Any OpenAI-compatible API works. Common templates: DeepSeek, Qwen (Alibaba Cloud Bailian), OpenAI, local Ollama. Highlights:

- **Streaming**: lower per-character latency (on by default)
- **JSON mode**: fewer filler words (turn off for services that lack json_object; repeated output is detected and reported)
- **Thinking models**: DeepSeek V4 / Qwen3 auto-send the disable-thinking setting to save tokens and latency
- **Context turns**: carry the last N translation turns for terminology consistency
- **Cost tracking**: enter per-model input/output unit price to see the session spend live in the overlay
- **Proxy**: none/system/custom three-state; network failures show matching guidance in the banner

See [docs/guide/translation.md](docs/guide/translation.md).

## Diagnostics & privacy

- Tray "Diagnostics": eight cards (platform capabilities / translation network / audio path / hotkeys / permissions / accelerator / storage / logs) + one-click copy summary + redacted zip export (API keys masked, paths folded, subtitle content excluded by default)
- All data is stored locally; crashes are not auto-reported. See [docs/privacy.md](docs/privacy.md)

## Documentation

- [docs/guide/quickstart.md](docs/guide/quickstart.md) — install & first run
- [docs/guide/translation.md](docs/guide/translation.md) — translation configuration
- [docs/guide/subtitles-obs.md](docs/guide/subtitles-obs.md) — subtitles, themes & OBS
- [docs/guide/hotkeys-and-tray.md](docs/guide/hotkeys-and-tray.md) — hotkeys, tray, updates
- [docs/platform/windows.md](docs/platform/windows.md) — Windows permissions & degradations
- [docs/faq.md](docs/faq.md) · [docs/privacy.md](docs/privacy.md)
- [docs/development/](docs/development/) — architecture & quality gates
- [docs/release.md](docs/release.md) — release flow & checklist

## Development

- Authoritative quality gate (all green before committing; shared by people, agents and CI): `uv run livetranslate-pr`; equivalently `uv lock --check` → `uv run ruff check .` → `uv run ruff format --check .` → `uv run mypy src` → `uv run pytest tests/`. Extensions: `--smoke` (frozen-style smoke), `--git-audit` (blocks runtime data from being committed)
- Conventional Commits (English subject + Chinese description), no Co-Authored-By
- Architecture rules enforced by tests/test_architecture.py
- See [CONTRIBUTING.md](CONTRIBUTING.md) and [docs/development/](docs/development/)

## License

The app code is MIT-licensed (see LICENSE). Recognition models are third-party and follow their own licenses: **SenseVoice** license is pending human review; **Whisper** (MIT); **Silero VAD** is **CC BY-NC 4.0 (non-commercial)** — replace it with a commercial-friendly VAD before any commercial use. The UI framework **PyQt6** is GPLv3 / commercial dual-licensed; confirm GPL compliance or obtain a commercial license before distributing. See docs/development/licenses.md.
