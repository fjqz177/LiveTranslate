# LiveTranslate 首次启动 → 使用 完整流程

> 面向**安装版（frozen setup.exe）首次打开**的真实分支流程。
> 开发版（`uv run livetranslate`）差异：无「引擎运行时装」概念，引擎依赖靠 `uv sync` 手动装（识别页「一键安装」走 `uv sync`）；冻结版走内嵌 uv 装运行时变体。
> 流程原则（2026-09-01 用户决策：**less is more / KISS**）：**首次启动不强制任何东西**——没有首启向导、没有缺模型下载门、没有引擎完整性门。打开即进主界面；一切环境补全（模型下载、引擎安装、hub/镜像/代理下载源）都在**设置 → 识别页**按需进行，overlay 空态引导负责路由。
> 分支与代码同步：`app.py::main()`、`ui/panel/tabs/vad_tab.py`、`ui/panel/tabs/vad_engine.py`、`ui/dependency_dialog.py`、`core/engine_runtime.py`、`core/uv_runner.py`、`ui/app_shell.py`。

```mermaid
flowchart TD
    START(["用户启动 livetranslate.exe<br/>__main__.py → app.main"]) --> BOOT

    subgraph BOOT["① 启动初始化"]
        direction TB
        INIT["setup_logging + engine_runtime.recover()<br/>引擎区崩溃恢复: meta.state==installing?<br/>→ 删 .staging-* + state=idle"]
        INIT --> CFG["load_config + load_user_settings<br/>+ migrate_funasr_settings<br/>+ 应用 ui_lang / 主题"]
        CFG --> APPS["QApplication + Segoe UI 字体<br/>+ 应用图标 + 主题 apply_app_theme"]
    end

    APPS --> SI{"② 单实例门<br/>acquire_single_instance"}

    SI -->|"已经是主实例 is_primary"| CFG2
    SI -->|"非主实例<br/>已有实例在跑"| SI_NOWAKE{"唤醒通道正常?"}
    SI_NOWAKE -->|"WAKE_FAILED 无法唤醒"| WARN["QMessageBox.warning<br/>单实例被占用，无法唤醒"] --> EXIT0
    SI_NOWAKE -->|"唤醒成功"| EXIT0
    EXIT0(["sys.exit(0) 退出"]) 

    subgraph CFG2["③ 直接进主界面（无任何首启门）"]
        direction TB
        M1["创建 LogWindow + 日志 handler"]
        M1 --> M2["detect_accelerator → recommend_engine<br/>CUDA→faster-whisper 否则 sensevoice-onnx<br/>→ 面板识别页默认下拉"]
        M2 --> M3["ControlPanel(7 页) + SubtitleOverlay<br/>+ SubtitleWindow + LiveTranslateApp"]
        M3 --> M4["恢复 overlay 位置/尺寸<br/>start_hidden 为真则不显示 overlay"]
        M4 --> M5["deferred_init(100ms)<br/>apply_settings + 填充 overlay 模型/语言/样式"]
        M5 --> M6["build_tray_shell + tray.show()<br/>托盘菜单/热键/跨窗口联动 + 空态引导"]
    end

    CFG2 --> A7["on_start(500ms)<br/>live_trans.start() = audio.start + pipeline.start()"]

    A7 --> RUN["进入运行态<br/>采集线程 + ASR worker 子进程后台加载引擎<br/>主事件循环 app.exec()"]

    RUN --> ASRFAIL{"ASR worker 加载引擎"}
    ASRFAIL -->|"引擎依赖/模型缺失"| OVERLAY_ERR["overlay 空态引导 + 横幅提示<br/>非模态；识别页可一键装引擎/下载模型"]
    ASRFAIL -->|"引擎正常"| WORK["开始实时识别+翻译+悬浮字幕"]
```

## 关键事实（与代码一一对应）

- **首启无任何强制门**：`app.py::main()` 不再有 `FirstRunWizard` / 缺模型 `ModelDownloadDialog` / 引擎完整性门 `EngineBootstrapDialog`。`load_user_settings()` 首启返回 `None`，由 `ControlPanel.__init__` 的 `_current_settings` 默认值兜底（`recommend_engine()` 决定默认引擎、`recommend_device` 决定 cpu/cuda、hub 默认 ms、VAD 默认 silero）。settings.json 在用户首次改动时才写出。
- **环境补全全部按需在『设置 → 识别页』**：
  - 引擎安装：识别页「一键安装」→ frozen 打开 `EngineBootstrapDialog`（`ui/dependency_dialog.py`，内嵌 uv 装运行时变体 + **可滚动输出面板** + 取消中止）；dev 走 `uv sync --extra`。
  - 模型下载：识别页 whisper 模型下载按钮 / 切引擎时 `_switch_asr_engine` 弹 `ModelDownloadDialog`（带进度列表）。
  - 下载源：识别页「下载源（高级）」折叠组（hub ms/hf + pypi 镜像 + torch 镜像 + 下载代理），写 `engine_runtime.mirror`/`torch_mirror` 与 `download_proxy`。
- **overlay 空态引导负责路由**：识别引擎未就绪 → 引导「去补齐」→ `_on_guide_activated("engine")` 打开设置面板并 `panel._nav.setCurrentRow(2)` 跳到识别页；翻译未配置 → 引导打开面板。
- **`_switch_asr_engine` 是唯一的模型下载按需入口**：切到未缓存引擎时 `get_missing_models` → `ModelDownloadDialog(proxy=plan.download_proxy, hub=plan.hub)`；sensevoice-onnx / remote-whisper 无自动下载分支，靠 `engine_status` 诚实提示 `needs-model`。
- **依赖先于模型下载（次序规则，2026-09-01 用户反馈）**：`build_worker_config` 计算 `runtime_missing`（frozen + venv-backed 引擎 + 无已装变体）。`_switch_asr_engine` 在此条件**不下载模型、不切换**，而是先 `exec()` `EngineBootstrapDialog` 装运行时变体，装好再复算（`runtime_missing` 变 False）→ 才进入模型下载 + 切换；取消则回退、由识别页引导。识别页 whisper 下载按钮（`_download_whisper`）同样门控：whisper 运行时未装 → 提示 `engine_runtime_needed`，先装引擎再下模型。**修复首启"先下模型、后说没装依赖"的次序错误。**
- **引擎安装失败可重试**：`EngineBootstrapDialog` 失败态显示「重试」（同一 `install_variant`）；`uv_runner` 任何一步失败都会 `abort_install` 回滚引擎区，保证可重入。
- **取消安装不孤立引擎区**：`reject()` 置 `_cancelled` 并调 `engine_runtime.abort_install(variant)`，`recover()` 启动时兜底清理 `state==installing` 的残留 staging。

## 待真机验收（未实测项目，须标注）

- **cu126 驱动下限 ≥560**（`systeminfo.py:59` `_DRIVER_FLOORS`）是代码硬编码值，作者自注"P1 验收时按真机重校准"，其是否匹配 PyTorch 兼容表待验证。
- **识别页「一键安装」经 `EngineBootstrapDialog` 的输出面板在真机上的滚动/布局**待验证（QPlainTextEdit 追加 uv 阶段进度）。
- **sensevoice-onnx / remote-whisper 无自动下载分支**：`ModelDownloadDialog._download_worker` 对这两类缺模型项静默跳过，待真机确认 sensevoice-onnx 依赖 onnx 导出脚本而非对话框下载。
