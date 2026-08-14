# LiveTranslate

[English](README.md) | **中文**

> **Windows 实时音频翻译字幕工具**:捕获电脑正在播放的声音(视频、直播、语音通话),本地语音识别后用 LLM 翻译,以透明悬浮字幕显示。无需修改任何播放器,即开即用。

![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue)
![Windows](https://img.shields.io/badge/Platform-Windows-0078d4)
![License](https://img.shields.io/badge/License-MIT-green)

## 📸 截图与演示

![LiveTranslate](screenshot/zh.png)

[![安装演示](https://img.shields.io/badge/Bilibili-安装演示-00A1D6?logo=bilibili)](https://www.bilibili.com/video/BV1K2Awz6Euw) — 适用于看外语视频、直播、ASMR 等场景,也可语音输入实时并行翻译多种语音

## ✨ 功能特性

- 🎧 **全局音频捕获**:WASAPI 系统音频回环,任何视频、直播、语音聊天都能识别,无需修改播放器;可选麦克风混入(与外国人对话场景)
- 🗣️ **多种 ASR 引擎**:faster-whisper / SenseVoice / FunASR Nano / Anime-Whisper / 远程 Whisper,CUDA 加速
- 🌐 **任意 OpenAI 兼容 API 翻译**:DeepSeek、Qwen、GPT、Grok、Ollama、vLLM 等,多模型一键切换,流式逐字显示
- ⚙️ **按模型独立配置**:流式传输、结构化输出(JSON)、上下文轮数、禁用思考、高级参数覆盖、供应商专有参数
- ⚡ **低延迟管线**:32ms 音频块 + Silero VAD 自适应静音检测 + 增量 ASR
- 🪟 **双字幕窗口**:主悬浮窗(置顶/鼠标穿透/可拖拽/精简模式)+ 独立字幕窗口(专为 OBS 直播、录屏设计)
- 🎨 **14 种配色主题**:含 Dracula、Nord、Tokyo Night、Catppuccin 等终端风主题,原文/译文独立字体与颜色
- 💰 **用量与成本估算**:实时显示 token 用量与费用(¥/$)
- 🧪 **内置基准测试**:用例句对比不同翻译模型的速度与质量
- 📝 **转录与导出**:会话自动保存 `transcripts/`,悬浮窗右键或托盘一键导出原文/译文/全部
- 🛠️ **开箱即用**:首次启动向导自动下载模型(ModelScope / HuggingFace 双源),全局快捷键,系统托盘控制,设置自动保存

## 📚 目录

- [系统要求](#系统要求)
- [快速开始](#快速开始)
- [五分钟上手](#五分钟上手)
- [配置翻译 API](#配置翻译-api)
- [选择 ASR 引擎](#选择-asr-引擎)
- [快捷键与使用技巧](#快捷键与使用技巧)
- [配置文件与数据](#配置文件与数据)
- [常见问题](#常见问题)
- [架构](#架构)
- [开发](#开发)

## 💻 系统要求

| 项目 | 要求 |
|------|------|
| 操作系统 | Windows 10 / 11 |
| Python | 无需预装(uv 自动管理 Python 3.12;绿色版自带) |
| GPU | 推荐 NVIDIA 显卡 + CUDA 12.6(RTX 50 系列需 CUDA 12.8);无 GPU 可选 CPU 或远程 ASR |
| 网络 | 需要访问一个翻译 API(或本地 Ollama / vLLM) |

## 🚀 快速开始

### 方式一:绿色版(免装 Python,推荐新手)

1. 从 [Releases](https://github.com/TheDeathDragon/LiveTranslate/releases) 下载 `LiveTranslate-portable-*.zip`
2. 解压到任意目录(避免需要管理员权限的路径,如 `C:\Program Files`)
3. 双击 **`start.bat`** — 首次运行会自动下载便携版 Python 3.12 并按显卡安装 CUDA / CPU 依赖

之后每次使用都只需双击 `start.bat`;更新时双击 **`update.bat`**。

### 方式二:从源码运行

```bash
git clone https://github.com/TheDeathDragon/LiveTranslate.git
cd LiveTranslate
```

双击 **`install.bat`**,脚本自动完成:

1. 检测并安装 uv(winget → 官方脚本 → PyPI / 华为云镜像多重兜底,GitHub 不通也能装)
2. 自动下载受管 Python 3.12(无需预装任何 Python)
3. 检测 NVIDIA 显卡并选择 CUDA / CPU 版 PyTorch
4. 通过 `uv sync` 安装全部依赖

安装完成后双击 **`start.bat`** 启动;更新时双击 **`update.bat`**(自动拉取最新代码并更新依赖,缺少 Git 时通过 winget 自动安装)。

### 方式三:手动安装(开发者)

<details>
<summary>展开</summary>

```bash
# 先安装 uv:https://docs.astral.sh/uv/  (或 winget install astral-sh.uv)

# PyTorch 三选一(缺省 cu126)
uv sync                                                           # CUDA(RTX 30/40 系列等)
uv sync --index "pytorch=https://download.pytorch.org/whl/cu128"  # CUDA(RTX 50 系列)
uv sync --index "pytorch=https://download.pytorch.org/whl/cpu"    # 仅 CPU

# 手动切换 PyTorch 变体后,务必记录选择(start.bat / update.bat 会读取并保持一致):
echo cu126 > .venv\.torch-index   # 或 cu128 / cpu

# 启动
uv run main.py
```

</details>

## 🎬 五分钟上手

1. **启动**:双击 `start.bat`(绿色版 / 源码版相同),首次启动弹出**设置向导**
2. **选下载源**:国内网络选 **ModelScope**,海外选 **HuggingFace**;模型缓存路径保持默认 `./models/` 即可
3. **等下载**:自动下载 Silero VAD + SenseVoice 模型(约 1GB),完成后进入主界面
4. **配置翻译 API**:悬浮窗点 **Settings**(或托盘 → 显示设置)→ **翻译** 标签 → 添加模型,填入 API Base / API Key / 模型名(见下一节)
5. **开始使用**:播放任意外语视频或直播,翻译字幕自动出现;悬浮窗顶部可直接切换目标语言与翻译模型

> 之后切换 ASR 引擎时,若模型尚未下载,也会自动弹出下载窗口;所有设置改动自动保存,无需手动点保存。

## ⚙️ 配置翻译 API

设置 → **翻译** 标签页,每个模型需要:

| 参数 | 说明 | 示例 |
|------|------|------|
| API Base | 服务商的 OpenAI 兼容地址 | `https://api.deepseek.com/v1` |
| API Key | 服务商密钥 | `sk-...` |
| Model | 模型名称 | `deepseek-chat` |
| 代理 | 不使用代理 / 系统代理 / 自定义代理 | 见下 |

### 常用服务商示例

| 服务商 | API Base | 模型示例 |
|--------|----------|----------|
| DeepSeek | `https://api.deepseek.com/v1` | `deepseek-chat` |
| 阿里云百炼(Qwen) | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-plus` |
| OpenAI | `https://api.openai.com/v1` | `gpt-4o-mini` |
| 月之暗面 Kimi | `https://api.moonshot.cn/v1` | `moonshot-v1-8k` |
| xAI Grok | `https://api.x.ai/v1` | 以官方文档为准 |
| Ollama(本地) | `http://127.0.0.1:11434/v1` | `qwen2.5:7b` 等 |
| vLLM(本地) | `http://127.0.0.1:8000/v1` | 任意已部署模型 |

> 模型名以各服务商最新文档为准;任何兼容 OpenAI `chat/completions` 格式的服务均可接入。
> 没有 API Key 或想零成本?用 [Ollama](https://ollama.com) 在本地跑一个小模型即可。

### 代理设置

- **不使用代理**:直连(忽略系统代理)
- **系统代理**:跟随 Windows 系统代理设置(使用 Clash / v2ray 等时选这个)
- **自定义代理**:手动填写代理地址,如 `http://127.0.0.1:7890`

国内直连境外 API 失败时,把代理设为**系统代理**或**自定义代理**。

### 高级选项(每个模型独立配置)

- **流式传输**:翻译逐字显示,体感延迟更低
- **结构化输出(JSON)**:要求 API 只返回译文,减少多余解释文字
- **上下文数**:携带最近 N 条翻译历史,提高术语一致性与指代理解
- **禁用思考**:对思考模型(Qwen3、DeepSeek 等)自动关闭推理过程,省 token、降延迟
- **无 system 角色**:不支持 system 角色消息的 API(如 Qwen-MT)勾选此项
- **高级参数**:temperature / top_p / max_tokens 等按需覆盖服务端默认值
- **extra_body**:供应商专有参数(JSON),如 `thinking_budget`、`reasoning_effort`

## 🎧 选择 ASR 引擎

设置 → **VAD / ASR** 标签页切换引擎(切换时自动下载模型):

| 引擎 | 特点 | 适用场景 | 首次下载 |
|------|------|----------|----------|
| Whisper (faster-whisper) | 标注 `[准确]`,通用多语言,可选 tiny ~ large-v3 | 追求识别精度 | 视模型大小(约 78MB ~ 3GB) |
| FunASR(SenseVoice Small) | 标注 `[快速]`,速度快,支持中/英/日/韩/粤 | **默认推荐**,日常看片 | 约 1GB |
| Fun-ASR-Nano / MLT-Nano | 阿里 Nano 系列,需额外下载 Qwen3-0.6B 权重 | 追求 FunASR 系更强性能 | 约 3.5GB |
| Anime-Whisper | 日语动画/Galgame 特化,识别喘息、叹息等非语言发声 | 追番、推 Galgame | 约 3GB |
| Remote Whisper | 识别外包到另一台带 GPU 的机器,本机无需下载 ASR 模型 | 本机无 NVIDIA 显卡 | 无 |

- 语言不确定时,**语言提示**保持 `auto`;看日语动画建议 Anime-Whisper + 语言提示 `ja`
- 本机无 NVIDIA 显卡又需要实时识别?用 **Remote Whisper**,详见 [REMOTE_ASR.md](REMOTE_ASR.md)
- 识别延迟偏高时,可开启 **增量 ASR**(长句边说边出字)

## ⌨️ 快捷键与使用技巧

### 全局快捷键

| 快捷键 | 功能 |
|--------|------|
| `Ctrl+Alt+P` | 暂停 / 继续 |
| `Ctrl+Alt+H` | 显示 / 隐藏主悬浮窗 |
| `Ctrl+Alt+S` | 打开 / 关闭独立字幕窗口 |
| `Ctrl+Alt+C` | 清空字幕 |

### 悬浮窗与托盘

- 悬浮窗第一行:Hide(隐藏)、Subtitle(字幕窗口)、Running(暂停)、Clear(清空)、Full/Compact(精简模式)、Settings(设置)、Quit(退出)
- 悬浮窗第二行:鼠标穿透 / 置顶 / 自动滚动 / 任务栏 四个开关 + 翻译模型、目标语言下拉
- 托盘菜单:暂停、悬浮窗开关、字幕窗口开关与鼠标穿透、翻译模型、目标语言(近 30 种)、ASR 语言提示、导出到文件、显示日志、显示设置
- 界面语言跟随系统:中文系统显示中文,其余显示英文

### 独立字幕窗口(直播 / OBS 录屏)

1. `Ctrl+Alt+S` 或悬浮窗 **Subtitle** 按钮打开字幕窗口
2. **中键拖动**到合适位置;设置 → 字幕标签页可调每条文字行的字体、颜色、描边、动画、鼠标穿透
3. OBS 中添加「窗口采集」→ 选择 LiveTranslate 字幕窗口 → 勾选**允许透明度**

### 转录与导出

- 每次会话自动把原文 / 译文 / 全部三份文件实时写入 `transcripts/`(设置 → 缓存标签页可开关,并有「打开转录文件夹」按钮)
- 悬浮窗右键或托盘 → **导出到文件**:导出原文 / 译文 / 原文和译文

### 内置基准测试

设置 → **基准测试**标签页:用内置例句向各翻译模型发请求,对比耗时与输出质量,方便挑选主力模型。

## 🗂️ 配置文件与数据

| 路径 | 说明 |
|------|------|
| `config.yaml` | 基础默认配置(音频 / ASR / 翻译 / 字幕) |
| `user_settings.json` | 运行时设置,设置面板自动保存,优先级高于 `config.yaml` |
| `models/` | ASR 模型缓存(默认位置,可在向导或缓存标签页修改) |
| `transcripts/` | 会话转录自动保存(默认开启) |

## ❓ 常见问题

**Q1:没有出现任何字幕?**
按顺序检查:① 系统正在播放声音且音量正常;② 悬浮窗显示 **Running** 而非 Paused(`Ctrl+Alt+P` 切换);③ 设置 → VAD/ASR 中引擎已加载完成(切换引擎后需等待模型加载);④ 托盘 → **显示日志**查看报错;⑤ VAD 标签页把阈值滑块调低。

**Q2:能识别出原文,但没有翻译?**
检查翻译标签页的 API Base / API Key / 模型名是否正确;国内网络访问境外 API 需配置代理;托盘 → 显示日志可看到具体报错。若用 Qwen-MT 等翻译专用模型,勾选「无 system 角色」。

**Q3:提示 CUDA out of memory / 显存不足?**
设置 → VAD/ASR 把 Whisper 模型换小(medium → small → base → tiny),或设备选 `cpu`(速度慢但稳定),或改用 Remote Whisper 把识别外包到另一台机器。

**Q4:我是 RTX 50 系列显卡,启动报错?**
RTX 50(Blackwell)需要 CUDA 12.8:重跑 `install.bat` 选择 cu128,或手动 `uv sync --index "pytorch=https://download.pytorch.org/whl/cu128"` 后执行 `echo cu128 > .venv\.torch-index`。

**Q5:模型下载太慢 / 下载失败?**
首次向导选 **ModelScope**(国内快);若必须用 HuggingFace,可在系统环境变量设置 `HF_ENDPOINT=https://hf-mirror.com` 后重启。

**Q6:怎么把字幕加到直播 / 录屏里?**
用独立字幕窗口 + OBS 窗口采集(见上文);主悬浮窗自带半透明背景,直接窗口采集也可以。

**Q7:识别结果能保存吗?**
默认自动保存到 `transcripts/`(原文 / 译文 / 全部三份);也可右键悬浮窗 → 导出到文件。

**Q8:想识别自己的麦克风(比如与外国人对话)?**
设置 → VAD/ASR → 麦克风选择你的输入设备(默认禁用),会与系统声音混合后一起识别。

**Q9:如何更新?**
双击 `update.bat`:自动拉取最新代码并更新依赖,绿色版同理。

**Q10:设置改乱了想恢复默认?**
关闭程序后删除根目录的 `user_settings.json`,重启会重新进入首次设置向导(已下载的模型会保留)。

**Q11:没有显卡,CPU 能用吗?**
可以。安装时选 CPU 版 PyTorch,ASR 设备选 `cpu`;识别速度取决于 CPU,较慢时建议小模型或 Remote Whisper。

## 🏗️ 架构

```
系统音频 (WASAPI 32ms) ──> VAD (Silero) ──> ASR ──> LLM 翻译 ──> 悬浮字幕
        ↑ 可选麦克风混音                    (worker 子进程)   (流式 / 多模型)
```

```
main.py                       入口(仅承载导入顺序约束)
└── livetranslate/
    ├── core/                 纯核心:管线、翻译客户端、i18n、主题、设置持久化
    ├── modeling/             模型注册表 / 缓存检测 / 下载管理
    ├── audio/                WASAPI 采集 + VAD
    ├── asr/                  ASR 契约 + worker 子进程 + 各引擎(whisper / sensevoice /
    │                         funasr / anime_whisper / remote)
    └── ui/                   PyQt6:悬浮窗、字幕窗口、设置面板、托盘、热键
server/asr_server.py          独立远程 ASR 服务端(见 REMOTE_ASR.md)
```

- 线程模型:采集线程(32ms 块 + VAD)→ ASR 队列线程 → ASR worker **子进程**(隔离推理,崩溃自动重启)→ 翻译(异步)→ Qt 信号刷新 UI
- 开发者请阅读 [CLAUDE.md](CLAUDE.md) 了解完整架构、依赖规则与实现细节

## 🧑‍💻 开发

```bash
uv sync --all-groups      # 创建/修复虚拟环境(幂等)
uv run main.py            # 启动
uv run pytest             # 运行测试
uv run ruff check .       # 代码风格检查
```

- 环境一律通过 uv 管理(`pyproject.toml` + `uv.lock`),不要在虚拟环境里 `pip install`;临时工具用 `uvx`(如 `uvx ruff`)
- 远程 ASR 服务端依赖:`uv sync --group remote-server`

## 📜 更新日志

查看 [中文更新日志](i18n/CHANGELOG_zh.md) | [English Changelog](i18n/CHANGELOG_en.md)

## 🙏 致谢

- [faster-whisper](https://github.com/SYSTRAN/faster-whisper) — 基于 CTranslate2 的 Whisper 推理
- [FunASR](https://github.com/modelscope/FunASR) — SenseVoice / Fun-ASR-Nano
- [Anime-Whisper](https://huggingface.co/litagin/anime-whisper) — 日语动画/Galgame 专用 ASR
- [Silero VAD](https://github.com/snakers4/silero-vad) — 语音活动检测

## ⭐ Star History

<a href="https://www.star-history.com/?repos=TheDeathDragon%2FLiveTranslate&type=date&legend=top-left">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/image?repos=TheDeathDragon/LiveTranslate&type=date&theme=dark&legend=top-left" />
    <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/image?repos=TheDeathDragon/LiveTranslate&type=date&legend=top-left" />
    <img alt="Star History Chart" src="https://api.star-history.com/image?repos=TheDeathDragon/LiveTranslate&type=date&legend=top-left" />
  </picture>
</a>

## 📄 许可证

[MIT License](LICENSE)
