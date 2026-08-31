# LiveTranslate · 实时字幕翻译

**播放任何视频、直播或语音通话，实时看到双语字幕。**

LiveTranslate 采集系统声音（扬声器回环）→ 语音识别（VAD + ASR）→ 大模型翻译 → 在悬浮窗与字幕窗上实时显示。面向看外语视频、追直播、OBS 录制和跨国会议。

![screenshot](screenshot/zh.png)

## 特性

- **系统声音采集**：Windows WASAPI 回环采集——不依赖麦克风对录，后台播放也能识别
- **实时双字幕**：悬浮窗双语对照（原文+译文）、独立字幕窗（OBS 直接采集）、流式输出、上下文记忆
- **多引擎**：SenseVoice-ONNX（torch-free 推理，CPU 默认推荐）、Whisper（faster-whisper，多语种，CUDA 默认推荐）、SenseVoice（中/日/韩/粤/英，legacy torch 路径）、Anime-Whisper（日文特化）、远程 GPU 服务
- **任意 OpenAI 兼容 API**：DeepSeek、通义千问、OpenAI、Ollama 本地、自定义端点；预设提示词（日常/电竞/动漫/WebID）、流式、JSON 模式、思考模型禁用、按模型计费
- **为观看设计**：全局热键、鼠标穿透、始终置顶、紧凑模式、14 套终端主题、减少动效（跟随系统偏好）、内存/GPU 监控、诊断面板（八卡，一键脱敏打包）
- **数据全本地**：设置/模型/转录/日志都在本机；诊断包自动脱敏（不含密钥/路径/字幕内容）

## 平台支持

- **目标平台：Windows 10/11**（开发与验收主平台，WASAPI 回环 + Win32 热键均本机实测）。macOS/Linux 已不作目标（2026-08-30 起不再考虑跨平台）。

能力受限处都有「检测 → 降级 → 引导」提示（设置 → 常规「平台提示」、诊断面板），不会静默失败。

## 安装

### 安装包（最终用户）

- **Windows**：Release 页提供完整安装器 `LiveTranslate-<版本>-setup.exe`。安装后全部数据保存在安装目录 `data\` 下，不写其他位置。首次打开按硬件/网络**联网下载引擎运行时**（cpu/cu126 变体，on-demand）进 `data\engines`，无预装离线引擎。

关于页唯一「检查更新」按钮：读取 GitHub Releases API（`api.github.com/repos/fjqz177/LiveTranslate/releases/latest`）与当前版本按 semver 对比；发现新版时弹窗并可「前往下载」到 `github.com/fjqz177/LiveTranslate/releases/latest`，由用户手动下载并覆盖安装（覆盖安装不丢用户数据——程序与数据分置 `app\` 与 `data\`）。当前发布产物**未签名**（尚无证书签名、winget 提交待做），Windows SmartScreen 可能提示「未知发布者」，属预期。

### 开发版（二次开发）

只需要 [uv](https://docs.astral.sh/uv/)（管理 Python 与依赖，无需系统 Python）。**所有操作都是 uv 命令，没有其他工具**：

```bash
# 装开发依赖（按硬件二选一）
uv sync --extra engine-funasr --extra engine-whisper          # 我有 NVIDIA 显卡（CUDA，torch cu126）
uv sync --extra engine-funasr --extra engine-whisper \
  --index "pytorch=https://download.pytorch.org/whl/cpu" --index-strategy unsafe-best-match   # 我没有 N 卡（CPU）

# 国内网络慢时先设镜像再 sync：
#   $env:UV_DEFAULT_INDEX="https://pypi.tuna.tsinghua.edu.cn/simple"

uv run livetranslate              # 启动
uv run livetranslate --smoke      # 冒烟自检（offscreen，10 秒自动退出）
uv run livetranslate-pr           # 权威质量门（= lock --check + ruff check + format + mypy + pytest；--smoke / --git-audit 为扩展）
uv run livetranslate-package -SetupOnly   # 打包 Windows 安装包（dist\LiveTranslate-0.1.0-setup.exe）
uv run livetranslate-package -QuickOnedir # 本地快速出 onedir（跳过变体 requirements / Inno / 冒烟，仅测试用）
```

> 源码版默认把运行时数据（settings.json / models / transcripts / logs）写在**仓库根**（设 `LIVETRANSLATE_PLATFORM_DIRS=1` 才退回平台目录）；安装版全部在安装目录 `data\` 下。

> 开发-打包全流程的**一张卡**速查（clone 之后做什么、打包命令、测试命令、最容易懵的问题）：见 `docs/development/from-zero.md`。

## 快速上手（5 分钟）

1. 首次启动走**向导**：识别语言（默认自动检测）→ 翻译目标语言 → 选择翻译服务模板并填入 API 信息（可「稍后配置」）→ 按需下载模型与引擎运行时（装完才进主界面）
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
| [docs/platform/windows.md](docs/platform/windows.md) | 平台权限与降级说明 |
| [docs/faq.md](docs/faq.md) | 常见问题 |
| [docs/privacy.md](docs/privacy.md) | 隐私与数据 |
| [docs/development/architecture.md](docs/development/architecture.md) | 架构与线程模型 |
| [docs/release.md](docs/release.md) | 发布流程与检查单 |
| [docs/checklists/](docs/checklists/) | G6/G7 验收清单 |

English README: [README_en.md](README_en.md)

## 开发

- 权威质量门（提交前必须全绿，人/agent/CI 共用）：`uv run livetranslate-pr`；等价的底层命令依次为 `uv lock --check` → `uv run ruff check .` → `uv run ruff format --check .` → `uv run mypy src` → `uv run pytest tests/`。扩展位：`--smoke`（冻结式冒烟）、`--git-audit`（防提交运行时数据）
- 提交规范：Conventional Commits（英文摘要 + 中文说明），无 Co-Authored-By
- 架构约束由 tests/test_architecture.py 守护（core 无 Qt、ui 不加载引擎、入口唯一）
- 详见 [CONTRIBUTING.md](CONTRIBUTING.md) 与 [docs/development/](docs/development/)

## 许可

本软件代码以 MIT 许可发布（见 LICENSE）。识别模型由第三方提供并遵循各自许可：**SenseVoice** 模型许可**待人工复核归档**；**Whisper**（MIT）；**Silero VAD** 为 **CC BY-NC 4.0（非商用）**——任何商业场景需先替换为可商用的替代 VAD。UI 框架 **PyQt6** 为 GPLv3 / 商业双许可，发行打包前需确认 GPL 合规或取得商业授权。详见 [docs/development/licenses.md](docs/development/licenses.md)。

---

**English**: LiveTranslate is a real-time subtitle translation overlay for Windows — system audio → speech recognition → LLM translation → floating bilingual subtitles. Quick start: install [uv](https://docs.astral.sh/uv/), then `uv sync --extra engine-funasr --extra engine-whisper` and `uv run livetranslate`. Full English documentation: [README_en.md](README_en.md).
