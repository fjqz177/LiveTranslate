# CLAUDE.md

本文件是在此仓库工作的 AI 助手 / 新开发者的总索引：当前状态、环境与命令、架构红线、子系统地图、配置事实、常见陷阱。权威细节在各专题文档（`docs/`、`docs/development/重做执行计划.md`）；本文件优先保证"准确且可执行"。**与代码不一致时以代码为准，并顺手修正文档。**

## 1. 项目概览

LiveTranslate 是**实时音频翻译字幕工具**：采集系统音频回环 → VAD → ASR 语音识别 → LLM 翻译（OpenAI 兼容 API）→ 悬浮字幕。产品形态 = 托盘 + 悬浮字幕窗 + 全局热键 + 独立字幕窗（OBS 采集）。技术栈：Python 3.12 + PyQt6 + uv + onnxruntime（VAD/SenseVoice）+ pydantic + httpx/openai + PyInstaller onedir + ruff/mypy/pytest/pre-commit + release-please。

- 仓库：`https://github.com/fjqz177/LiveTranslate`（origin）；上游 `TheDeathDragon/LiveTranslate`（upstream）
- **uv workspace 双包**：`livetranslate`（GUI 应用，src/livetranslate）+ `livetranslate-server`（远程 GPU ASR 服务，src/livetranslate_server，FastAPI/faster-whisper）
- 规模：`src/` + `tests/` 共约 3 万行；pytest 全量 **594 passed + 1 skipped**（2026-08-30 实测；server 包测试在无 fastapi 的 base 环境自跳过）
- 目标平台：**仅 Windows 10/11**（用户决策：无其他平台设备可测，2026-08-30 起不再考虑跨平台——platform/audio/asr/CI/打包/文档全部收敛到 win32；`docs/superpowers/specs/2026-08-30-windows-only-packaging-refactor.md`）

## 2. 当前状态（接手基线，截至 commit fc24df4）

- 分支：**`rewrite` 是唯一开发线**；`main` 冻结（只收 critical 热修）。重做完成后一次性合并回 main 并打 v1.0.0。
- 阶段进度：Phase 0–7 代码全部完成；Phase 8 环境内可交付项（README/docs 重写、引擎一键安装、远程服务打包、winget 模板）完成。**唯一权威进度表是 `docs/development/重做执行计划.md` §0 执行记录**，每次里程碑提交后要同步它。
- 平台成熟度：**Windows 10/11 是唯一目标平台**（完整可用；开发与验收主平台，本机实测过 WASAPI/热键/全链路）。macOS/Linux 相关后端与文档已按 Windows-only 决策移除（spec 2026-08-30）。

#### 分发链路完成度真值表（SelfServe P0–P2）

| 优先级 | 环节 | 状态 |
|---|---|---|
| P0 | Windows 一键打包脚本（`scripts/package_windows.ps1`） | ✅ |
| P0 | Tier1 归零（`hub_downloader`，冻结产物 626→188MB） | ✅ |
| P0 | fbank 去 torchaudio | ✅ |
| P0 | 数据根安装目录 `data\` | ✅ |
| P0 | 文档修复 | ✅ |
| P0 | uv 开发者单命令入口（`livetranslate-check` / `livetranslate-package` console scripts，已取代并删除 justfile） | ✅ |
| P0 | 变体 requirements（cpu/cu126） | ✅ |
| P1 | 引擎运行时管理器 | ✅ |
| P1 | 完整性门 | ✅ |
| P2 | 三通道 web installer | 🔶（stub MVP 完成：BITS 双跳 + 修复检测；IDP 组件化边下边装与 CI 编译验证待做） |
| P2 | 修复模式 | 🔶（stub/完整包重跑即修复已接线；应用内完整性验证为可选增强） |
| P2 | 离线完整版组件（preload + Components） | 🚫 **已取消**（用户决定安装版单形态：引擎一律运行时 on-demand 联网下载进 `data\engines`，不预装；`build_preload.py` 已删） |
| P2 | 更新器回归（C4） | 🔶 已简化（改为「检查更新→GitHub 下载覆盖安装」；真机覆盖安装待 G7 验证） |

- **剩余工作全部是"环境外"的真人/真机/发布项**，按依赖顺序：
  1. G6 用户试跑（`docs/checklists/g6-user-test.md`，2–3 名真实用户，Phase 6 验收门）
  2. G7 分发全链路冒烟（`docs/checklists/g7-release.md`）
  3. CI 首跑（ci.yml 由 push/PR 触发；release.yml 由 tag v* / 手动触发）与 Windows 产物验证
  4. winget manifest 提交
  5. Phase 8：beta 发布 → 首批用户反馈 → 合并 main → v1.0.0
- 已知代码级缺口（写文档/回复用户时要如实标注，不要假装完成）：
  - 许可红线（`docs/development/licenses.md`）：Silero VAD 为 CC BY-NC 4.0（非商用）；SenseVoice 模型许可**待人工复核归档**；PyQt6 发行许可（GPL vs 商业）待确认

## 3. 环境与运行

所有环境管理走 **uv**（`pyproject.toml` + `uv.lock`；`[tool.uv] required-version = ">=0.9.0"`，不需要系统 Python）：

```bash
# 基础依赖 + 默认引擎（torch 走 PyTorch 官方 cu126 索引）
uv sync --extra engine-funasr --extra engine-whisper
uv run livetranslate              # 控制台脚本入口 = livetranslate.__main__:main

# CPU-only torch 变体（开发机无 NVIDIA 时用；原理：--index 覆盖 pytorch 索引）
uv sync --extra engine-funasr --extra engine-whisper \
  --index "pytorch=https://download.pytorch.org/whl/cpu" --index-strategy unsafe-best-match

uv run livetranslate --smoke      # CI 打包冒烟：offscreen + 临时数据目录 + 10s 自动退出
# 远程 GPU ASR 服务（workspace 第二包：必须带 --package，直接 uv run 会报 program not found）
uv run --package livetranslate-server livetranslate-server
uv run pre-commit install         # 提交前自动跑 hooks（首次接手时执行一次）
```

- 基础依赖**刻意不含 torch**（`tests/test_requirements.py` 守护）：VAD 与 SenseVoice-ONNX 走 onnxruntime；whisper 走 ctranslate2（faster-whisper）。
- **永不 `pip install`**（uv sync 会按 lockfile 剪除未锁定包）；临时工具用 `uvx`（如 `uvx ruff`）。
- 冻结打包（PyInstaller）不含引擎依赖，引擎依赖运行时由内嵌 uv 管理（ADR-007/SelfServe，实施中：P1 未完成）。

## 4. 质量门（提交前必须全绿）

**人、agent、CI 共用唯一的权威入口**：

```bash
uv run livetranslate-pr               # lock --check → ruff → format → mypy → pytest 全量
uv run livetranslate-pr --smoke       # + 打包冒烟（改到启动/打包路径时）
uv run livetranslate-pr --git-audit   # + .gitignore 自检（防提交运行时数据）
```

它通过 == 真绿；任何一步红停下修，不要绿着你的部分留红。格式不符先 `uv run ruff format .` 再跑门。

- mypy 全局 `strict = true`，但分层推进：**core/ 与 platform/ 全严格**；modeling/audio/asr/ui/app/server 通过 `[tool.mypy.overrides]` 关闭旧代码错误族，随阶段门逐步收严（见 `docs/development/重做执行计划.md` Phase 门）。
- pytest 标记：`engine`（真实模型对拍测试，缺模型时用 skipif 自跳过）；`platform` 已声明但当前无测试使用。
- pre-commit hooks（快反馈+自动修，非全量）：ruff --fix、ruff-format、mypy（PyQt6-stubs）、gitleaks、trailing-whitespace、end-of-file-fixer、check-added-large-files（1MB）、check-merge-conflict。全量 pytest/mypy 由 `livetranslate-pr` 承担（pre-commit 不放，避免每次提交 ~90s）。
- 每次里程碑提交后同步 `docs/development/重做执行计划.md` §0 执行记录表（`docs:` 前缀提交）。

## 5. 提交规范

- Conventional Commits：`feat|fix|refactor|chore|docs|test|ci(scope): 英文摘要`，允许附中文说明（本仓库惯例：如 `phase7a(更新器·打包): 更新清单核心（Ed25519 验签）+ …`），**无 Co-Authored-By**。
- 已存在 scope：ui, core, modeling, audio, asr, platform, deps, ci, tests, docs, packaging。
- 分支纪律：`rewrite` 唯一开发线，小改直提；跨模块/探索改走 `feat/xxx` → PR → CI 绿 → squash；`main` 冻结仅 critical 热修。**禁 force push 到 rewrite/main**（分支保护会挡）。
- 提交前 `uv run pre-commit` + `uv run livetranslate-pr`；勿提交运行时数据（settings/models/data/engines/dist/coverage），用 `--git-audit` 自检。
- 涉及评审的改动从 rewrite 开 `feat/xxx`、`fix/xxx`。

## 6. 架构：分层与依赖方向

全部由 `tests/test_architecture.py`（AST 扫描，零第三方依赖）守护：

```
src/livetranslate/__main__.py   唯一入口：apply_cache_env() → torch（仅 win32，可选）→ app.main()
  |-- app.py                    组合根：setup_logging、LiveTranslateApp、main()（启动序列/向导/下载/装配）
  |-- core/                     纯核心：无 Qt、无引擎、无 audio/asr
  |-- modeling/                 模型注册表/缓存/下载（models_dir 参数化；无 Qt/audio/asr）
  |-- audio/                    采集后端协议 + 各 OS 后端 + VAD（onnxruntime）
  |-- asr/                      ASR 协议/worker 子进程/client/controller/引擎
  |-- platform/                 PAL：热键/系统集成/窗口/权限（Windows-only，hotkey/system 各一个 win32 后端）
  |-- ui/                       全部 Qt：悬浮窗/面板/向导/诊断/图标/外壳
  |   |-- app_services/         纯服务层（M-COMPOSE）：worker_config/settings_applier；只有 app.py import，服务永不 import livetranslate.app
  |   |-- memory_monitor.py     MemoryMonitor：RSS/GPU 快照 + 阈值 warn-once + 周期 timer；collaborator 读经闭包懒读（app.py 注入），torch 可选
src/livetranslate_server/       远程 ASR 服务（uv workspace 第二包，不 import 主包）
```

硬规则（改代码前默念一遍，违反即测试红）：

1. **仓库根无任何 .py 模块**；新模块只进 `src/livetranslate/`。
2. `__main__.py` 独占导入顺序：`apply_cache_env()` 必须在 `import torch` 之前；shim 本身不 import Qt（app.py 才 import）。
3. **所有 `__init__.py` 必须为空**（禁止 import 级联）。
4. core / modeling / audio / asr **不得 import PyQt6**。
5. 分层不得向上：core 不得 import ui/audio/asr；modeling 不得 import ui/audio/asr；audio 不得 import ui/asr/modeling；asr 不得 import ui。
6. platform 不得 import ui 或 asr.engines；**只有 `platform/window.py` 允许 import Qt**（原生窗口微调）。
7. `asr/engines/*` 只能依赖 protocol/i18n/paths/modeling/vendor；禁 Qt/ui/translator/pipeline。
8. **只有 asr/ 自己可以 import `asr.engines`**——GUI 进程永不加载引擎后端（只有 worker 子进程加载），引擎缺依赖时优雅降级并给用户"安装引擎（N MB）"提示。
9. `livetranslate.app` 是组合根：除 `__main__.py` 外包内无人 import 它。`ui/app_services/` 是它私有的纯服务层：**只有 `app.py` import 服务**，服务永不 `import livetranslate.app`（无 `importlib.import_module`/`sys.path.insert` 外溢）。

依赖策略（`tests/test_requirements.py` 守护）：base 无 torch/torchaudio/funasr/faster-whisper/silero-vad；extras 中 torch==2.11.0 与 torchaudio==2.11.0 必须成对出现；`pyaudiowpatch==0.2.12.8` 带 `sys_platform == 'win32'` 标记；关键 pin：openai>=3.0.0、PyQt6>=6.5,<7、pysbd>=0.3.4,<1、numpy>=2.2.6；workspace 必须含 server 包。

## 7. 线程 / 进程模型

| 实体 | 职责 |
|---|---|
| 主线程 | Qt 事件循环（全部 UI） |
| 采集线程 | `Pipeline._capture_loop`：读音频块（32ms）→ RMS 监控 → VAD → 段入队；空闲时用静音块冲刷 VAD |
| ASR 队列线程 | `Pipeline._asr_loop`：队列（maxsize 16，满则丢最旧）→ `AsrController.transcribe()`；空闲期做 worker 回收/探活 |
| ASR worker 进程 | `asr/worker.py`：spawn + `multiprocessing.Pipe`，承载引擎与模型推理；崩溃自动重启（最多 3 次） |
| 翻译线程池 | `ThreadPoolExecutor(max_workers=8)`：LLM 流式翻译；字幕窗多语言并行 |

- 跨线程 UI 更新一律 **Qt 信号**；全局热键后端回调在其自身线程，经 `QMetaObject.invokeMethod(..., QueuedConnection)` 编组回主线程（`ui/hotkeys.py`）。
- ASR 就绪状态由 `AsrController.ready` 跟踪；设置变更从 Qt 线程**延迟**到 ASR 线程下一次 transcribe 前应用（pending language/padding，避免 UI 阻塞在跨进程管道上）。
- worker 生命周期健壮性：transcribe 请求超时 60s → 杀进程重拉；空闲每 5s ping 探活；worker RSS 超过加载基线 2048MB → 优雅回收（防 FunASR/CTranslate2 原生泄漏）；主进程内存（主+worker RSS）超 4096MB 告警建议重启。

## 8. 各层职责导览（文件级）

- **`__main__.py`**：唯一入口。`--smoke` 时在 paths 计算前注入 `LIVETRANSLATE_PORTABLE_DIR` + `QT_QPA_PLATFORM=offscreen`；torch 导入仅 win32 且 ImportError 时置 None。
- **`app.py`**：组合根。setup_logging（含 excepthook/threading.excepthook 收集 `UNCAUGHT_ERRORS`，smoke 失败判据）、`LiveTranslateApp`（装配 audio/VAD/Translator/AsrController/Pipeline、内存诊断经 `ui/memory_monitor.py` 的 `MemoryMonitor` 闭包外置——collaborator 快照读留在组合根、引擎切换带失败回滚）、`main()`（单实例 → 直接进主界面（**无首启向导/缺模型/引擎门**——模型、引擎、镜像/代理等环境补全全部按需在『设置→识别』页，overlay 空态引导路由过去；仅 `_switch_asr_engine` 切引擎缺模型时才弹 `ModelDownloadDialog`）→ LogWindow/Panel/Overlay/SubtitleWindow → deferred init → tray shell → smoke 自动退出）。`_switch_asr_engine`/`_on_settings_changed` 的纯决策逻辑已下沉到 `ui/app_services`（`build_worker_config`/`apply_settings`）；组合根只保留模态骨架。
- **`devtools.py`**：单命令 dev 工作流（`uv run livetranslate-pr` 权威门 `gate_main`/`check_main`/`package_main`，`_GATE` 步骤表 + `_git_audit` 反向扫描）。
- **`core/`**（纯核心）：
  - `paths.py` 运行时数据根解析（显式覆盖 > 冻结安装根 `data\` > 开发默认仓库根，`LIVETRANSLATE_PLATFORM_DIRS=1` 退回 platformdirs）；`settings.py` 原子写 + 旧 `user_settings.json`/platformdirs 设置单向迁移；`i18n.py` yaml 文案 + 语言表；`theme.py` 14 套样式预设 + 校验；`segment_text.py` pysbd 分句/回声去重/短句判定；`translator.py` LLM 客户端与请求装配；`pipeline.py` 实时流水线与增量 ASR 状态机；`transcript_writer.py` 会话转录三件套；`benchmark.py` 内置翻译基准；`diagnostics.py` 诊断收集与脱敏 zip；`systeminfo.py` 无 torch 加速器探测；`errors.py` 翻译错误分类（§3.6 文案键）；`updater.py` 更新清单验签/比对/下载校验；`engine_runtime.py` 引擎区元状态机 + `VENV_BACKED_ENGINES` 单源；`uv_runner.py` 内嵌 uv 执行器（`VARIANTS=('cpu','cu126')`；镜像候选：pypi official/tsinghua/aliyun/nju/ustc、torch official/nju）；`version.py` 版本单一来源。
- **`modeling/`**：`registry.py`（模型注册表/纯规范化，无 I/O）、`cache.py`（缓存路径判定，models_dir 参数化）、`manager.py`（代理上下文 `_proxy_env`、`apply_cache_env()`、下载管理、向旧代码重导出）、`hub_downloader.py`（轻量 httpx REST 下载器，弃 SDK）。
- **`audio/`**：`backend.py`（`AudioBackend` Protocol：float32 16k mono、32ms 块、`read_chunk` 返回 (audio, mic_rms)）、`registry.py`（后端分发 WASAPI/null 退化）、`backends/`：wasapi（Windows 回环，实测可用）、null（降级兜底）；`resample.py`、`vad/{scorer,processor,segmenter}.py`（Silero VAD 经 onnxruntime，有状态 LSTM 支持 reset）。
- **`asr/`**：`protocol.py`（wire 协议 v1：transcribe/set_language/set_input_padding/ping/shutdown；`TranscriptionResult`/`EngineCapabilities`/`ASREngineBase`）、`worker.py`（子进程入口 + 引擎工厂表 `_ENGINE_FACTORIES`：whisper/funasr/anime-whisper/sensevoice-onnx）、`client.py`（主进程代理，spawn + Pipe + 超时）、`controller.py`（引擎切换/崩溃恢复/回收/探活状态机）、`remote.py`（远程服务器引擎，进程内 HTTP）、`registry.py`（`ENGINE_REGISTRY` + `recommend_engine`）、`availability.py`（extras 探针）、`fbank.py`（纯 numpy fbank/LFR 前端，SelfServe P0-A3 去 torchaudio）、`engines/`（whisper/sensevoice/sensevoice_onnx/funasr/funasr_nano/anime_whisper）、`vendor/funasr_nano`（第三方 vendored 代码，ruff/mypy 排除，勿改）。
- **`platform/`**：`hotkeys.py`（`HotkeyCombo` Windows 表达式 + 映射）、`system.py`（`SystemIntegration`：打开路径/自启/单实例/`AcceleratorInfo`）、`permissions.py`（三态权限，Windows-only 恒 `NullPermissionStatus`）、`window.py`（Qt 优先的窗口函数，唯一可 import Qt）、`registry.py`（恒返回 Win32 实例）+ `{hotkey,system}_backends/win32.py`（macOS/X11/Linux/兜底后端已按 Windows-only 决策删除）。
- **`ui/`**：`app_shell.py`（托盘菜单/热键/跨窗口装配）、`app_services/`（M-COMPOSE 纯服务层：`app_services/worker_config.py` `WorkerSwitchPlan`+`build_worker_config`、`app_services/settings_applier.py` `apply_settings`；只有 app.py import，服务永不 import livetranslate.app）、`memory_monitor.py`（`MemoryMonitor`：RSS/GPU 快照 + 阈值 warn-once + 周期 QTimer，torch 可选 try/except；collaborator 快照读（worker pid/VAD buffer/overlay msgs/计数器/GPU）经 app.py 注入的闭包懒读，AsrController 先于 pipeline 建）、`overlay.py`（**re-export shim**，向后兼容旧公开面：`SubtitleOverlay`/`ChatMessage`/`MonitorBar`/`DragHandle`/`ErrorBanner` + `DEFAULT_STYLE`/`META_COLOR_*`/`hex_to_rgba`/`migrate_style`；新代码应直接 import 叶子模块，私有 CSS 常量各留叶子模块不起 shim 里）、`overlay_message.py`（`ChatMessage` 单条消息气泡 + `_escape`）、`overlay_monitor.py`（`MonitorBar` 音频/VAD/系统监听条 + `_BAR_CSS_TPL`）、`overlay_controls.py`（`DragHandle` 顶栏 + `_DragArea` + `_BTN_CSS`/`_COMBO_CSS`/`_CHECK_CSS`）、`overlay_banner.py`（`ErrorBanner` 错误横幅）、`overlay_window.py`（`SubtitleOverlay` 悬浮主窗：全部信号/_on_* slots/click-through/消息增删导出/空态引导）、`subtitle_config.py`（`_resolve_image_path`/`_merge_settings`/`DEFAULT_SUBTITLE_WIN_SETTINGS`，只 import pathlib）、`subtitle_text_widget.py`（`_SubtitleTextWidget` 字幕文本渲染/动画/rewrap）、`subtitle_window.py`（**re-export shim**，经 import 绑定 `SubtitleWindow`/`_SubtitleTextWidget`/`DEFAULT_SUBTITLE_WIN_SETTINGS`/`_merge_settings`/`_resolve_image_path` 向后兼容，`SubtitleWindow` 本体留此；新代码应直接 import 叶子模块）+ `subtitle_settings.py`（OBS 字幕设置页）、`panel/panel.py` + `panel/_chrome.py`（Chrome QSS+palette pair）+ `panel/_tab_base.py`（`TabBase` + `page_header`/`ScrollPage`）+ `panel/tabs/`（7 页：常规/翻译/识别/字幕/数据与存储/诊断/关于 + 独立基准工具窗；about 页渲染 i18n CHANGELOG 为 HTML；`panel/tabs/vad_tab.py` 为 M-SPLIT 组合根 `VadTab(TabBase, _EngineRuntimeMixin, _WhisperDownloadMixin)`——引擎安装编排在 `panel/tabs/vad_engine.py`（`_EngineRuntimeMixin`）/ whisper 模型下载在 `panel/tabs/vad_whisper.py`（`_WhisperDownloadMixin`），信号 `engine_install_finished`/`runtime_progress` 留 `VadTab`。识别页另承载「下载源（高级）」折叠组（hub/pypi 镜像/torch 镜像/下载代理，写 `engine_runtime.mirror`/`torch_mirror` 与 `download_proxy`））、`diagnostics.py`、`dialogs.py`（`ModelDownloadDialog`/`_ModelLoadDialog` 等）、`dependency_dialog.py`（`EngineBootstrapDialog` 引擎运行时安装弹窗，识别页按需 `exec()`，含可滚动输出面板与取消中止）、`log_window.py`、`icons.py`、`hotkeys.py`（Qt 信号适配）、`single_instance.py`（QLocalServer 唤醒）、`settings_bridge.py`（`SettingsStore`，Qt 信号包装纯持久层）、`platform_notes.py`。
- **`livetranslate_server/`**：`__main__.py`（FastAPI 服务，faster-whisper over HTTP）。

顶层资源：`config.yaml`（出厂默认）、`i18n/{zh,en}.yaml`（全部 UI 文案）+ `i18n/CHANGELOG_{zh,en}.md`（关于页变更日志）、`assets/icons/`（程序图标多尺寸 + 托盘三态）、`packaging/`（livetranslate/server 两个 .spec、installer.iss）、`scripts/`（export_sensevoice_onnx.py、generate_icons.py、test_audio.py、package_windows.ps1）。

## 9. 配置与数据

- **`config.yaml`**：出厂默认（audio/asr/translation/subtitle 四段）。运行期用户设置存 **settings.json**。
- **数据根（SelfServe P0-A4 + 统一布局）**：冻结版全部数据（settings / 模型 / 转录 / 日志 / 引擎区）在安装目录 `data\` 下；**开发版默认也在仓库根**（与冻结版同一规则，行为同步），`LIVETRANSLATE_PLATFORM_DIRS=1` 才退回 platformdirs。
- **settings.json 位置**：开发版 = 仓库根 `settings.json`（默认），冻结版 = 安装目录 `data\settings.json`；`LIVETRANSLATE_PLATFORM_DIRS=1` 时开发版退回 `platformdirs.user_config_dir("LiveTranslate")/settings.json`（Windows：`%LOCALAPPDATA%\LiveTranslate`）。**写入永远原子**（tmp + replace）；损坏回退默认。迁移单向且保留原文件：旧 platformdirs 设置优先于旧仓库根 `user_settings.json`（`core/settings.py`）。
- **设置存储边界（M-SETTINGS）**：`ui/settings_bridge.py` 的 `SettingsStore` 读返回**副本**（`snapshot()`/`load()`/`seed()` 均 `dict(...)`）、写为 **replace-merge**（`update` 重绑新 dict，内部 `_settings` 从不外发）、保存**原子**（走 `core/settings.py` 的 tmp+replace）；无 `data`/`setdefault`/per-key `changed`。面板编辑走**显式 draft/commit**：tab 经 `TabBase.settings`（= `panel._current_settings`）就地改的 panel-local 工作副本（**唯一被授权的就地可变 copy**，永不外发），保存时 `panel.commit_now()` / `_apply_settings()` 把 draft `update` 进 store 原子落盘。改 settings 不用 `core/settings.py` 之外的手写 dict 写。
- **数据根优先级**（`core/paths.py`）：`LIVETRANSLATE_PORTABLE_DIR`（显式覆盖，CI smoke 用）> 冻结安装根 `data\` > 开发默认仓库根（`LIVETRANSLATE_PORTABLE=1`/仓库根 `portable.ini` 保留为兼容 no-op）> `LIVETRANSLATE_PLATFORM_DIRS=1` 退回 platformdirs。全部数据（设置/模型/转录/日志/引擎/单实例锁）随应用目录。
- **模型缓存 `models_dir()`**：数据根下 `models/`（开发默认 = 仓库根 `models/`，冻结版 = 安装目录 `data\models`，SelfServe P0-A4）；退回 platformdirs 时旧仓库根 `models/` 仍优先（避免重下多 GB）。`apply_cache_env()` 必须在 torch 前调用（设 MODELSCOPE_CACHE/HF_HOME/TORCH_HOME）。
- 转录在数据根 `transcripts`、日志在数据根 `logs`（开发默认 = 仓库根；退回 platformdirs 时为 user_data_dir/user_log_dir）；冻结版分别在安装目录 `data\transcripts`、`data\logs`。
- 常用设置键（settings.json 顶层，面板即这些键的编辑器）：`models`（翻译模型列表）+ `active_model`、`asr_engine`/`funasr_model`/`whisper_model_size`/`asr_device`/`hub`（ms/hf）/`download_proxy`、`asr_language`/`target_language`、`audio_device`/`mic_device`、`sensevoice_pad_seconds`/`whisper_pad_seconds`、`incremental_asr`/`interim_interval`、`timeout`、`auto_save_transcript`、`reduce_motion`、`style`、`ui_lang`、`hotkeys`、`overlay_x/y/w/h`、`start_hidden`、`subtitle_mode`、`remote_asr_url`。
- **`asr_engine` 存的是 worker-frontier `engine_type`**（M-MATRIX）：其取值 = `ENGINE_REGISTRY[id].engine_type`（whisper / funasr / sensevoice-onnx / anime-whisper / remote-whisper），不是 registry id。识别页引擎下拉由 `GUI_ENGINE_ORDER`/`ENGINE_REGISTRY` 派生（userData = registry id），恢复时经 `engine_id_for_type()` 逆行；`recommend_engine(accel)` 返回 registry id，`app.py` 再解析 `.engine_type`（CPU→sensevoice-onnx，CUDA→whisper）。

## 10. 翻译模型配置与 Translator

每个模型的用户可见字段（settings `models[]` 元素）：`name`、`api_base`、`api_key`、`model`、`proxy`（`"none"`/`"system"`/自定义 URL）、`no_system_role`、`no_think`、`streaming`、`json_response`、`context_turns`、`input_price`/`output_price`（每百万 token 计价）、`overrides`（temperature/top_p/max_tokens/frequency_penalty/presence_penalty/seed）、`extra_body`。

- **`Translator._build_request_kwargs()` 是唯一的请求装配点**；改请求形状只动这里（`core/translator.py`）。
- `no_think`：DeepSeek 端点/模型名 → `extra_body={"thinking":{"type":"disabled"}}`；其余（Qwen 等）→ `{"enable_thinking": False}`。
- `json_response` → `response_format`：默认兼容模式 `{"type": "json_object"}`（DeepSeek/Qwen 通用）；`json_schema_mode`（per-model 开关，旧模型自动保真迁移）才发 strict json_schema `{"t": "翻译文本"}`。
- 系统提示词模板支持 `{source_lang}/{target_lang}/{context}` 占位符；预设 `PROMPT_PRESETS`：daily/esports/anime/webid。
- 错误分类（`core/errors.py` → i18n 键）：401→`err_401`、429→`err_429`、代理→`err_proxy`、超时→`err_timeout`、连接拒绝→`err_conn_refused`；三面一致（行内/悬浮窗横幅/诊断卡）。输出重复回环抛 `RepetitionError`。
- openai SDK 是 3.x 基线 + httpx 0.28 shim（`make_openai_client`）；升级 openai 4 前重验 httpx2 类型兼容性（pyproject 内有注释）。

## 11. 引擎矩阵

`asr/registry.py` 的 `ENGINE_REGISTRY`（Windows-only，条目均 `platforms=("win32",)`）：faster-whisper、sensevoice-funasr（legacy torch 路径）、sensevoice-onnx（推荐，基础依赖即可跑）、anime-whisper（日文特化）、remote（局域网 GPU 服务器）。（mlx-whisper/whisper-cpp 已删：darwin 专属/死桩；funasr-nano 不再是独立 ENGINE 条目——Nanos 作为 MODEL 活在 legacy "funasr" 引擎的模型下拉下。）每个条目带**必填** `engine_type`（= worker `_ENGINE_FACTORIES` 键 = 持久化 `settings['asr_engine']` = `worker_config['engine_type']`）：faster-whisper→whisper、sensevoice-funasr→funasr、sensevoice-onnx→sensevoice-onnx、anime-whisper→anime-whisper、remote→remote-whisper。`recommend_engine(accel)`：CUDA → faster-whisper，否则 sensevoice-onnx（返回 registry id，调用方需解析 `.engine_type`）。

- extras 映射（pyproject）：`engine-whisper`（faster-whisper）、`engine-funasr`（**funasr==1.4.2 精确 pin** + torch/torchaudio 2.11.0 + 大量传递依赖）、`engine-cuda`（torch）、`engine-sensevoice-onnx`（空列表占位，运行时用 base onnxruntime；fbank 前端为 `asr/fbank.py` 纯 numpy，SelfServe P0-A3 去 torchaudio）。（`engine-mlx`/`engine-whispercpp` 已随 mlx-whisper/whisper-cpp 死桩删除；`engine-nano` 已删——Nanos 是 legacy "funasr" 引擎下的 MODEL，不再是独立 ENGINE。）
- **funasr 升版本要走 `uv lock --upgrade-package funasr` + 引擎冒烟**，不得随手 bump（pyproject 注释有说明）。
- worker 侧实际可加载：whisper/funasr/anime-whisper/sensevoice-onnx（子进程）+ remote-whisper（进程内 HTTP，不需要子进程隔离）。
- 冻结产物（PyInstaller）无 pip：引擎依赖运行时由内嵌 uv 拉入安装目录 `data\engines` 引擎区（变体 cpu/cu126，ADR-007/SelfServe）；GUI"识别"页显示引擎状态（可用/缺依赖/缺模型）并支持一键安装（开发版 = `uv sync --extra`）。

## 12. 更新体系（§4.9）

已简化：自研 Ed25519 更新器（latest.json + 分离签名 + 静默重装）**已删除**（2026-08-31 用户决策：增加复杂度，不做后台自动更新）。

- 「检查更新」= `core/updater.py` 的 `check_latest_release()`：读 GitHub releases API（`api.github.com/repos/fjqz177/LiveTranslate/releases/latest`）→ 取 `tag_name` → strip 前导 v → `packaging.Version` 对比 `app_version()`。无清单、无签名、无密钥、无发布维护；版本真值即 GitHub release tag，不会与发布漂移。
- UI（`ui/panel/tabs/about_tab.py`）：关于页单一「检查更新」按钮（无 stable/beta 通道下拉）。有新版 → 弹窗显示版本号 → 「前往下载」按钮打开 `github.com/.../releases/latest`，让用户下载并覆盖安装。覆盖安装天然保留全部用户数据（`app\data` 分离）。uptodate/none/error 给出对应提示。
- 更新对用户是**手动覆盖安装**：新版 setup.exe 经 Inno `CloseApplications=yes` 终止运行中进程后覆盖 `{app}\app`，`{app}\data`（settings/models/engines/transcripts/logs）从不被安装器碰触。
- CI `release.yml`：删去了 `update-manifest` job（不再装配/签名 latest.json）；build job 末尾用 `softprops/action-gh-release` 发 setup.exe + sha256 到 GitHub Release——这就是 App「检查更新」所依赖的下载源。
- 已知约束：引擎依赖版本漂移**不做自动检测**（`engine_runtime` 只判 complete 不比版本）；记录在 roadmap，现阶段依赖稳定、不升级。

## 13. 平台差异与降级（detect → degrade → guide，禁止静默失败；Windows-only）

- 音频：Windows WASAPI 回环（pyaudiowpatch，本机实测）。
- 热键：Windows Win32 RegisterHotKey。默认热键：Ctrl+Alt+P（暂停）/H（悬浮窗）/S（字幕窗）/C（清空），可重绑，被占用时提示回退。
- 权限：Windows 无 macOS 三权限语义，`platform/permissions.py` 恒 `NullPermissionStatus`。
- 加速器探测不依赖 torch：Win 查 nvcuda.dll + nvidia-smi。
- 单实例：平台锁 + `QLocalServer` 唤醒（第二次启动唤醒已运行实例后退出）。
- 减少动效：`platform/window.prefers_reduced_motion`（Windows SPI）+ 设置键 `reduce_motion` 双向应用。
- **文档纪律：任何未真机验证的项必须如实标注"待真机验收"**，不得写成已支持。

## 14. i18n / 主题 / 视觉规范

- UI 文案全部进 `i18n/{zh,en}.yaml`，**zh/en 键奇偶一致**（`tests/core/test_i18n.py::test_zh_en_key_parity` 拦截）；§3.6 错误文案 28 条双列完整（另一测试拦截缺失翻译）。新增文案必须双写。
- 主题：`core/theme.py` `STYLE_PRESETS`（default + 13 预设 = 14 套）；对比度守卫（`tests/core/test_theme.py` 参数化遍历全部预设）：字幕文本（original/translation）对背景 ≥7:1、时间戳等元信息 ≥3:1，半透明底（bg_opacity<200）强制声明 ≥2px 描边补偿（overlay 渲染光晕）；新增预设必须过守卫；overlay 元信息色统一走 `META_COLOR_*` 常量；单一强调色。
- 设计令牌（`docs/development/重做执行计划.md` §3.5，改视觉前先读）：背景 `#0E1116`、译文 `#F2F4F7`、原文 `#A9B2BF`、强调 `#4C8DFF`；动效实测值：紧凑 200ms / 空态淡出 300ms / 字幕高度 150ms（命名常量，跟随 `reduce_motion`；原 180/120ms 规格已按实现校正）；状态设计：空态双分支、加载用真实进度、错误内联 + 关键错误横幅、降级态三角标识。
- 错误文案纪律：无"Oops"、主动语态、每条给出"用户接下来该做什么"。

## 15. 打包 / 发布 / CI

- 打包：PyInstaller 6.x **onedir**（multiprocessing worker 决定）；两个 spec：`packaging/livetranslate.spec`（主应用，**只含 base 依赖**——引擎依赖运行时由内嵌 uv 管理，ADR-007/SelfServe）、`server.spec`（远程 ASR 服务；sidecar.spec 已删）。**Windows 一键打包**：`pwsh -File scripts/package_windows.ps1`（sync → 变体 requirements 生成（`build_runtime_variants.py`，随 spec datas 打进包，运行时引擎安装读它）→ 主应用 spec → 捆绑 `tools\uv.exe`（优先复制本机 uv，回退 pinned 下载）+ `tools\python`（uv 声明的 CPython 3.12，运行期零 Python 发现）→ Inno `installer.iss`（iscc 自动定位/安装，winget 优先）→ 冻结 `--smoke` → 产物 sha256；`-SetupOnly` 快路径只出安装器）。**引擎一律运行时 on-demand（安装版单一形态）**：装完打开由 `core/uv_runner.install_variant` 按硬件/联网下载进 `data\engines`，无 preload 离线引擎组件（`build_preload.py` 已删）。安装布局：`{app}\app`（onedir 主程序）+ `{app}\data`（全部数据，SelfServe P0-A4）+ `{app}\tools\{uv.exe, python\}`。体积基线（2026-08-18 实测，on-demand 无引擎态）：setup.exe 84MB。`installer.iss` 纪律：**UTF-8 带 BOM**（iscc 对无 BOM 文件按 ANSI 读，非 ASCII 字节会错位解析）、`[Code]` 段是 PascalScript（`;` 不是注释，用 `//`）；**无 `[Components]` 段**（引擎 on-demand，不再有离线引擎组件）。
- `.github/workflows/`：
  - `ci.yml`：push/PR 触发。single **windows-latest** 腿：lockfile 检查 + ruff + `uv sync`（CPU torch 变体）+ pytest。`smoke-cpu` 是 workflow_dispatch 手动的全环境安装冒烟。
  - `release.yml`：tag `v*` 或手动触发。single **windows-latest** 腿 → base 依赖 sync → **变体 requirements 生成（共享步骤）** → 调 `package_windows.ps1`（onedir + Inno）→ 冻结 `--smoke` → SHA256SUMS → `softprops/action-gh-release` 发布 setup.exe + sha256 到 GitHub Release（App 的「检查更新」读取它）。
  - `release-please.yml`：release-please 驱动版本 PR/CHANGELOG。
- Secrets（发布前需管理员配齐，见 `docs/release.md`）：`WINDOWS_CERT_PFX`(+密码)。（`UPDATE_ED25519_PRIVATE_KEY` 已随 Ed25519 更新器移除；Apple 签名/notary 相关已随 macOS 发布删除。）无 Secrets 时产物为未签名（CI 冒烟照跑）。
- 每次发布按 `docs/release.md` 检查单人工核验（含签名验证、坏包回滚演练、双语文案抽查）。

## 16. 文档体系

- mkdocs-material 站点（`mkdocs.yml`；GitHub Pages 部署工作流待加，当前按 GitHub 渲染阅读）。导航：用户指南（quickstart/translation/subtitles-obs/hotkeys-and-tray）→ 平台指南（windows）→ faq → privacy → 开发者（architecture/quality/engine-packs/updater）→ release → 验收清单（g6-user-test / g7-release）。
- 深读顺序（新接手开发者）：`docs/development/architecture.md` → `quality.md` → `engine-packs.md` → `updater.md` → `docs/release.md` → `docs/development/licenses.md`。
- 验收清单（`docs/checklists/`）：g6-user-test / g7-release（**「记录」节目前都为空 = 全部待执行**，执行后归档记录；g3-macos / g4-linux 已按 Windows-only 决策删除）。
- 双语 README（中文为主）、CONTRIBUTING.md、docs/development/重做执行计划.md（含 §3 产品规格 / §4 技术规格 / §6 阶段计划 / §7 验收 / §8 风险 R1–R10）、docs/development/完全重做分析报告.md（背景与 D1–D13 决策理由）、docs/development/ARCHITECTURE_PLAN.md（上一轮目录重构史）。

## 17. 常见陷阱与关键约定（hard-won facts）

- **Qt 样式表（QSS）不支持 CSS `border` 三角形技巧**（`width:0` + 透明边框 + 实色边会渲染为实心矩形），箭头类图标必须预生成 PNG 资产（2x 渲染保证 HiDPI），经 `apply_app_theme` 以绝对路径注入 QSS `image`（见 `generate_icons.py::render_spin_arrow`）——不要试图用 QSS 画箭头。
- **QSS 缺 `:disabled` 规则时禁用控件"看起来仍可用"**：QComboBox/QSpinBox/QLineEdit 等禁用态默认背景边框几乎不变灰（仅文字微调），需为 dark/light 两套主题显式补齐 `:disabled`；且禁用控件默认不弹 tooltip——需 `WA_AlwaysShowToolTips` 让不可调参数（如识别页静音时长/识别间隔）能悬浮提示原因，模式切换/勾选时动态清除。
- **Windows 上 torch 必须在 PyQt6 之前 import**（c10.dll 冲突，pytorch#166628），且该约束只在 `__main__.py` 里做、按 `sys.platform` 门控；torch 在 GUI 层永远按可选处理（base 安装没有它）。
- 引擎 extras 在运行时可能缺失：**GUI 永不硬 import** torch/funasr/faster_whisper；worker 加载失败给用户可见"安装引擎"消息。
- multiprocessing 用 **spawn** 上下文（`ASRClient`）+ 打包入口 `freeze_support()`（**必须在 `__main__.py` 顶部、任何应用导入之前**——否则冻结版 worker 子进程重跑整个应用，撞单实例门 exit 0，客户端只见 ASRWorkerExited 而非真实引擎错误；实测证据：冒烟日志出现两次 `LiveTranslate starting`）；worker 是唯一允许加载引擎的进程。
- 冻结产物必须带 `tools\uv.exe` + `tools\python`（`core/uv_runner.uv_binary()`/`bundled_python()` 在 `<安装根>\tools\` 找）：`package_windows.ps1` / `installer.iss` / `release.yml` 三处必须一致；`tools\python` 是 uv 声明的 CPython 3.12（复制自 uv-managed 真实版本目录，**不是别名 junction**），运行期永远不发现/下载用户机 Python（448 类问题机制性消除，学 hermes-agent 的自托管 uv 模式）。
- 冻结版运行时引擎安装的内嵌 uv：缓存经 `UV_CACHE_DIR` 钉在安装目录 `data\uv-cache`（`core/uv_runner._uv_cache_env()`，**仅冻结态注入**）——安装版不在用户 profile 留 uv 缓存残留；开发版不注入、跟随 uv 默认或用户显式 `UV_CACHE_DIR`。
- `installer.iss` 必须 **UTF-8 带 BOM**（无 BOM 时 iscc 按 ANSI 读，非 ASCII 字节可能吞行导致 `[Code]` 段报 `'BEGIN' expected`）；`[Code]` 段是 PascalScript，`;` 不是注释（用 `//` 或 `{}`）；两级组件路径必须显式声明父组件。
- 依赖 pin 的测试守护：base 出现 torch 字面量即红；torch/torchaudio 必须成对；pyaudiowpatch 必须带 win32 标记。
- `src/livetranslate/asr/vendor/funasr_nano` 是 vendored 第三方代码：ruff/mypy 均排除，不要修改、不要给它写依赖。
- `__init__.py` 保持空、仓库根无 .py；E402 豁免经 `pyproject.toml` 的 `per-file-ignores` 仅放行 `__main__.py` 与 `modeling/manager.py`（src 无内联 `# noqa: E402`）——新增豁免要三思。
- settings 写入必须走 `core/settings.py` 的原子写（tmp + replace）；新增设置键要考虑旧值兼容（读取处给默认值）。
- 设置里 hub=ms（ModelScope）/hf（HuggingFace）双源下载；下载走 `modeling.manager._proxy_env` 代理上下文（system/none/URL 三态，经 *_PROXY 环境变量覆盖 torch.hub 与 httpx 版 hub_downloader）。
- 队列满丢弃最旧段是刻意行为（实时性优先），日志会告警；改动吞吐相关逻辑先看 `pipeline.py` 的 `_enqueue_asr`。
- `uv run pytest tests/` 需从仓库根跑（pyproject 里 `pythonpath = ["src"]`）。
- 引擎真实模型对拍测试（`test_sensevoice_onnx_parity.py`，标记 engine）在缺模型/示例音频时自跳过，本机全量验证需先跑 `scripts/export_sensevoice_onnx.py`。
- **引擎切换现在真复位 Pipeline 的 interim 状态**：`app.py` 旧 `_switch_asr_engine` 曾设 `self._interim_*` 为 app 实例属性（从未被读——真 interim 状态在 `Pipeline`），为死 no-op。现改为 `Pipeline.reset_interim()`（`core/pipeline.py`，复位 `_interim_active`/`_interim_pending`/`_last_interim_samples`/`_last_interim_check_time`/`_interim_committed_tail` + `_vad.reset()`）。
- **app.py 行数债（记录在案）**：M-COMPOSE 后 `app.py` 约 **826 行**——目标 <~800 为**软上限**，超出部分即 memory 块的 collaborator 快照读（`_memory_collab_snapshot` 读 worker pid/VAD buffer/overlay msgs/计数器/GPU）按契约留在组合根，未牺牲行为。`core/pipeline.py` 未拆类（`test_pipeline.py` 原样绿）。

## 18. 语言与风格

- 与用户交流用**中文**；代码注释仅在关键处用英文；文档**中文为主**（README 双语但中文优先）。
- 提交信息英文（Conventional Commits，无 Co-Authored-By）；计划执行记录、验收清单记录用中文。
