# LiveTranslate

**English** | [中文](README_zh.md)

> **Real-time audio translation subtitles for Windows.** Capture whatever your PC is playing (videos, livestreams, voice calls), transcribe it locally, translate with any OpenAI-compatible LLM API, and show subtitles in a transparent overlay — no player modification needed.

![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue)
![Windows](https://img.shields.io/badge/Platform-Windows-0078d4)
![License](https://img.shields.io/badge/License-MIT-green)

## 📸 Screenshot & Demo

![LiveTranslate](screenshot/en.png)

[![Install & Demo](https://img.shields.io/badge/Bilibili-Install%20%26%20Demo-00A1D6?logo=bilibili)](https://www.bilibili.com/video/BV1K2Awz6Euw) — works with foreign-language videos, livestreams, ASMR and more; can also transcribe your own voice input in multiple languages in parallel

## ✨ Features

- 🎧 **System-wide audio capture**: WASAPI loopback grabs any video, livestream or voice chat — no player modification; optional microphone mix-in (talking with foreign speakers)
- 🗣️ **Multiple ASR engines**: faster-whisper / SenseVoice / FunASR Nano / Anime-Whisper / Remote Whisper, CUDA-accelerated
- 🌐 **Any OpenAI-compatible API**: DeepSeek, Qwen, GPT, Grok, Ollama, vLLM and more — one-click model switching, streaming character-by-character display
- ⚙️ **Per-model settings**: streaming, structured output (JSON), context history, disable thinking, advanced parameter overrides, provider-specific extras
- ⚡ **Low-latency pipeline**: 32ms audio chunks + Silero VAD with adaptive silence detection + incremental ASR
- 🪟 **Two subtitle windows**: main overlay (top-most / click-through / draggable / compact mode) + a standalone subtitle window designed for OBS streaming and recording
- 🎨 **14 color themes**: including terminal themes (Dracula, Nord, Tokyo Night, Catppuccin, …), independent font and color for original/translation text
- 💰 **Usage & cost tracking**: live token counts with cost estimation (¥/$)
- 🧪 **Built-in benchmark**: compare translation models' speed and quality with sample sentences
- 📝 **Transcripts & export**: sessions auto-save to `transcripts/`; export original / translation / both from the overlay context menu or tray
- 🛠️ **Works out of the box**: first-run setup wizard auto-downloads models (ModelScope / HuggingFace dual sources), global hotkeys, system tray control, auto-saved settings

## 📚 Table of Contents

- [System Requirements](#system-requirements)
- [Quick Start](#quick-start)
- [5-Minute Guide](#5-minute-guide)
- [Configure the Translation API](#configure-the-translation-api)
- [Choosing an ASR Engine](#choosing-an-asr-engine)
- [Hotkeys & Tips](#hotkeys--tips)
- [Config Files & Data](#config-files--data)
- [FAQ](#faq)
- [Architecture](#architecture)
- [Development](#development)

## 💻 System Requirements

| Item | Requirement |
|------|-------------|
| OS | Windows 10 / 11 |
| Python | Not required (uv manages Python 3.12 automatically; the portable build bundles it) |
| GPU | NVIDIA GPU recommended + CUDA 12.6 (RTX 50xx needs CUDA 12.8); no GPU → CPU or Remote ASR |
| Network | Access to a translation API (or a local Ollama / vLLM) |

## 🚀 Quick Start

### Option 1: Portable build (no Python required, recommended for non-developers)

1. Download `LiveTranslate-portable-*.zip` from [Releases](https://github.com/TheDeathDragon/LiveTranslate/releases)
2. Extract it anywhere (avoid admin-only paths like `C:\Program Files`)
3. Double-click **`start.bat`** — the first run auto-downloads a portable Python 3.12 and installs GPU-aware dependencies

After that, just double-click `start.bat` every time; run **`update.bat`** to update.

### Option 2: From source

```bash
git clone https://github.com/TheDeathDragon/LiveTranslate.git
cd LiveTranslate
```

Double-click **`install.bat`** — the installer will:

1. Detect and install uv (winget → official script → PyPI / python.org mirrors, so it works even when GitHub is blocked)
2. Auto-download a managed Python 3.12 (no Python installation needed)
3. Detect your NVIDIA GPU and let you choose the CUDA / CPU PyTorch build
4. Install all dependencies via `uv sync`

Then double-click **`start.bat`** to launch. To update, double-click **`update.bat`** — it pulls the latest code and updates dependencies (auto-installs Git via winget if missing).

### Option 3: Manual install (developers)

<details>
<summary>Expand</summary>

```bash
# Install uv first: https://docs.astral.sh/uv/  (or: winget install astral-sh.uv)

# PyTorch (choose one, default is cu126)
uv sync                                                          # CUDA (RTX 30/40 etc.)
uv sync --index "pytorch=https://download.pytorch.org/whl/cu128" # CUDA (RTX 50xx)
uv sync --index "pytorch=https://download.pytorch.org/whl/cpu"   # CPU only

# After a manual variant switch, record the choice (start.bat / update.bat read it):
echo cu126 > .venv\.torch-index   # or cu128 / cpu

# Launch
uv run main.py
```

</details>

## 🎬 5-Minute Guide

1. **Launch**: double-click `start.bat` (portable and source are the same). The **setup wizard** appears on first run
2. **Pick a source**: choose **ModelScope** on a China network or **HuggingFace** elsewhere; keep the default model cache path (`./models/`)
3. **Wait for downloads**: Silero VAD + SenseVoice models download automatically (~1GB), then the main UI opens
4. **Configure translation**: click **Settings** on the overlay (or tray → Show Settings) → **Translation** tab → add a model with its API Base / API Key / model name (see next section)
5. **Start watching**: play any foreign-language video or livestream — translated subtitles appear automatically. Switch target language and model right on the overlay header

> Switching ASR engines later auto-opens a download dialog if the model is missing; all settings auto-save — there is no Save button.

## ⚙️ Configure the Translation API

Settings → **Translation** tab. Each model needs:

| Parameter | Description | Example |
|-----------|-------------|---------|
| API Base | Provider's OpenAI-compatible endpoint | `https://api.deepseek.com/v1` |
| API Key | Provider key | `sk-...` |
| Model | Model name | `deepseek-chat` |
| Proxy | `none` / `system` / custom URL | see below |

### Popular providers

| Provider | API Base | Model example |
|----------|----------|---------------|
| DeepSeek | `https://api.deepseek.com/v1` | `deepseek-chat` |
| Alibaba Cloud (Qwen) | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-plus` |
| OpenAI | `https://api.openai.com/v1` | `gpt-4o-mini` |
| Moonshot Kimi | `https://api.moonshot.cn/v1` | `moonshot-v1-8k` |
| xAI Grok | `https://api.x.ai/v1` | see provider docs |
| Ollama (local) | `http://127.0.0.1:11434/v1` | `qwen2.5:7b` etc. |
| vLLM (local) | `http://127.0.0.1:8000/v1` | any deployed model |

> Model names change over time — check the provider's docs. Anything compatible with OpenAI `chat/completions` works.
> No API key or want zero cost? Run a small model locally with [Ollama](https://ollama.com).

### Proxy

- **none**: direct connection (ignores the system proxy)
- **system**: follow the Windows system proxy (choose this with Clash / v2ray etc.)
- **custom**: manual proxy URL, e.g. `http://127.0.0.1:7890`

If direct access to an overseas API fails, switch to **system** or **custom**.

### Advanced options (per model)

- **Streaming**: translation appears character by character — feels much faster
- **JSON output**: ask the API for structured output, avoiding extra explanation text
- **Context turns**: include the last N translations as context for terminology consistency
- **Disable thinking**: auto-disables reasoning for thinking models (Qwen3, DeepSeek…) — fewer tokens, lower latency
- **No system role**: for APIs that reject system-role messages (e.g. Qwen-MT)
- **Advanced parameters**: override `temperature` / `top_p` / `max_tokens` etc.
- **extra_body**: provider-specific parameters (JSON), e.g. `thinking_budget`, `reasoning_effort`

## 🎧 Choosing an ASR Engine

Settings → **VAD / ASR** tab (models auto-download when switching):

| Engine | Notes | Best for | First download |
|--------|-------|----------|----------------|
| Whisper (faster-whisper) | labeled `[accurate]`, general-purpose multilingual, tiny ~ large-v3 | Maximum accuracy | depends on size (~78MB–3GB) |
| FunASR (SenseVoice Small) | labeled `[fast]`, quick, zh/en/ja/ko/yue | **Recommended default** for daily watching | ~1GB |
| Fun-ASR-Nano / MLT-Nano | Alibaba Nano series, pulls extra Qwen3-0.6B weights | Best FunASR-family quality | ~3.5GB |
| Anime-Whisper | Japanese anime/galgame tuned; catches sighs and non-verbal sounds | Watching anime, playing galgames | ~3GB |
| Remote Whisper | offloads recognition to another GPU machine; no local ASR model download | No NVIDIA GPU on this PC | none |

- Not sure about the language? Leave **Language hint** on `auto`; for Japanese anime, try Anime-Whisper + hint `ja`
- No NVIDIA GPU but still want real-time recognition? Use **Remote Whisper** — see [REMOTE_ASR.md](REMOTE_ASR.md)
- If recognition lags on long sentences, enable **Incremental ASR** (subtitles appear while speech continues)

## ⌨️ Hotkeys & Tips

### Global hotkeys

| Hotkey | Action |
|--------|--------|
| `Ctrl+Alt+P` | Pause / resume |
| `Ctrl+Alt+H` | Show / hide the main overlay |
| `Ctrl+Alt+S` | Toggle the standalone subtitle window |
| `Ctrl+Alt+C` | Clear subtitles |

### Overlay & tray

- Overlay row 1: Hide, Subtitle, Running (pause), Clear, Full/Compact, Settings, Quit
- Overlay row 2: Click-through / Top-most / Auto-scroll / Taskbar checkboxes + translation model and target language combos
- Tray menu: pause, overlay toggle, subtitle window toggle & click-through, translation model, target language (nearly 30), ASR language hint, export to file, show log, show settings
- UI language follows your system: Chinese on Chinese systems, English elsewhere

### Standalone subtitle window (streaming / OBS recording)

1. Open it with `Ctrl+Alt+S` or the overlay's **Subtitle** button
2. Drag it with the **middle mouse button**; Settings → Subtitle tab configures per-line font, color, outline, animation and click-through
3. In OBS: add a **Window Capture** → pick the LiveTranslate subtitle window → enable **Allow transparency**

### Transcripts & export

- Every session writes three files (original / translation / both) to `transcripts/` in real time (Settings → Cache tab has the toggle and an "Open transcripts folder" button)
- Right-click the overlay or use the tray → **Export to file**: original / translation / both

### Built-in benchmark

Settings → **Benchmark** tab: sends sample sentences to each configured translation model and compares latency and output quality — useful for picking your main model.

## 🗂️ Config Files & Data

| Path | Purpose |
|------|---------|
| `config.yaml` | Base defaults (audio / ASR / translation / subtitle) |
| `user_settings.json` | Runtime settings, auto-saved by the panel; takes priority over `config.yaml` |
| `models/` | ASR model cache (default location; changeable in the wizard or Cache tab) |
| `transcripts/` | Auto-saved session transcripts (on by default) |

## ❓ FAQ

**Q1: No subtitles at all?**
Check in order: ① something is actually playing with normal volume; ② the overlay shows **Running**, not Paused (`Ctrl+Alt+P` toggles); ③ Settings → VAD/ASR shows the engine finished loading (switching engines needs a moment); ④ tray → **Show Log** for errors; ⑤ lower the VAD threshold slider.

**Q2: Original text is recognized, but no translation?**
Verify API Base / API Key / model name in the Translation tab; overseas APIs may need a proxy from a China network; tray → Show Log shows the actual error. For translation-only models like Qwen-MT, tick **No system role**.

**Q3: CUDA out of memory?**
Settings → VAD/ASR: pick a smaller Whisper model (medium → small → base → tiny), or select `cpu` (slower but stable), or use Remote Whisper to offload recognition.

**Q4: RTX 50xx card, startup fails?**
RTX 50 (Blackwell) needs CUDA 12.8: re-run `install.bat` and pick cu128, or manually `uv sync --index "pytorch=https://download.pytorch.org/whl/cu128"` then `echo cu128 > .venv\.torch-index`.

**Q5: Model downloads are slow or fail?**
Pick **ModelScope** in the wizard (fast in China); if you must use HuggingFace, set `HF_ENDPOINT=https://hf-mirror.com` in system environment variables and restart.

**Q6: How do I add subtitles to a stream / recording?**
Use the standalone subtitle window with an OBS window capture (see above); the main overlay's semi-transparent background also works with a direct window capture.

**Q7: Can recognition results be saved?**
Yes — auto-saved to `transcripts/` (original / translation / both), or right-click the overlay → Export to file.

**Q8: How do I transcribe my own microphone (e.g. talking with foreigners)?**
Settings → VAD/ASR → set Microphone to your input device (disabled by default); it is mixed with system audio for recognition.

**Q9: How do I update?**
Double-click `update.bat`: pulls the latest code and updates dependencies. Same for the portable build.

**Q10: Messed up the settings and want defaults back?**
Close the app, delete `user_settings.json` in the root folder, and restart — the setup wizard runs again (downloaded models are kept).

**Q11: Can I run it on CPU only?**
Yes. Pick the CPU PyTorch build at install and select `cpu` as the ASR device; speed depends on your CPU — prefer a small model or Remote Whisper if it feels slow.

## 🏗️ Architecture

```
System audio (WASAPI 32ms) ──> VAD (Silero) ──> ASR ──> LLM Translation ──> Overlay
           ↑ optional mic mix-in              (worker subprocess)   (streaming / multi-model)
```

```
main.py                       Entry shim (import-order constraints only)
└── livetranslate/
    ├── core/                 Pure core: pipeline, translation client, i18n, theme,
    │                         settings persistence
    ├── modeling/             Model registry / cache detection / downloads
    ├── audio/                WASAPI capture + VAD
    ├── asr/                  ASR contract + worker subprocess + engines (whisper /
    │                         sensevoice / funasr / anime_whisper / remote)
    └── ui/                   PyQt6: overlay, subtitle window, settings panel, tray, hotkeys
server/asr_server.py          Standalone remote-ASR server (see REMOTE_ASR.md)
```

- Thread model: capture thread (32ms chunks + VAD) → ASR queue thread → ASR worker **subprocess** (isolated inference, auto-restart on crash) → translation (async) → Qt signals update the UI
- Developers: see [CLAUDE.md](CLAUDE.md) for the full architecture, dependency rules and implementation details

## 🧑‍💻 Development

```bash
uv sync --all-groups      # create/repair the venv (idempotent)
uv run main.py            # launch
uv run pytest             # run tests
uv run ruff check .       # lint
```

- All environment management goes through uv (`pyproject.toml` + `uv.lock`) — never `pip install` into the venv; use `uvx` for ad-hoc tools (e.g. `uvx ruff`)
- Remote ASR server dependencies: `uv sync --group remote-server`

## 📜 Changelog

See [English Changelog](i18n/CHANGELOG_en.md) | [中文更新日志](i18n/CHANGELOG_zh.md)

## 🙏 Acknowledgements

- [faster-whisper](https://github.com/SYSTRAN/faster-whisper) — Whisper inference via CTranslate2
- [FunASR](https://github.com/modelscope/FunASR) — SenseVoice / Fun-ASR-Nano
- [Anime-Whisper](https://huggingface.co/litagin/anime-whisper) — Japanese anime/galgame ASR
- [Silero VAD](https://github.com/snakers4/silero-vad) — Voice activity detection

## ⭐ Star History

<a href="https://www.star-history.com/?repos=TheDeathDragon%2FLiveTranslate&type=date&legend=top-left">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/image?repos=TheDeathDragon/LiveTranslate&type=date&theme=dark&legend=top-left" />
    <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/image?repos=TheDeathDragon/LiveTranslate&type=date&legend=top-left" />
    <img alt="Star History Chart" src="https://api.star-history.com/image?repos=TheDeathDragon/LiveTranslate&type=date&legend=top-left" />
  </picture>
</a>

## 📄 License

[MIT License](LICENSE)
