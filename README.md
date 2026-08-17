# LiveTranslate · 实时字幕翻译

**播放任何视频、直播或语音通话，实时看到双语字幕。**

LiveTranslate 采集系统声音（扬声器回环）→ 语音识别（VAD + ASR）→ 大模型翻译 → 在悬浮窗与字幕窗上实时显示。面向看外语视频、追直播、OBS 录制和跨国会议。

![screenshot](screenshot/zh.png)

## 特性

- **系统声音采集**：Windows WASAPI 回环、macOS 三级链（ScreenCaptureKit → BlackHole 引导）、Linux PipeWire/PulseAudio——不依赖麦克风对录，后台播放也能识别
- **实时双字幕**：悬浮窗双语对照（原文+译文）、独立字幕窗（OBS 直接采集）、流式输出、上下文记忆
- **多引擎**：SenseVoice（中/日/韩/粤/英，默认推荐）、Whisper（faster-whisper，多语种）、SenseVoice-ONNX（torch-free 推理）、Anime-Whisper、远程 GPU 服务
- **任意 OpenAI 兼容 API**：DeepSeek、通义千问、OpenAI、Ollama 本地、自定义端点；预设提示词（日常/电竞/动漫/WebID）、流式、JSON 模式、思考模型禁用、按模型计费
- **为观看设计**：全局热键、鼠标穿透、始终置顶、紧凑模式、14 套终端主题、减少动效（跟随系统偏好）、内存/GPU 监控、诊断面板（八卡，一键脱敏打包）
- **数据全本地**：设置/模型/转录/日志都在本机；诊断包自动脱敏（不含密钥/路径/字幕内容）

## 平台支持状态（如实标注）

| 平台 | 音频采集 | 热键 | 状态 |
|---|---|---|---|
| Windows 10/11 | WASAPI 回环 ✅ 本机实测 | Win32 注册 ✅ 本机实测 | **完整可用**（开发与验收主平台） |
| macOS 12+（Apple Silicon/Intel） | 三级链决策逻辑 ✅（tap→BlackHole→SCK）；**采集接线未完成**（D13 spike 待做） | Carbon ✅（未真机验证） | 后端骨架 + CI 构建；**采集接线 + 真机验收待办**（docs/checklists/g3-macos.md） |
| Linux（X11/Wayland） | PipeWire/PulseAudio monitor 源 | X11 XGrabKey ✅；Wayland 降级提示 | 代码完整 + CI 构建；**真机验收待办**（docs/checklists/g4-linux.md） |

所有平台能力受限处都有「检测 → 降级 → 引导」提示（设置 → 常规「平台提示」、诊断面板），不会静默失败。

## 安装

### 安装包（最终用户）

- **Windows**：Release 页推荐 **web installer**（几 MB 的引导器，按你的硬件自动下载所需组件，含国内镜像加速）或完整安装器 `LiveTranslate-<版本>-setup.exe`（断网可用兜底）、便携 zip（解压即用，数据随包走，`start.cmd` 启动）。安装后全部数据保存在安装目录 `data\` 下，不写其他位置。
- **macOS**：DMG（签名/公证见 docs/release.md；CI 产物）
- **Linux**：AppImage（增量更新）/ deb / rpm

关于页「检查更新」：清单 latest.json 经 Ed25519 验签后比对版本，便携版支持一键下载并后台换血更新（回滚保障）。

### 开发版（二次开发）

需要 [uv](https://docs.astral.sh/uv/)（管理 Python 与依赖，无需系统 Python）与 [just](https://just.systems/)（可选；`winget install Casey.Just` 安装，等价命令见 `docs/development/from-zero.md`）：

```bash
just setup-cuda   # 我有 NVIDIA 显卡（torch 走 PyTorch 官方 cu126 源）
just setup-cpu    # 我没有 N 卡 / 只要 CPU（torch CPU 变体）
just dev          # 启动（等价 uv run livetranslate）
```

国内网络慢时给 setup 加镜像：`UV_DEFAULT_INDEX=https://pypi.tuna.tsinghua.edu.cn/simple just setup-*`。不使用 just 时，等价命令为：

```bash
uv sync --extra engine-funasr --extra engine-whisper          # CUDA（默认）
uv sync --extra engine-funasr --extra engine-whisper \
  --index "pytorch=https://download.pytorch.org/whl/cpu" --index-strategy unsafe-best-match   # CPU
uv run livetranslate
```

基础依赖刻意不含 torch：VAD 与 SenseVoice-ONNX 引擎走 onnxruntime（前端 fbank 为纯 numpy 实现），引擎后端由 extras 分组管理、运行时按需拉取。

> 开发-打包全流程的**一张卡**速查（clone 之后做什么、打包命令、测试命令、最容易懵的问题）：见 `docs/development/from-zero.md`。

## 快速上手（5 分钟）

1. 首次启动走**向导**：界面语言 → 识别语言（默认自动检测）→ 翻译目标语言 → 选择翻译服务模板并填入 API 信息（可「稍后配置」）→ 自动下载模型
2. 播放外语视频，悬浮窗 30 秒内出现双语字幕
3. 用热键控制：

| 热键 | 功能 |
|---|---|
| Ctrl+Alt+P | 暂停 / 继续 |
| Ctrl+Alt+H | 显示 / 隐藏悬浮窗 |
| Ctrl+Alt+S | 显示 / 隐藏字幕窗 |
| Ctrl+Alt+C | 清空字幕 |

（全部可在 设置 → 识别 → 全局热键 重绑；被占用会提示并回退）

4. 托盘菜单：暂停/悬浮窗/字幕窗/模型/语言/诊断/日志；悬浮窗头部按钮 + 鼠标穿透 + 始终置顶

## 常见场景

- **OBS 直播/录制**：启用字幕窗（独立窗口、透明背景），OBS 窗口采集即可；主题、描边、字号在 设置 → 字幕 调
- **看生肉**：识别语言「自动检测」，翻译目标中文；SenseVoice 对中/日/韩/粤/英最稳
- **开会/KYC 面签**：提示词预设「WebID 身份认证」，指代与证件语境更准
- **低配机器**：引擎换 SenseVoice-ONNX（无需 torch）或 Whisper 小模型；设备选 CPU

## 配置翻译服务

支持任意 OpenAI 兼容 API。常用模板：DeepSeek（便宜好用）、阿里云百炼 Qwen、OpenAI、Ollama（本地免费）。要点：

- **流式**：逐字上屏延迟更低（默认开）
- **JSON 模式**：减少废话（不支持 json_object 的服务请关闭；检测到重复输出会提示）
- **思考模型**：DeepSeek V4/Qwen3 自动发送关闭思考参数，省 token 省延迟
- **上下文轮数**：携带最近 N 条翻译历史，术语一致性更好
- **计费**：按模型填输入/输出单价，悬浮窗实时显示本次会话花费
- **代理**：无/系统/自定义三态，网络失败横幅会给出对应指引（§3.6 文案）

详见 [docs/guide/translation.md](docs/guide/translation.md)。

## 诊断与隐私

- 托盘「诊断」：八卡（平台能力/翻译网络/音频链路/热键/权限/加速器/存储/日志）+ 一键复制摘要 + 打包脱敏 zip（API 密钥打码、路径折叠、默认剔除字幕内容）
- 所有数据本地保存；崩溃不自动上报。详见 [docs/privacy.md](docs/privacy.md)

## 文档

| 文档 | 内容 |
|---|---|
| [docs/guide/quickstart.md](docs/guide/quickstart.md) | 安装与首次运行 |
| [docs/guide/translation.md](docs/guide/translation.md) | 翻译服务配置全解 |
| [docs/guide/subtitles-obs.md](docs/guide/subtitles-obs.md) | 字幕、主题与 OBS |
| [docs/guide/hotkeys-and-tray.md](docs/guide/hotkeys-and-tray.md) | 热键、托盘、更新 |
| [docs/platform/windows.md](docs/platform/windows.md) · [macos.md](docs/platform/macos.md) · [linux.md](docs/platform/linux.md) | 平台权限与降级说明 |
| [docs/faq.md](docs/faq.md) | 常见问题 |
| [docs/privacy.md](docs/privacy.md) | 隐私与数据 |
| [docs/development/architecture.md](docs/development/architecture.md) | 架构与线程模型 |
| [docs/release.md](docs/release.md) | 发布流程与检查单 |
| [docs/checklists/](docs/checklists/) | G3/G4/G6/G7 验收清单 |

English README: [README_en.md](README_en.md)

## 开发

- 质量门（提交前必须全绿）：`uv run ruff check .`、`uv run ruff format --check .`、`uv run pytest tests/`、`uv run mypy src`
- 提交规范：Conventional Commits（英文摘要 + 中文说明），无 Co-Authored-By
- 架构约束由 tests/test_architecture.py 守护（core 无 Qt、ui 不加载引擎、入口唯一）
- 详见 [CONTRIBUTING.md](CONTRIBUTING.md) 与 [docs/development/](docs/development/)

## 许可

本软件代码以 MIT 许可发布（见 LICENSE）。识别模型（SenseVoice、Whisper、Silero VAD 等）由第三方提供并遵循各自许可；诊断与发布文档中的许可说明以模型来源为准。

---

**English**: LiveTranslate is a real-time subtitle translation overlay for Windows, macOS and Linux — system audio → speech recognition → LLM translation → floating bilingual subtitles. Quick start: install [uv](https://docs.astral.sh/uv/), then `uv sync --extra engine-funasr --extra engine-whisper` and `uv run livetranslate`. Full English documentation: [README_en.md](README_en.md).
