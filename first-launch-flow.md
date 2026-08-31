# LiveTranslate 首次启动 → 配置完成 完整流程

> 面向**安装版（frozen setup.exe）首次打开**的真实分支流程。
> 开发版（`uv run livetranslate`）差异：引擎完整性门永不弹出（`_runtime_gate_variant` 在非 frozen 下恒返回 `None`），引擎依赖靠 `uv sync` 手动装。
> 分支与代码同步：`app.py::main()`、`ui/wizard.py`、`ui/dialogs.py`、`ui/dependency_dialog.py`、`core/engine_runtime.py`、`core/uv_runner.py`、`modeling/manager.py`、`ui/app_shell.py`。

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

    SI -->|"已经是主实例 is_primary"| WIZ
    SI -->|"非主实例<br/>已有实例在跑"| SI_NOWAKE{"唤醒通道正常?"}
    SI_NOWAKE -->|"WAKE_FAILED 无法唤醒"| WARN["QMessageBox.warning<br/>单实例被占用，无法唤醒"] --> EXIT0
    SI_NOWAKE -->|"唤醒成功"| EXIT0
    EXIT0(["sys.exit(0) 退出"]) 

    WIZ{"③ 首启向导门<br/>settings.json 不存在 且 非 smoke"}

    WIZ -->|"否: settings.json 已存在<br/>= 二次启动"| MISS
    WIZ -->|"是: 首次启动"| WIZARD

    subgraph WIZARD["FirstRunWizard 首启向导"]
        direction TB
        WIZARD_ENTRY(["打开向导"]) --> W1["页1 语言<br/>源语言 auto/具体 + 目标语言<br/>默认 target = zh 或 en(依 UI 语言)"]
        W1 -->|"点 Next"| W2["页2 翻译 API<br/>provider(DeepSeek/Qwen/OpenAI/Ollama/自定义)<br/>api_base + api_key + model"]
        W2 -->|"高级组折叠<br/>hub(ms/hf) + proxy(none/system/custom)"| W2
        W2 --> TEST{"点'测试连接'?"}
        TEST -->|"是 base+model 都填<br/>后台线程探测"| TRES>探测结果<br/>成功=绿 / 失败=红<br/>仅提示，不影响保存]
        TRES --> W2
        TEST -->|"否"| W2
        W2 -->|"点 Finish<br/>_accept_configured"| CFG_OK{"api_base 且 model 均非空?"}
        CFG_OK -->|"是"| SAVE_DONE["translation={name,api_base,api_key,model}<br/>skipped=False"] --> WIZ_ACCEPT["Accept 通过"]
        CFG_OK -->|"否<br/>留空直接完成"| SAVE_EMPTY["translation=None<br/>skipped=False"] --> WIZ_ACCEPT
        W1 -->|"点 Skip / 页2 点 Skip"| SKIP{实现走 _accept_skipped}
        SKIP --> WIZ_SKIP["skipped=True, translation=None"] --> WIZ_ACCEPT
        WIZ_ACCEPT --> WIZ_EXIT["save_first_run() 单一写入<br/>asr_engine=funasr 恒写死 / funasr_model=sensevoice-small<br/>vad_mode=silero 等 + hub/proxy + asr_language/target_language<br/>+ translation 存在 → models[0], active_model=0"]
        WIZARD_X["用户点窗口 X"] -->|"Rejected"| WIZ_REJ(["sys.exit(0) 退出"])
    end

    WIZARD -->|"save_first_run 后<br/>重新 load_user_settings"| MISS

    MISS{"④ 缺模型门<br/>get_missing_models(当前引擎,...)<br/>silero-vad 未缓存必缺 + 当前 ASR 模型"}

    MISS -->|"无缺失 或 smoke"| ENG
    MISS -->|"有缺失 且 非 smoke"| DLGBOX

    subgraph DLGBOX["ModelDownloadDialog 缺模型下载"]
        direction TB
        DLG_ENTRY(["打开下载对话框<br/>自动开始 -> 后台线程遍历 missing"]) --> DLG_WORK{"按模型类型分发"}
        DLG_WORK -->|"silero-vad"| D_SILERO["download_silero(proxy)<br/>pip 包缺失→torch.hub 拉取<br/>SSL 校验失败需 LIVETRANSLATE_RELAX_SSL=1"]
        DLG_WORK -->|"funasr:*, sensevoice,<br/>nano, anime-whisper"| D_ASR["download_asr(...)"]
        DLG_WORK -->|"whisper-*"| D_WHIS["download_asr('whisper', size)"]
        D_SILERO --> DLG_DONE{"线程结束 check_done"}
        D_ASR --> DLG_DONE
        D_WHIS --> DLG_DONE
        DLG_DONE -->|"无错误: 发现下载完成<br/>500ms 后 accept()"| DLG_OK["Accept 通过"]
        DLG_DONE -->|"有错误: 显示失败 + 关闭按钮"| DLG_RETRY["用户点关闭 → reject"]
        DLG_WORK -->|"下载中途用户关窗 X"| DLG_RETRY
    end

    DLGBOX -->|"Accept(下载成功)"| ENG
    DLGBOX -->|"Reject(失败/用户关闭)"| EXIT_DLGLRU(["sys.exit(0) 退出"])

    ENG{"⑤ 引擎完整性门<br/>_runtime_gate_variant(saved) 非空?"}

    ENG -->|"None<br/>= 开发版 / 引擎非 venv-backed<br/>(sensevoice-onnx, remote) / 变体已装 active"| ASSEMBLE
    ENG -->|"非 None<br/>(冻结版 + venv-backed 引擎<br/>+ 无已装变体)"| GATEBOX

    subgraph GATEBOX["EngineBootstrapDialog 引擎完整性门 (仅冻结版)"]
        direction TB
        GATE_ENTRY(["打开完整性门<br/>变体下拉默认 = detect_variant() 推荐值(cpu/cu126)<br/>QTimer 100ms 自动开始安装<br/>首次尝试后下拉锁定，不可再改选(代码如此)"]) --> GATE_USR{"用户是否在对话框内"}
        GATE_USR -->|"点 quit (reject)"| GATE_REJ(["sys.exit(0) 退出"])
        GATE_USR -->|"安装线程"| GATE_INSTALL["uv_runner.install_variant<br/>begin_install → uv venv → pip install → complete_install"]
        GATE_INSTALL -->|"成功: __done__"| GATE_OK["accept() 通过"]
        GATE_INSTALL -->|"失败: __failed__<br/>(uv missing/requirements 缺失/镜像错误/<br/>venv 失败/bundled python 缺失 均 abort 回滚)"| GATE_FAIL["显示错误 + 完整包提示<br/>+ 显示'重试'按钮"]
        GATE_FAIL -->|"用户点重试"| GATE_INSTALL
        GATE_FAIL -->|"用户点 quit"| GATE_REJ
    end

    GATEBOX -->|"Accept(安装成功)"| ASSEMBLE
    GATEBOX -->|"Reject(quit)"| EXIT_GATE(["sys.exit(0) 退出"])

    subgraph ASSEMBLE["⑥ 主界面装配（无模态门）"]
        direction TB
        A1["创建 LogWindow + 日志 handler"]
        A1 --> A2["detect_accelerator → recommend_engine<br/>CUDA→faster-whisper 否则 sensevoice-onnx<br/>→ 面板识别页默认下拉"]
        A2 --> A3["ControlPanel(7 页) + SubtitleOverlay<br/>+ SubtitleWindow + LiveTranslateApp"]
        A3 --> A4["恢复 overlay 位置/尺寸<br/>start_hidden 为真则不显示 overlay<br/>subwin_was_enabled 为真则显示字幕窗"]
        A4 --> A5["deferred_init(100ms)<br/>apply_settings + 填充 overlay 模型/语言/样式<br/>+ on_model_changed 应用翻译模型"]
        A5 --> A6["build_tray_shell + tray.show()<br/>托盘菜单/热键/跨窗口联动 + 空态引导"]
    end

    ASSEMBLE --> A7["on_start(500ms)<br/>live_trans.start() = audio.start + pipeline.start()"]

    A7 --> RUN["进入运行态<br/>采集线程 + ASR worker 子进程后台加载引擎<br/>主事件循环 app.exec()"]

    RUN --> ASRFAIL{"ASR worker 加载引擎"}
    ASRFAIL -->|"引擎依赖/模型缺失<br/>(配置完成后降级)"| OVERLAY_ERR["overlay 显示'安装引擎/可用化'提示<br/>非模态，仅横幅；识别页可一键安装"]
    ASRFAIL -->|"引擎正常"| WORK["开始实时识别+翻译+悬浮字幕"]
```

## 关键事实（与代码一一对应）

- **三个"硬门"是串联的**：首启向导 → 缺模型下载 → 引擎完整性门。任何一个被输入框拒绝（点 X / 关闭 / quit）都 `sys.exit(0)` 直接退出，进不了主界面。这是"install-then-continue"的刻意设计。
- **`save_first_run()` 恒写死 `asr_engine="funasr"`**：首启后默认引擎是 FunASR（venv-backed），因此冻结安装版首启几乎必然触发引擎完整性门（除非变体已装）。`asr_language/target_language` 来自向导第 1 页；`hub/download_proxy` 来自高级折叠组；只有翻译配置两栏都填才写入 `models[0]`。
- **引擎完整性门只对冻结版生效**：`_runtime_gate_variant` 开头 `if not getattr(sys, "frozen", False): return None`。开发版（`uv run`）跳过整个门，靠 `uv sync --extra` 手动装引擎依赖。
- **缺模型检查按当前引擎判定**：首启 funasr → 缺 `Silero VAD` + `funasr:sensevoice-small`；若已切换 whisper 走 `whisper-medium` 等。silero-vad 未缓存**必然**进列表。
- **主界面装配后无任何模态门**：`on_start` 只是 `audio.start()+pipeline.start()`；引擎依赖/模型缺失在运行态以 overlay 横幅 + 识别页"安装引擎/一键安装"按钮提示，属配置完成后的增强，不再阻塞。
- **引擎安装失败可重试**：`EngineBootstrapDialog` 失败态显示"重试"按钮（调用同一 `install_variant`），`uv_runner` 任何一步失败都会 `abort_install` 回滚引擎区，保证可重入。
- **下载失败可重试（人工）**：`ModelDownloadDialog` 失败态显示"关闭"按钮，用户关闭即退出；重试即关闭后重新启动应用，走同一缺模型检查。
- **缺模型对话框的下载分发**：silero-vad / `funasr:*` / `whisper-*` / sensevoice / funasr-nano / anime-whisper 走 `download_asr`；但 **`sensevoice-onnx`、`remote-whisper` 的缺模型项不会被对话框下载**（`_download_worker` 无匹配分支，静默跳过）——它们的模型可用性靠 `engine_status` 的 `needs-model` 诚实提示，不走自动下载。
- **引擎门安装的失败回滚**：`uv_runner.install_variant` 中多数失败（uv venv / pip install / bundled-python 缺失 / requirements 缺失）都会先 `er.abort_install` 清掉 `.staging-*` 再抛错，保证可重入；**唯一例外是 uv 本身缺失**——它在 `begin_install` 之前就抛错，此时尚无 staging 可回滚。

## 待真机验收（未实测项目，须标注）

- **cu126 驱动下限 ≥560**（`systeminfo.py:59` `_DRIVER_FLOORS`）是代码硬编码值，作者自注"P1 验收时按真机重校准"，其是否匹配 PyTorch 兼容表待验证。
- **引擎门对话框的改选窗口仅 100ms**：`QTimer.singleShot(100, _start_install)` 自动开始安装，且首次尝试后 `_variant_combo.setEnabled(False)` 永久锁定——"可切换变体"实际几乎不可操作，是否为有意设计待产品确认。
- **退出的安装线程不优雅取消**：`EngineBootstrapDialog` 点 Quit 后 daemon 安装线程仍会继续运行，靠进程退出强杀；非优雅取消。
- **sensevoice-onnx / remote-whisper 无自动下载分支**：`ModelDownloadDialog._download_worker` 对这两类缺模型项静默跳过，需真机确认 sensevoice-onnx 依赖 onnx 导出脚本而非对话框下载。
- **下载中途关窗后台线程不中断**：`closeEvent` 只停轮询 timer 不 join/kill daemon 线程，对话框关闭后下载可能继续到进程结束。
