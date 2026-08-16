# LiveTranslate · Real-Time Subtitle Translation

**Play any video, stream or call — see bilingual subtitles in real time.**

LiveTranslate captures system audio (speaker loopback) → speech recognition (VAD + ASR) → LLM translation → floating bilingual subtitles. Built for watching foreign videos, live streams, OBS capture and cross-border meetings.

The Chinese README is the primary one: [README.md](README.md).

## Features

- **System audio capture**: Windows WASAPI loopback, macOS three-tier chain (ScreenCaptureKit → BlackHole guidance), Linux PipeWire/PulseAudio — no mic-to-speaker hack, works for background playback
- **Real-time dual subtitles**: overlay with original + translation, standalone subtitle window for OBS, streaming output, context memory
- **Multiple ASR engines**: SenseVoice (zh/ja/ko/yue/en, recommended default), Whisper (faster-whisper), SenseVoice-ONNX (torch-free inference), Anime-Whisper, remote GPU server
- **Any OpenAI-compatible API**: DeepSeek, Qwen (Alibaba Cloud Bailian), OpenAI, local Ollama, custom endpoints; prompt presets (daily/esports/anime/WebID), streaming, JSON mode, thinking-model disable, per-model cost tracking
- **Built for watching**: global hotkeys, click-through, always-on-top, compact mode, 14 terminal themes, reduced motion (follows OS preference), memory/GPU monitor, eight-card diagnostics with redacted zip export
- **All data local**: settings/models/transcripts/logs stay on your machine; diagnostics archives are auto-redacted (no keys, paths or subtitle content)

## Platform support (honest status)

| Platform | Audio capture | Hotkeys | Status |
|---|---|---|---|
| Windows 10/11 | WASAPI loopback ✅ verified locally | Win32 registration ✅ verified locally | **Fully usable** (primary dev + acceptance platform) |
| macOS 12+ (Apple Silicon/Intel) | Three-tier decision logic ✅ (tap→BlackHole→SCK); **capture wiring not done** (D13 spike pending) | Carbon ✅ (not real-machine verified) | Backend skeleton + CI builds; **capture wiring + real-machine acceptance pending** (docs/checklists/g3-macos.md) |
| Linux (X11/Wayland) | PipeWire/PulseAudio monitor source | X11 XGrabKey ✅; Wayland degrades with guidance | Code complete + CI builds; **real-machine acceptance pending** (docs/checklists/g4-linux.md) |

Every degraded capability has a detect → degrade → guide path (Settings → General "Platform notes", Diagnostics panel). Nothing fails silently.

## Install

### Development build

Requires [uv](https://docs.astral.sh/uv/) (manages Python + deps; no system Python needed):

```bash
# Default engines (Windows/Linux; torch from the PyTorch index)
uv sync --extra engine-funasr --extra engine-whisper
uv run livetranslate

# CPU-only torch variant
uv sync --extra engine-funasr --extra engine-whisper \
  --index "pytorch=https://download.pytorch.org/whl/cpu" --index-strategy unsafe-best-match
```

The base dependency set is deliberately torch-free: VAD and the SenseVoice-ONNX engine run on onnxruntime; engine backends live in extras.

### Installers (Phase 7 artifacts)

- Windows: setup.exe (Inno, silent-update capable) or the portable zip (unzip and run start.cmd; data travels with the folder)
- macOS: DMG (signing/notarization per docs/release.md; CI artifacts)
- Linux: AppImage (delta updates) / deb / rpm

The About page "Check for updates" verifies latest.json with Ed25519 before comparing versions; the portable build downloads, verifies and swaps itself in the background (with rollback).

## Quick start (5 minutes)

1. First launch runs the wizard: UI language → recognition language (auto-detect by default) → target language → pick a translation provider template and paste credentials (or "configure later") → models download automatically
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
- [docs/platform/](docs/platform/) — per-platform permissions & degradations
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
