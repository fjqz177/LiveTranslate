# LiveTranslate 行为基线（验收基线 v1）

> 用途：重做（rewrite）期间"行为零变化"承诺的验收依据。本文件冻结于 Phase 0（2026-08-16），
> 描述当前 Windows 版（refactor/architecture @ 10054bb + deps 升级）的**用户可见行为**。
> 重做各阶段 Gate 与 §7 验收清单逐项对照本文件。任何重做后的行为差异要么是有意变更（需在
> 计划中登记），要么是回归（必须修复）。
> 注（2026-08-18）：数据布局已统一为"数据随应用/仓库根"（见 CLAUDE.md §9 与 docs/development/重做执行计划.md §0），
> 本基线中的数据位置类描述仅为 Phase 0 历史快照。

## 1. 启动与生命周期

1. 启动入口：双击 `start.bat`（或 `uv run main.py`），黑色控制台窗口伴随运行。
2. 首次启动（无 user_settings.json）弹出**设置向导**：选择模型下载源（ModelScope/HuggingFace）
   与缓存路径 → 自动下载 Silero VAD + SenseVoice 模型（约 1GB）→ 完成后进入主界面。
3. 非首次启动但模型缺失：自动弹出模型下载对话框补齐缺失模型。
4. 界面语言跟随系统：中文系统显示中文，其余显示英文（托盘/面板/悬浮窗按钮全部随语言切换）。
5. 日志写入 `logs/livetrans_YYYYMMDD_HHMMSS.log`；设置写入 `user_settings.json`（原子写）。
6. 单实例无检测：重复启动会开第二个完整实例（重做新增单实例唤起）。

## 2. 主悬浮窗（Overlay）

- 两行头部：第 1 行 = 可拖动标题区 + 按钮（Hide / Subtitle / Paused·Running / Clear /
  Full·Compact / Settings / Quit）；第 2 行 = 复选框（Click-through / Top-most / Auto-scroll /
  Taskbar）+ 翻译模型下拉 + 目标语言下拉。
- 消息卡：原文（上，次要色）+ 译文（下，主色）；流式翻译逐字更新（50ms 节流）；消息保留至
  清空或会话结束；右键菜单可导出原文/译文/全部。
- 置顶：切换 WindowStaysOnTopHint（切换后 show() 生效）。
- 鼠标穿透：Win32 WS_EX_TRANSPARENT 动态切换——光标在头部区域内不穿透（头部可点），
  其余区域穿透；开启后靠热键/托盘恢复交互。
- 自动滚动：新消息/翻译自动滚到底部；关闭后停在当前位置。
- 紧凑模式：只保留头部一行，200ms 高度动画（用 frameGeometry 避免 MINMAXINFO 不匹配）。
- 位置持久化：move/resize 500ms 防抖保存 overlay_x/y/w/h；重启恢复；设置面板可一键重置位置
  （悬浮窗回屏幕右下角）。
- MonitorBar：ASR 设备名、CPU/RAM/GPU 占用、ASR/TL 计数、token 用量与费用估算（¥/$ 随界面语言）。

## 3. 托盘

- 菜单：暂停 / 悬浮窗开关 / 字幕窗口开关与鼠标穿透 / 翻译模型 / 目标语言（近 30 种）/
  ASR 语言提示 / 导出到文件 / 显示日志 / 显示设置 / 退出。
- 日志窗启动即创建但隐藏，托盘"显示日志"唤出。

## 4. 全局热键（Windows 专属，默认组合）

| 组合 | 功能 |
|---|---|
| Ctrl+Alt+P | 暂停 / 继续 |
| Ctrl+Alt+H | 显示 / 隐藏主悬浮窗 |
| Ctrl+Alt+S | 开关独立字幕窗 |
| Ctrl+Alt+C | 清空字幕 |

注册失败（被占用）仅记录日志，无用户提示（重做需改进为用户可见）。

## 5. 独立字幕窗（OBS 采集）

- Ctrl+Alt+S 或悬浮窗 Subtitle 按钮打开；无边框、透明、中键拖动、自动隐藏（可设时长）；
  默认位置 (100,100)；逐行字体/颜色/描边/对齐/动画独立设置；鼠标穿透可配；
  QPainterPath 描边 + QPixmap 缓存渲染，动画只 blit 缓存。
- 动画顺序：退场 → 高度变化（150ms OutCubic）→ 进场。
- OBS 用法：窗口采集 + 允许透明度。

## 6. 设置面板（7 个 Tab，自动保存）

Tab：VAD/ASR、翻译、样式、字幕、基准、缓存、变更日志。所有改动 300ms 防抖自动保存
（无保存按钮）；VAD/能量滑条实时更新标签、释放才保存；系统提示词 600ms 防抖自动应用。

### 6.1 识别（VAD/ASR）
- 引擎：Whisper(faster-whisper) / FunASR(SenseVoice) / Fun-ASR-Nano·MLT-Nano / Anime-Whisper /
  Remote Whisper；切换时缺模型自动下载，加载失败自动回滚上一引擎。
- 参数：VAD 阈值、静音上限、min/max 语音时长、语言提示、增量 ASR 开关、设备选择
  （输出回环 + 可选麦克风混入，跟随系统默认或指定设备）、Whisper/SenseVoice pad。

### 6.2 翻译
- 模型列表（增删改/设为默认/测试），每模型：API Base / Key / 模型名 / 代理三态 /
  no_think / no_system_role / streaming / json_response / context_turns /
  input·output 单价 / overrides / extra_body；编辑当前生效模型立即应用。
- 系统提示词预设（daily/esports/anime）+ 自定义；上下文窗口；温度/最大 token 默认。

### 6.3 样式
- 14 套主题预设（含 Dracula/Nord/Tokyo Night/Catppuccin 等）+ 默认高对比黑底白字；
  原文/译文独立字体、字号、颜色、描边；窗口透明度；显示时长。

### 6.4 字幕 / 基准 / 缓存 / 变更日志
- 字幕：三条文本行逐行字体/颜色/描边/对齐/动画；自动隐藏；位置重置。
- 基准：内置例句集跑当前翻译模型，输出速度与质量对比。
- 缓存：模型路径（默认 `./models/`）、清理、打开模型/转录目录（os.startfile）。
- 变更日志：渲染 i18n/CHANGELOG_{lang}.md 为 HTML。

## 7. 管线行为（用户可感知部分）

- 播放外语视频 → 约 1-3 秒内出现原文，随后出现译文（流式逐字）。
- 增量 ASR：长句边说边出；停顿切分；已提交文本不回退（回声去重）。
- 设备热切换：插拔耳机自动跟随系统默认设备（约 2s 检测周期）。
- 会话转录：实时写入 `transcripts/` 三份文件（原文/译文/全部），设置可关。
- 翻译 API 不可达：请求 10s 超时；输出重复循环触发 RepetitionError 并显示警告。

## 8. 数据与文件（重做需迁移的旧布局）

| 数据 | 位置 |
|---|---|
| 用户设置 | `user_settings.json`（项目根） |
| 模型缓存 | `./models/`（MODELSCOPE_CACHE/HF_HOME/TORCH_HOME 指向） |
| 会话转录 | `transcripts/` |
| 日志 | `logs/` |
| 默认配置 | `config.yaml` |

## 9. 已知问题（重做修复对象，冻结为基线）

1. 全局热键注册失败无用户可见提示；热键仅 Windows。
2. 鼠标穿透仅 Windows（WS_EX_TRANSPARENT）。
3. GPU 监控仅 NVIDIA CUDA；无加速器时恒显示 0。
4. 内存告警文案要求用户理解"重启释放 C 分配器缓存"。
5. 重复启动无单实例处理。
6. 更新依赖 git pull（需用户装 Git）。
7. 安装/卸载/更新/签名/权限引导缺失（分发形态为绿色 zip + bat）。
8. os.startfile 打开目录（Windows 专属）。
9. 字体默认 Microsoft YaHei（macOS/Linux 无此字体）。
10. torch-before-PyQt6 导入顺序咒语与 .torch-index 三档变体机制（Windows 开发期产物）。
