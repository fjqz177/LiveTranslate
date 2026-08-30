# LiveTranslate · Real-Time Subtitle Translation

**Play any video, stream or call — see bilingual subtitles in real time.**

LiveTranslate captures system audio (speaker loopback) → speech recognition (VAD + ASR) → LLM translation → floating bilingual subtitles. Built for watching foreign videos, live streams, OBS capture and cross-border meetings.

The Chinese README is the primary one: [README.md](README.md).

## Features

- **System audio capture**: Windows WASAPI loopback — no mic-to-speaker hack, works for background playback
- **Real-time dual subtitles**: overlay with original + translation, standalone subtitle window for OBS, streaming output, context memory
- **Multiple ASR engines**: SenseVoice (zh/ja/ko/yue/en, recommended default), Whisper (faster-whisper), SenseVoice-ONNX (torch-free inference), Anime-Whisper, remote GPU server
- **Any OpenAI-compatible API**: DeepSeek, Qwen (Alibaba Cloud Bailian), OpenAI, local Ollama, custom endpoints; prompt presets (daily/esports/anime/WebID), streaming, JSON mode, thinking-model disable, per-model cost tracking
- **Built for watching**: global hotkeys, click-through, always-on-top, compact mode, 14 terminal themes, reduced motion (follows OS preference), memory/GPU monitor, eight-card diagnostics with redacted zip export
- **All data local**: settings/models/transcripts/logs stay on your machine; diagnostics archives are auto-redacted (no keys, paths or subtitle content)

## Platform support

- **Target platform: Windows 10/11** (primary dev + acceptance platform; WASAPI loopback + Win32 hotkeys verified locally). macOS/Linux are no longer targets (2026-08-30 saw the end of cross-platform scope).

Every degraded capability has a detect → degrade → guide path (Settings → General "Platform notes", Diagnostics panel). Nothing fails silently.

## Install

### Development build

Requires [uv](https://docs.astral.sh/uv/) (manages Python + deps; no system Python needed):

```bash
# Default engines (torch from the PyTorch index)
uv sync --extra engine-funasr --extra engine-whisper
uv run livetranslate

# CPU-only torch variant
uv sync --extra engine-funasr --extra engine-whisper \
  --index "pytorch=https://download.pytorch.org/whl/cpu" --index-strategy unsafe-best-match
```

The base dependency set is deliberately torch-free: VAD and the SenseVoice-ONNX engine run on onnxruntime; engine backends live in extras.

### Installers (final users)

- **Windows**: setup.exe `LiveTranslate-<version>-setup.exe` from the Release page. All data lives under `<install>\data\`. On first open the engine runtime (cpu/cu126 variant) is downloaded on-demand into `data\engines` based on your hardware and network — no pre-bundled offline engine.

The About page "Check for updates" verifies latest.json with Ed25519 before comparing versions; the installed build downloads setup.exe → verifies its sha256 → silently reinstalls via Inno.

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

- Quality gates (all green before committing): `uv run ruff check .`, `uv run ruff format --check .`, `uv run pytest tests/`, `uv run mypy src`
- Conventional Commits (English subject + Chinese description), no Co-Authored-By
- Architecture rules enforced by tests/test_architecture.py
- See [CONTRIBUTING.md](CONTRIBUTING.md) and [docs/development/](docs/development/)

## License

The app code is MIT-licensed (see LICENSE). Recognition models (SenseVoice, Whisper, Silero VAD, …) are third-party and follow their own licenses; see the model sources for details.
