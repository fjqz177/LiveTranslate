# LiveTranslate 架构加固与收敛 — 实施方案

> **For agentic workers:** 执行本方案时请用 `superpowers:subagent-driven-development`（推荐）或 `superpowers:executing-plans` 逐任务实现。每个里程碑在开工前按 §9 把它展开为 TDD 子步骤（红 → 绿 → 重构 → 全量门禁 → 提交+同步文档）。步骤用 `- [ ]` 复选框。
>
> 本方案是**审核结论 → 可执行蓝图**的产物：不修改任何代码/文档，仅作为将来执行与评审的权威依据。

**Goal:** 正向塑形 LiveTranslate 的后续多 agent 开发——(a) 修复审计确认的真实缺陷：CPU 推荐引擎 sensevoice-onnx 在 GUI 不可达且被别名到 torch FunASR、funasr-nano 是"幻影"引擎条目、dev 工具链泄漏进用户引擎 venv、macOS/zip-integrity/portable-update 死路径、违反 immutability 约定的设置边界、三个超限 UI god-file；(b) 给每个修复外挂一条**放进 `uv run livetranslate-pr` 门禁内的回归守卫**，让复发从"不太可能"变成"结构上不可能"；(c) 强化且仅保留那一个权威门禁（不新增第二个手搓门禁）；(d) 重新同步 CLAUDE.md/文档，避免误导未来 agent；(e) 让每个里程碑在 `rewrite` 上独立可绿、可发布。

**Architecture:** 一个权威引擎表 + 自愈防线 + 薄组合根，全部收敛到单一质量门。(1) `asr/registry.py` 成为引擎矩阵的唯一真相源（`EngineSpec` 强制 `engine_type` 字段），消灭 registry-id / worker 工厂键 / 持久化值 / 下拉索引四路手动同步。(2) 每类漂移配一条门禁内 pytest（引擎矩阵一致性 / runtime requirements 无 dev 泄漏 / 文档漂移），合并为单条而非多条。(3) 引擎永远藏在 contract 后面（GUI 只读 registry 元数据 + `engine_status()`，引擎文件 import 只留在 worker），门禁保持权威。(4) 诚实交付声明：engine-venv 修到 `--no-dev`、base 闭包保留为文档化冗余；签名默认"未签名"；SenseVoice-ONNX 运行时下载缺口明确不声称已修。(5) 薄组合根且克制动刀：只抽纯可测部分到 Qt 合法的 `ui/app_services/`；无单测的 `_switch_asr_engine` 模态与 `pipeline.py` 并发编排**不拆**，显式记为债。

**Tech Stack:** Python 3.12 + PyQt6 + uv workspace + PyInstaller onedir；门禁 = `uv run livetranslate-pr`（lock → ruff → format → mypy → pytest）；守卫 = 零三方依赖的 AST/grep pytest（仿 `tests/test_architecture.py`）。

**Spec:** 本方案实现"审核 + 深挖"结论；依据：
- 8 维架构审核报告（分层红线 / 结构健康 / 核心层 / 音频与ASR / 平台Windows收敛 / UI层 / 组合根 / 打包与CI），51 条发现、28 条通过对抗验证、32 处文档漂移。
- 7 轨深挖设计（引擎矩阵一致性 / 引擎venv依赖切分 / app与pipeline拆解 / UI拆god-file / Windows收敛与死代码 / 设置边界 / 流程CI加固）+ 2 轮交叉排雷。
- 权威进度真值表：`docs/development/重做执行计划.md` §0（本方案每次里程碑提交后必须同步它）。

---

## Global Constraints（每个任务的隐含前提，逐条必须满足）

- 仓库根无任何 `.py` 模块；新模块只进 `src/livetranslate/`。
- `__main__.py` import 顺序不动：`apply_cache_env()` 必须在 `import torch` 之前；`torch` 仅 win32 且可选（ImportError → None）；只有 `__main__.py` 可做 win32 门控的 torch import。
- 所有 `__init__.py` 保持**字节级为空**（`test_package_init_files_are_empty`）。新增 `ui/overlay/*`、`ui/app_services/*` 包的 `__init__.py` 必须为空。
- core / modeling / audio / asr **永不 import PyQt6**（`test_no_qt_below_the_ui_layer`；`QT_FORBIDDEN_PREFIXES = {core, modeling, audio, asr}`）。需要 QTimer/QMessageBox 的代码放 `ui/app_services/`（Qt 合法）——**不得**把 forbidden 前缀放宽到"所有非 ui"。
- 无向上 import：core 不 import ui/audio/asr；modeling 不 import ui/audio/asr；audio 不 import ui/asr/modeling；asr 不 import ui（rule 5）。
- platform 不得 import ui 或 asr.engines（仅 `platform/window.py` 可 import Qt）；`asr/engines/*` 只依赖 protocol/i18n/paths/modeling/vendor（应把 `asr.fbank` 加入允许清单）。
- 只 `asr/*` 可 import `asr.engines`；GUI 进程永不加载引擎后端（rule 7/8）。引擎文件 import 只留在 worker `_load_*` / `_ENGINE_FACTORIES`；矩阵守卫**只检视** `_ENGINE_FACTORIES`，绝不 import `asr.engines`。
- `livetranslate.app`（组合根）只被 `__main__.py` import（`test_composition_root_is_not_imported_by_the_package`）；任何抽取出的服务**不得** import `livetranslate.app`。
- 无 `importlib.import_module`、无 `sys.path.insert` 外溢 asr（架构盲点守卫）。
- base 保持 torch-free：torch/torchaudio 只在 engine-funasr/engine-cuda；`tests/test_requirements.py` 守护 torch↔torchaudio 成对、pyaudiowpatch win32 标记、engine-sensevoice-onnx == []。**永不把 torch 移进 base；永不删除空的 engine-sensevoice-onnx 组。**
- Windows-only：src/ 里仅剩的 `sys.platform` 守卫应是 `__main__.py` 的 torch 门控 import；不引入新的平台分发。残留 darwin/wayland 引用（diag_wayland、GNOME no-tray、hotkeys docstring）**标记但不声称已移除**。
- 单一权威质量门 = `uv run livetranslate-pr`。所有新守卫都是这条门内的 pytest；**永不新增第二个手搓门禁脚本**。
- Conventional Commits、无 Co-Authored-By；分支纪律（rewrite 唯一开发线、main 冻结、禁 force-push）；每个里程碑提交必须同步 CLAUDE.md 模块/引擎地图 + `docs/development/重做执行计划.md` §0。
- 设置写入必须走 `core/settings.py` 原子写（tmp+replace）；新 `engine_type` 必须让存量持久化值（`whisper`/`funasr`/`anime-whisper`/`remote-whisper`）经 `engine_id_for_type` 精确还原。
- 引擎一律运行时 on-demand 单一形态：引擎 venv 只归 worker（`engine_runtime.variant_site_packages`、`worker.py` sys.path 注入不变）；`livetranslate.spec` 继续排除引擎链；不复活 preload 离线组件。

---

## 0. 背景与依据（一句话版）

一次 8 维架构审核 + 7 轨深挖确认：**架构骨架是真的硬**（9 条红线被命名 AST 测试强制、core/pipeline 靠 Protocol 注入保纯、GUI/worker 边界干净、torch-free 声学栈真实），但累积了**集中在一处的收敛债**。最严重的是**功能错配**：推荐给 CPU 用户的 base-only 引擎 `sensevoice-onnx` 在 GUI 里不可选，且被 `app.py:940` 别名到 torch FunASR——这挫败了 P0-A3 设计，也把 CLAUDE.md §11 变成不实陈述。**这不是架构搭错了，而是最后一刀没切干净。**

---

## 1. 主导战略

| 支点 | 内容 |
|---|---|
| **一个权威引擎表** | `asr/registry.py` 的 `EngineSpec` 增加**必填** `engine_type`（= worker `_ENGINE_FACTORIES` 键 = 持久化的 `settings['asr_engine']` = 发往 worker 的 `worker_config['engine_type']`），消灭 4 路手动同步。`GUI_ENGINE_ORDER` 与逆向助手 `engine_type_for_engine`/`engine_id_for_type` 从该表派生；删掉 `app.py` 的 `_UI_ENGINE_ALIAS` 与 `vad_tab` 里三组硬编码并行数组。 |
| **自愈防线** | 每类漂移一条门禁内 pytest：`test_engine_matrix.py`（引擎表幂等：推荐可达、engine_type 正规化往返、worker_ready 精确、extras/probe/pyproject 闭包、sensevoice-onnx torch-free）；`test_runtime_requirements.py`（引擎 venv 无 dev 泄漏）；`test_docs_drift.py`（CLAUDE.md 模块存在、无已删模块 import、无 cu128/mlx 存活 token）——合并为一条 drift 守卫，非两条。 |
| **引擎藏在 contract 后** | GUI/vad_tab 只读 registry 元数据 + `engine_status()`；引擎文件 import 只留在 worker。Windows-only 收敛删除死 `asr/integrity.py`；真启动门 = `app._runtime_gate_variant` + `EngineBootstrapDialog`（变体）与 `get_missing_models` + `ModelDownloadDialog`（模型）。`VENV_BACKED_ENGINES` 收敛到 `core/engine_runtime.py` 唯一常量。 |
| **诚实交付声明** | 引擎 venv 修到 `--no-dev`（**不**用风险更高的 `uv pip compile`），保留 base+GUI 闭包（openai/pyqt6/pydantic）为文档化无害冗余——M2 缺陷范围只到 dev 工具链。签名默认**未签名**（`-Sign` 优先路径延后不建）。SenseVoice-ONNX 下载缺口**明确不声称已修**——切换被 `sensevoice_onnx_model_present()` 门控，缺模型时给"导出/社区指引"，等 D13 出真 pin-sha256 源。 |
| **薄组合根，克制动刀** | 只把纯、可测的件抽到 Qt 合法 `ui/app_services/`（`worker_config` + `settings_applier`）；无单测的 217 行模态 `_switch_asr_engine` 留在 app.py（或只外泄其 ready-detection/cache 谓词）。`pipeline.py` 的并发/纯文本类**不拆**（锁定 `test_pipeline.py` 优先）。app.py 落到近 800 作为记录在案的债（上限是软的）。 |

---

## 2. 自愈防线（回归守卫，全部放进门禁）

每条守卫都是放进 `uv run livetranslate-pr` 的**纯 pytest**（零三方依赖，仿 `test_architecture.py`），不新增手搓检查。

| 守卫 | 锁什么 | 精确断言 |
|---|---|---|
| `tests/asr/test_engine_matrix.py` | 锁 M1（引擎漂移） | `recommend_engine` 结果能映射到 GUI 可选引擎 → 解析到 worker 工厂；`engine_type` 经 `normalize` 往返一致；`worker_ready` 恰等于"type in `_ENGINE_FACTORIES` or type=='remote-whisper'"；extras/probe/pyproject 闭包一致且 `engine-sensevoice-onnx==[]` 且 base 持有 onnxruntime/sentencepiece/numpy；所有 win32 引擎可选；sensevoice-onnx 走 torch-free 并被 `sensevoice_onnx_model_present()` 门控。**纯 import，无 Qt。** |
| `tests/test_runtime_requirements.py` | 锁 M2（dev 泄漏） | 解析 `runtime/requirements/*.txt` 顶层 pin 包名，断言**非** `DEV_DENY = {mypy, ruff, pytest, pytest-qt, pre-commit, pyinstaller, pyinstaller-hooks-contrib, pillow, silero-vad, onnx, black, flake8, coverage}`；每个 `==` pin 后有 `--hash=sha256:` 续行（可复现）；文件非空、无 `^\s*-e\s`；变体名 == `uv_runner.VARIANTS` == `build_runtime_variants.VARIANTS`。**不**拒 numpy/onnxruntime/sentencepiece/httpx/transformers 等合法引擎闭包（`BASE_GUI_DENY` 方案被弃）。 |
| `tests/test_docs_drift.py` | 锁文档漂移（合并成一条） | 解析 CLAUDE.md §8 模块条目，断言每个 `src/livetranslate/<module>.py`/包存在；扫 src（排除 vendor）+ pyproject 断言无 `cu128`、无 mlx-whisper/whisper-cpp/engine-mlx/engine-whispercpp 存活引用；断言无 import 指向已删模块（permission_registry、asr.integrity、permission_backends、package_macos/linux）。**范围**：不断言"任何地方无 sys.platform"（diag_wayland/GNOME no-tray/hotkeys docstring 有意保留）；helper 单测，防 regex/AST 盲点静默。 |
| `release.yml` drift 门 | 锁 M2 再生成 | 以同一 `--no-dev` export 再生成 `runtime/requirements` 后 `git diff --exit-code -- runtime/requirements`。**只放这一处**（任务会重解 uv.lock 有网络），绝不重复加进 `package_windows.ps1`。 |

---

## 3. 里程碑路线图（每段独立可绿、可发布）

依赖关系由各 `depends_on` 锁定。推荐执行序见 §7。

### 3.1 M-VENV — engine-venv 运行时依赖切分（dev 工具泄漏）

- **Objective:** 让 shipped 引擎 venv 只含引擎 extras + 其传递闭包，**不含**开发工具链。根因：`build_runtime_variants.py` 的 `uv export --extra engine-funasr --extra engine-whisper` 无 `--no-dev`，而 `default-groups=['dev']` 泄漏 mypy/ruff/pytest/pre-commit/pyinstaller/pillow/silero-vad/onnx 进 `runtime/requirements`（已在提交的 cpu.txt/cu126.txt 证实）。
- **Depends_on:** （无）
- **Tracks:** engine-venv dependency split；process/ci/gate-hardening
- **Concrete changes:**
  - `scripts/build_runtime_variants.py` — `uv export` 加 `--no-dev`（`--no-emit-project` 之后）。保留 `-e .` 泄漏守卫与"仅真解析失败才 soft-skip"。重写模块 docstring（1-16）声明边界：引擎 venv = 引擎 extras+闭包；dev 组剔除；base 闭包结构上保留但无害（worker 已继承 base）。
  - `runtime/requirements/cpu.txt` — 原子重生成（与 build 改动同 commit），确保 mypy/ruff/pytest/pre-commit/pyinstaller/pillow/silero-vad/onnx 消失。
  - `runtime/requirements/cu126.txt` — 同上重生成。
  - `.github/workflows/release.yml` — 加唯一 drift 门（步骤：以同一 `--no-dev` export 再生成 + `git diff --exit-code -- runtime/requirements`）。**只放 release.yml，不放 `package_windows.ps1`。**
  - `pyproject.toml` — 可选一行注释：变体 requirements 由 `--no-dev` 从 `[project.optional-dependencies]` 导出，故 extras 列表是唯一真相源。无结构改动（保留 `[tool.uv.sources] torch` / default-groups）。
- **Tests added:** `tests/test_runtime_requirements.py`（见 §2）。断言先红（现有 cpucu126 仍含 dev 工具），重生成后绿，**同一 commit 内完成，别让门禁留红**。
- **Gate:** `uv run livetranslate-pr` 绿。
- **Risk:** `--no-dev` 只剥 `[dependency-groups]`；`uv export` 结构上仍含 `[project.dependencies]`，故 PyQt6/openai/httpx/pydantic 留在引擎 venv——这是文档化的 M2 边界（dev 工具已除，base 闭包保留为无害冗余），**不要声称 base 闭包被移除**。lockfile/pyproject 变更不同步再生成会使 drift 门红——同 PR 内再生成。镜像切换须保持：`--index-url` 只给 pytorch 包，确保 `uv_runner.install_variant` 的镜像覆盖不被绕过。
- **Effort:** S-M
- **Doc sync:** `docs/development/dependency-distribution.md`（引擎 venv = extras+闭包；dev 组剔除；base 闭包保留为良性冗余）；`重做执行计划.md` §0 记录行。

### 3.2 M-SPLIT — UI god-file 机械抽取

- **Objective:** 把三个超限 UI god-file（overlay.py 1442、subtitle_window.py 944、vad_tab.py 821）抽成扁平兄弟模块 + 薄 re-export shim，**零公开符号变化**，使调用方（app.py/app_shell.py/panel.py/subtitle_settings.py/tests）零改动，并为引擎矩阵重构提供稳定基础。overlay/subtitle_window 保持 `.py` shim（**不是**包——rule 3 会剥空 `__init__.py`）；VadTab 用 plain-object mixin 重组。
- **Depends_on:** （无）
- **Tracks:** UI god-file splits (S7)
- **Concrete changes:**
  - `src/livetranslate/ui/overlay_message.py` — CREATE：`ChatMessage` + `_escape` verbatim；保留 QApplication/QColor/QFont/QGraphicsDropShadowEffect/QLabel/QMenu/QTimer/QVBoxLayout/QWidget + `core.theme.META_COLOR_*` + `core.i18n.t` imports。
  - `src/livetranslate/ui/overlay_monitor.py` — CREATE：`MonitorBar` + `_BAR_CSS_TPL` verbatim；`get_lang` 留在 `_refresh_stats` 内。
  - `src/livetranslate/ui/overlay_controls.py` — CREATE：`_DragArea`、`DragHandle`（内联 `_btn` 闭包 + `_PAUSED_CSS`）+ `_BTN_CSS`/`_COMBO_CSS`/`_CHECK_CSS` verbatim。
  - `src/livetranslate/ui/overlay_banner.py` — CREATE：`ErrorBanner` + `_STYLES` ClassVar verbatim。
  - `src/livetranslate/ui/overlay_window.py` — CREATE：`SubtitleOverlay`（所有子类信号/`_on_*` slot/接线含 `empty_guide_activated`）verbatim；import 四个叶子 widget + `platform.window` + `core.theme`。
  - `src/livetranslate/ui/overlay.py` — MODIFY 成 shim：re-export `SubtitleOverlay`/`ChatMessage`/`MonitorBar`/`DragHandle`/`ErrorBanner` + `DEFAULT_STYLE`/`META_COLOR_*`/`hex_to_rgba`/`migrate_style` 向后兼容。**非包**。
  - `src/livetranslate/ui/subtitle_config.py` — CREATE：`_resolve_image_path`、`_merge_settings`、`DEFAULT_SUBTITLE_WIN_SETTINGS`（只 import `pathlib.Path`）。
  - `src/livetranslate/ui/subtitle_text_widget.py` — CREATE：`_SubtitleTextWidget` verbatim；import `ui.subtitle_config._resolve_image_path`。
  - `src/livetranslate/ui/subtitle_window.py` — MODIFY：保留 `SubtitleWindow` verbatim；加 import 把 `DEFAULT_SUBTITLE_WIN_SETTINGS`/`_merge_settings`/`_resolve_image_path`/`_SubtitleTextWidget` 绑到模块作用域，使既有 importer 不变。
  - `src/livetranslate/ui/panel/tabs/vad_engine.py` — CREATE：`class _EngineRuntimeMixin(object)` 存 `_refresh_engine_status`/`_on_mirror_changed`/`_install_engine_deps`/`_install_dev_extras`/`_install_frozen_variant`/`_switch_variant`/`_remove_variant`/`_on_engine_install_finished`；**信号留在 VadTab**，不放 mixin；**去掉** `_on_engine_install_finished` 上的 `@pyqtSlot()`（唯一 connect 点是普通 callable）。
  - `src/livetranslate/ui/panel/tabs/vad_whisper.py` — CREATE：`class _WhisperDownloadMixin(object)` 存 `_populate_whisper_models`/`_set_whisper_status`/`_update_whisper_size_label`/`_on_whisper_size_changed`/`_download_whisper`；import `modeling.registry/manager` + `ui.dialogs.ModelDownloadDialog`。
  - `src/livetranslate/ui/panel/tabs/vad_tab.py` — MODIFY：`class VadTab(TabBase, _EngineRuntimeMixin, _WhisperDownloadMixin)`；保留 `engine_install_finished`/`runtime_progress` 信号、`_ENGINE_IDS`、`__init__`、`collect`、`_selected_engine_id`、`_on_asr_lang_combo_changed`、`_on_engine_changed_whisper_vis`、`_selected_funasr_model`/`_on_funasr_model_changed`、`_selected_whisper_model`、VAD/timing slots；**删除**已移出的方法；加两个 mixin import，删只被移出方法用的 modeling imports。
- **Tests added:** `tests/ui/test_overlay_split_smoke.py`（shim re-export 同一性 + `SubtitleOverlay` 组合）；`tests/ui/test_subtitle_split_smoke.py`；`tests/ui/test_vad_split_smoke.py`（`VadTab isisinstance of both mixins` + 重组后的 `_refresh_engine_status`/`_populate_whisper_models` no-raise）。
- **Gate:** `uv run livetranslate-pr` 绿，**零**编辑既有测试（`test_error_banner`/`test_reduce_motion`/`test_engine_status`/`test_hotkeys_group`/`test_tray_shell`/`test_click_through`/`test_theme`/`test_pipeline`）；三个新 split-smoke 过。
- **Risk:** Vad `pyqtSignal/@pyqtSlot` 放 plain-object mixin 是**唯一真元类风险**——信号留在具体 `VadTab` 上并去掉 `@pyqtSlot` 可缓解（之后核对 `test_engine_status`）。MRO `(TabBase, _EngineRuntimeMixin, _WhisperDownloadMixin)` C3 合法。Shim re-export：私有 CSS 常量变成 leaf-local，未来其他 widget import 它们会断——**别放进 shim**。本里程碑是化妆性的（减文件数，不减单个类的 god-ness）；`SubtitleOverlay`/`SubtitleWindow`/`VadTab` 各自仍大。
- **Effort:** M
- **Doc sync:** CLAUDE.md §8 ui/ 列表：加 `overlay_message/monitor/control/banner/window`、`subtitle_config/text_widget`、`vad_engine/vad_whisper`；注明 overlay.py 与 subtitle_window.py 现为 shim。`重做执行计划.md` §0 记录行。

### 3.3 M-MATRIX — 单源引擎表 + M1 根修

- **Objective:** 让 `asr/registry.py` 成为**唯一**权威引擎表，消灭 4 路手动同步，修 M1 缺陷（torch-free SenseVoice-ONNX 推荐不可达 + funasr-nano 幻影），并用跨切回归测试锁定。sensevoice-onnx 变得可选、CPU 默认真正落到它；funasr-nano 独立 ENGINE 条目（空 engine-nano extra、错 llama_cpp probe）被删，Nanos 作为模型在 legacy "funasr" 引擎下保留。
- **Depends_on:** M-SPLIT
- **Tracks:** engine-matrix-integrity
- **Concrete changes:**
  - `src/livetranslate/asr/registry.py` — `EngineSpec` 加**必填** `engine_type: str`（无默认）。逐项置：faster-whisper→whisper、sensevoice-funasr→funasr、sensevoice-onnx→sensevoice-onnx、anime-whisper→anime-whisper、remote→remote-whisper。**删** funasr-nano EntrySpec 及其陈旧 worker 绑定注释。加 `GUI_ENGINE_ORDER` 元组、`engines_for_platform(platform)`、`engine_type_for_engine(id)`、`engine_id_for_type(type, platform)`。`recommend_engine` 仍返回 registry id，docstring 注明调用方解析 `.engine_type`。**无 Qt、无引擎 import。**
  - `src/livetranslate/app.py` — 删 `_UI_ENGINE_ALIAS`(937-943)。改为 `rec=recommend_engine(accel); recommended_engine=ENGINE_REGISTRY[rec].engine_type`（import ENGINE_REGISTRY）。更新 926-931 陈旧注释。修 pad 键控：`_apply_settings`(296-299) 按当前 engine_type 路由 `sensevoice_pad_seconds` 避免覆盖 ONNX 路径；`_switch_asr_engine`(483-495) 把 sensevoice pad 分支键在 `engine_type in ('funasr','sensevoice-onnx')`。sensevoice-onnx 切换被 `sensevoice_onnx_model_present()` 门控（缺模型时给"导出/社区指引"，而非硬 FileNotFoundError + restore）。
  - `src/livetranslate/ui/panel/tabs/vad_tab.py` — 用 `GUI_ENGINE_ORDER`/`ENGINE_REGISTRY` 构建下拉：每项 `userData=registry id`，label = 本地化 `display_name` + tier 徽标。存 `asr_engine = ENGINE_REGISTRY[self._selected_engine_id()].engine_type`。用 `findData(engine_id_for_type(normalize_asr_engine_selection(saved)[0]))` 恢复。`_selected_engine_id()` → `self._asr_engine.currentData()`（guard None）。重写 `_on_engine_changed_whisper_vis` 按 engine_type：'whisper'→whisper 组+pad；'funasr'→funasr 模型下拉；{'funasr','sensevoice-onnx'}→sensevoice pad；'remote-whisper'→remote 组。
  - `src/livetranslate/modeling/cache.py` — `is_asr_cached` 在 final `return True` 前加分支：若 `engine_type=='sensevoice-onnx'` 返回 `(models_dir()/'sensevoice'/'sensevoice-small.onnx').is_file()`。
  - `src/livetranslate/modeling/registry.py` — 加 `ASR_DISPLAY_NAMES['sensevoice-onnx']='SenseVoice (ONNX)'`、`MODEL_SIZE_BYTES['sensevoice-onnx']=900_000_000`。**保留** funasr-nano model profiles / `ASR_MODEL_IDS`（真实路径：legacy "funasr" 引擎）。
  - `src/livetranslate/asr/availability.py` — 删 `EXTRAS_PROBE_MAP['engine-nano']`。保留 `sensevoice_onnx_model_present()` 作为 needs-model 门槛。
  - `pyproject.toml` — 删 `engine-nano = []` optional-dependency 组及其注释（91-92）。保留 `engine-sensevoice-onnx = []` 并扩注释：运行时依赖是 base（onnxruntime+numpy+sentencepiece），故该组必须为空（torch-free）。
  - `src/livetranslate/i18n/zh.yaml` — 加 `engine_display_faster_whisper/sensevoice_onnx/sensevoice_funasr/anime_whisper/remote` + `engine_tier_recommended`；确保言/英奇偶一致。
  - `src/livetranslate/i18n/en.yaml` — 加对应 `engine_display_*` + `engine_tier_recommended`（`tests/core/test_i18n.py::test_zh_en_key_parity`）。
- **Tests added:** `tests/asr/test_engine_matrix.py`（见 §2，纯 import 无 Qt）；`tests/asr/test_registry.py`（从期望集合去掉 funasr-nano；把 `test_worker_ready_matches_worker_factories` 改写成 `spec.worker_ready == (spec.engine_type in _ENGINE_FACTORIES or spec.engine_type=='remote-whisper')` + extras-probe-一致性断言，**删 id_to_worker dict**）；`tests/ui/test_engine_status.py`（或新增：以无 recommended_engine 构造 ControlPanel，断言 CPU 下 `_selected_engine_id()=='sensevoice-onnx'` 且 `collect()` 写 `asr_engine='sensevoice-onnx'`；再加 'whisper'/CUDA 选 faster-whisper 项）。
- **Gate:** `livetranslate-pr` 绿；`test_engine_matrix.py` 绿；`test_registry.py` 更新；`tests/ui/test_general_tab.py::first_run_defaults_follow_recommendations` 仍绿（CUDA→whisper/cuda，CPU→sensevoice-onnx/cpu，现在经 `ENGINE_REGISTRY[id].engine_type` 解析）；UI 默认面板测试断言 CPU 落在 sensevoice-onnx 下拉项并持久化 `engine_type`。
- **Risk:** SenseVoice-ONNX **无运行时下载器**（`export_sensevoice_onnx.py` 是构建期）——让它成 CPU 推荐默认后，除非 `models_dir()/sensevoice/sensevoice-small.onnx` 已存在，否则"可达但装不了"；**必须**用 `sensevoice_onnx_model_present()` 门控切换，缺模型给导出/社区指引；**勿声称**运行时自动下载（等 D13 真 pin-sha256 ONNX 源）。下拉 index→id 迁移会破坏按 index 的 UI 测试——围绕 `_selected_engine_id()`/`findData` 重建。Pad 键控须统一，否则 `sensevoice_pad_seconds` 到不了 ONNX 引擎且可能覆盖 legacy FunASR pad。持久化值改为 `sensevoice-onnx` 会改变"上次存了 funasr"的机器行为——`engine_id_for_type('funasr')→sensevoice-funasr` 必须成立，且在 load-migrate 测试加往返断言。
- **Effort:** L
- **Doc sync:** CLAUDE.md §11 + `docs/development/engine-packs.md` + `重做执行计划.md`：sensevoice-onnx 是可选的 CPU 推荐 torch-free 项；funasr-nano 不再是独立 ENGINE 条目（Nanos 在 legacy funasr 引擎的模型下拉下）；删 engine-nano 说法。CLAUDE.md §9 设置 note：`asr_engine` 现存 worker-frontier `engine_type` 值。

### 3.4 M-WINONLY — Windows-only 收敛 + VENV_BACKED_ENGINES 单源

- **Objective:** 移除幸存的所有 macOS/linux 分发与死代码路径；把引擎-venv 成员元组收敛到**唯一**来源。删"对不存在模块的存活 import"（permission_registry darwin 分支→`permission_backends.macos`）、darwin 托盘分支、两个死包脚本、死 zip 更新路径、死 `asr/integrity.py` 门。`VENV_BACKED_ENGINES` 移入 `core/engine_runtime.py` 为唯一常量，app.py 读它。
- **Depends_on:** M-MATRIX
- **Tracks:** Windows-only convergence + dead-code cleanup
- **Concrete changes:**
  - `src/livetranslate/platform/permission_registry.py` — **DELETE 全文件**（darwin 分支 + 不存在的 `permission_backends.macos` import）。
  - `src/livetranslate/platform/permission_backends/` — **DELETE 整个目录**（只剩孤儿 `__pycache__/__init__.cpython-312.pyc`；`__pycache__` 已被 gitignore，无 tracked 树变化）。
  - `src/livetranslate/ui/diagnostics.py` — 改从 `livetranslate.platform.permissions` import `NullPermissionStatus`（替换 `create_permission_status`）；第 176 与 259 行用 `NullPermissionStatus()`。
  - `src/livetranslate/platform/permissions.py` — 重写模块 docstring 为 Windows-only（去掉 permission_backends/macos.py 描述）。保留 `PermissionStatus` Protocol + `NullPermissionStatus` 类不变。
  - `src/livetranslate/ui/app_shell.py` — 删 `sys.platform=='darwin'` 分支（363-371）；收敛为无条件 `tray.activated.connect(_on_tray_activated)`；删不再用的 `import sys`。保留 GNOME no-tray 守卫（398-402）作为 flag 化通用安全网。
  - `scripts/package_macos.sh` — **DELETE**（tracked，无 workflow 引用）。
  - `scripts/package_linux.sh` — **DELETE**。
  - `src/livetranslate/core/updater.py` — **DELETE** `download_and_unpack`（171-205）、不再用的 `import shutil`、本地 `import zipfile`。保留 `platform_tag`/`verify_manifest`/`_validate_manifest`/`check_for_update`/`fetch_and_check`/`verify_sha256`/`UpdateInfo`/`UpdateCheckResult`/`ManifestError`（活的更新路径是 `ui/panel/tabs/about_tab._download_and_install`）。
  - `src/livetranslate/asr/integrity.py` — **DELETE 全文件**（IntegrityReport、check()、VENV_BACKED_ENGINES）。改文档漂移：真启动门是 `app._runtime_gate_variant` + `EngineBootstrapDialog`（变体）与 `get_missing_models` + `ModelDownloadDialog`（模型）。
  - `src/livetranslate/core/engine_runtime.py` — ADD 模块常量 `VENV_BACKED_ENGINES: tuple[str, ...] = ('whisper','funasr','anime-whisper')`，一行注释说明这些引擎的后端装引擎 venv（需已装变体 + `variant_site_packages` 注入）。唯一源；不新增 import。
  - `src/livetranslate/app.py` — 把 `from livetranslate.core import engine_runtime` 提到模块作用域；第 506 行改 `if engine_type in engine_runtime.VENV_BACKED_ENGINES`、第 775 行改 `if engine not in engine_runtime.VENV_BACKED_ENGINES`。
- **Tests:** `tests/core/test_updater.py`：删 `test_download_verify_unpack`/`test_sha_mismatch_raises`/`test_unsafe_zip_members_rejected` + 死的 `_zip_payload` helper；保留 `platform_tag`/schema/`verify_sha256`/`check_for_update`/`fetch_and_check` 测试（含 darwin/linux asset-tag 排除——它们是合法的 Windows-only 守卫）。`tests/asr/test_integrity.py`：**删整个文件**（测的是已死模块）。`tests/test_runtime_gate.py` 保持绿（真 `app._runtime_gate_variant` 门才是权威）。
- **Gate:** `livetranslate-pr` 绿；`test_runtime_gate.py` 绿；ruff F401 抓任何悬空 shutil/zipfile import；mypy 抓任何残留 `livetranslate.asr.integrity` import；对 `package_macos.sh`/`package_linux.sh`/`permission_registry` 零引用。
- **Risk:** `diagnostics.py` import 切换须先用 grep over src+tests 预验证 `create_permission_status`（预期无）——否则删 permission_registry.py 会在 Qt 启动时空 import 报错。app.py 模块作用域 import engine_runtime 是纯 core import 只依赖 core.paths，无环风险但需运行时验证。删 `download_and_unpack` 会去掉 zip-slip 守卫但活路径下载 setup.exe 而非 zip。残留跨平台引用（diag_wayland、GNOME no-tray、hotkeys docstring）与孤儿 i18n 键（integrity_*、err_linux_no_monitor/err_wayland_hotkeys）**有意**留给后续 flag 化 follow-up，**不声称本次已移除**。陈旧文档须同 commit 改，否则读起来像"应存在"。
- **Effort:** M
- **Doc sync:** `docs/development/runtime-dependency-plan.md` P1-6 + :406（core/integrity.py）改为指向 `app._runtime_gate_variant` 或反映已删；`docs/development/改造执行手册.md` steps 200/208/212 修正或删除；`docs/REVIEW.md` + `REVIEW整改方案.md` 删 REL-1 行（引用 package_macos/linux.sh）；`docs/development/dependency-distribution.md` 45/73/171/244 删 macOS/Linux 包脚本行，更新 zip 机制散文指向 `about_tab._download_and_install`（setup.exe 路径）。

### 3.5 M-SETTINGS — 设置边界 immutability + 单 draft/commit

- **Objective:** 停止 store 发活的可变 dict 或就地改动；删死的 per-key `changed` 信号；让面板写路径成为显式 draft/commit，从而在持久化边界守住"不可变写"约定。保留 `_current_settings` 属性名（语义变为"draft"）以免既有测试/读者 churn。
- **Depends_on:** （无）
- **Tracks:** settings-boundary-immutability
- **Concrete changes:**
  - `src/livetranslate/ui/settings_bridge.py` — 删 `changed = pyqtSignal(str, object)` + 所有 `.emit`；删 `data` property + 其 Transitional docstring；删 `setdefault`。把 `update(items, save=True) -> bool` 改成不可变 replace-merge：`merged = {**self._settings, **items}; changed = merged != self._settings; if changed: self._settings = merged; if changed and save: save_settings_to(self._path, self._settings); return changed`。保留 `load`/`seed`/`snapshot`/`get`/`save`/`exists`/`path`；`migrate_funasr_settings` 仍在 load/seed 时跑。重写模块 docstring：读返回副本、写替换 dict、保存原子。
  - `src/livetranslate/ui/panel/panel.py` — Init：`store.seed/load` 后置 `self._current_settings = dict(saved)`（副本）再 default-merge；**删** `'is not self._store.data'` 再别名块。`_apply_settings`：collect 所有 tabs 到 `_current_settings`，再 `self._store.update(...)`，再 emit `self._store.snapshot()`。`_do_auto_save = self._apply_settings()` only（删单独 `_store.save()`）。`update_settings(items)`：`_store.update(items)` 后加 `self._current_settings = {**self._current_settings, **items}`。加 `def commit_now(): self._store.update(self._current_settings)`。`get_settings(): return dict(self._current_settings)`。
  - `src/livetranslate/ui/panel/_tab_base.py` — 重写 `settings` property docstring："panel-local working copy (draft)；保存时提交——唯一被授权的就地可变 copy；store dict 从不外发"。`store_save() -> self.panel.commit_now()`。
  - `src/livetranslate/ui/panel/tabs/translation_tab.py` — 四处就地 list 改改为 new-list：`_add_model → self.settings['models'] = self.settings.get('models', []) + [data]`；`_edit_model → [data if i==row else m for i,m in enumerate(models)]`；`_dup_model → models + [dup]`；`_remove_model → models[:row] + models[row+1:]`。
  - `src/livetranslate/ui/panel/tabs/general_tab.py` — `_import_settings` 在 `store.seed(data)` + `store.save()` 后刷新面板 draft：`self.panel._current_settings = self.panel._store.snapshot()`（修一个 draft 拆分暴出的"导入后保存被覆盖"存量 bug）。
- **Tests:** `tests/ui/test_settings_bridge.py`：**删** per-key `changed` 断言（`test_update_persists_and_signals`/`test_update_same_value_no_signal_no_save`）；换成 bulk-commit 断言：update 是替换非改动（持有的 snapshot 不变；`snapshot()` 不是内部 dict）、无 `hasattr data`、无 `hasattr changed`、`update({})` 为 False。`tests/ui/test_settings_immutability.py`（NEW）：store 从不外发内部 dict（`snapshot()` 不是 `snapshot()`——持有的 snapshot 对象在 update 后不变）；QObject spy 连到 `panel.settings_changed` 在"tab widget 改动 + apply_settings()"后恰好收一个完整 committed snapshot；collect+apply_settings 不改动先前持有的 committed dict（比较 id，因 store dict 被重绑）；dual-merge `update_settings` 守卫。
- **Gate:** `livetranslate-pr` 绿；新增 immutability 测试 + 既有 `test_settings_bridge`/`test_panel_structure`/`test_general_tab` 绿（`_current_settings` 名保留，故 `get_settings()`/`apply_settings()` 断言仍有效）。
- **Risk:** **外部写发散**：`update_settings`（app.py:350、app_shell.py:147/164/222）必须**两都做**——`_store.update(items)` **和** `self._current_settings = {**self._current_settings, **items}`，否则下一次 tab collect 会覆盖外部改动；**最易回归点，加守卫测试**。`store_save()` 重路由到 `commit_now()` 是另一易回归点（模型编辑只活在 draft；若仍调 `_store.save()` 则改动永不到盘）。删 `.data`/`changed` 会破坏任何未被 src/ grep 抓到的代码——改后**重新 grep + 全量测试**。避免反馈环诱惑：**不**让 widget 观察 store 变更（per-key 反应式需对每个 widget `blockSignals`）。
- **Effort:** M
- **Doc sync:** `settings_bridge.py` 模块 docstring（自解释 draft/commit）；CLAUDE.md §9：store 读=副本、写=replace-merge、保存=原子；面板 draft 是唯一被授权的就地可变 copy，文档化且永不外发；`重做执行计划.md` §0。

### 3.6 M-GUARD — 残余 CI/门禁加固 + 诚实交付文档

- **Objective:** 让交付声明诚实且自愈，且**不含**引擎矩阵部分（已被 M-MATRIX 取代）。签名文档对齐真实 UNSIGNED 默认（不建 `-Sign` 流水线：证书路线未定，建它是 YAGNI）；加**一条**合并的文档-vs-代码漂移守卫；单源变体元组 + 清理剩余 cu128/mlx token；把 agent 文档同步契约写进 AGENTS/CONTRIBUTING。加强唯一权威门禁，使漂移在 CI 被抓而非用户机器上。
- **Depends_on:** M-WINONLY, M-VENV
- **Tracks:** process/ci/gate-hardening
- **Concrete changes:**
  - `docs/release.md` — 改第 5 行 + g7 note：**默认 UNSIGNED**；把 `WINDOWS_CERT_PFX` 降级为"可选未来签名"并文档化精确 signtool 命令；加具体 SmartScreen "More info → Run anyway" 步骤；删"release.yml 总是构建签名产物"的说法。
  - `docs/platform/windows.md` — 第 21 行：说明安装器当前未签名（Unknown Publisher 提示；More info → Run anyway）；仅当配置证书后才可用签名。
  - `docs/checklists/g7-release.md` — 把 SmartScreen 检查拆成两个诚实态（UNSIGNED → 预期 "More info → Run anyway"；SIGNED → signtool verify /pa）并记录实际产物。**不**加 `-Sign` 优先代码路径。
  - `tests/test_docs_drift.py` — NEW 合并 AST/grep 守卫（把平台 win32 守卫 + doc-drift 守卫合并成一条，零三方依赖，仿 test_architecture.py）：解析 CLAUDE.md §8 模块条目并断言每个 `src/livetranslate/<module>.py`/包存在；扫 src/**/*.py（排除 vendor）+ pyproject 断言无 `cu128` token、无 mlx-whisper/whisper-cpp/engine-mlx/engine-whispercpp 存活引擎引用；断言无 import 解析到已删模块（permission_registry、asr.integrity、permission_backends、package_macos/linux）。**范围**：不断言"任何地方无 sys.platform"（diag_wayland/GNOME no-tray/hotkeys docstring 有意保留）；单测 helper 防 regex/AST 盲点静默。
  - `src/livetranslate/core/uv_runner.py` — 修第 10 与 273 行 cu128 引用；保留 `VARIANTS=('cpu','cu126')` 并注明须与 `build_runtime_variants.VARIANTS` 一致（让 `build_runtime_variants` 读它实现单源）。
  - `src/livetranslate/core/systeminfo.py` — 修第 56 行 "cu128 ~ R570" 注释指向 cu126 或删。
  - `tests/core/test_engine_runtime.py` — 第 91 行 fake-variant 字面量从 'cu128' 换成中性的 'cu999'，让"no cu128"钩子保持简单（只走 not-installed 错误路径）。
  - `AGENTS.md` — 加"提交前必须"块：(1) `uv run livetranslate-pr` 绿；(2) 动结构/配置/CI 时同 commit 同步 CLAUDE.md §8 + 重做执行计划 §0 并重跑 drift 测试；(3) Conventional Commits、无 Co-Authored-By。说明守卫都是门禁内 pytest，故无手搓 doc-check 绕过。
  - `CONTRIBUTING.md` — 镜像 doc-sync 契约，声明新/删模块须同 commit 反映到 CLAUDE.md §8。
- **Tests:** `tests/test_docs_drift.py`（单条合并 drift 守卫）；`tests/test_runtime_requirements.py` 延续（变体名集 == `uv_runner.VARIANTS` == `build_runtime_variants.VARIANTS`，此处/M-VENV 覆盖）。
- **Gate:** `livetranslate-pr` 绿；`test_docs_drift.py` 绿；ruff F401 抓 cu128/mlx 清理残留；release drift 门（M-VENV 建的）保持——lockfile bump 不重生成则 release 失败。
- **Risk:** doc-drift 守卫把 CLAUDE.md §8 硬编码进 CI——它用"文档列表准确"替代"代码正确"，故**只** scope 到 module 存在 + 已删 import + token 监控，并单测 helper；文档重构不得破坏它。mypy 分层 strictness 路线图测试**被弃**（YAGNI、脆）。变体单源涉及两模块（`uv_runner.VARIANTS` + `build_runtime_variants.VARIANTS`）——若只改一个则运行管理器可能提供一份 requirements 从未构建的变体。一致标记 release UNSIGNED 以降低信任但要诚实；SmartScreen "Unknown Publisher" 提示会吓到首用者——"More info → Run anyway" 指引缓解。**不建** `-Sign` 流水线（证书决定未定）。
- **Effort:** M
- **Doc sync:** AGENTS.md + CONTRIBUTING.md doc-sync 契约；CLAUDE.md §8 模块列表与 `test_docs_drift` 精确一致（同 commit 增新模块、去已删模块）；`docs/release.md` + `docs/platform/windows.md` + `docs/checklists/g7-release.md` UNSIGNED 诚实化。

### 3.7 M-COMPOSE — 薄组合根（收敛、去过度工程）

- **Objective:** 通过只把纯、可测服务抽到 Qt 合法 `ui/app_services/` 来瘦 app.py，**而非**搬移无单测的模态切换。移出 `_on_settings_changed` + 纯 worker-config 计划构建器；补真 `Pipeline.reset_interim()`（把"死 no-op interim 赋值"做实）。把 217 行 `_switch_asr_engine` 模态（dialog/QTimer/rollback、无单测）留在 app.py，或只外泄其 ready-detection/cache 谓词。接受 app.py 近 800 为记录在案债（上限是软的），而非在一个新层里折腾无测 modal 代码。
- **Depends_on:** M-MATRIX, M-SETTINGS, M-WINONLY
- **Tracks:** composition-root + pipeline decomposition
- **Concrete changes:**
  - `src/livetranslate/ui/app_services/__init__.py` — CREATE 空 `__init__.py`（保持字节空满足 `test_package_init_files_are_empty`）。置于 ui/ 下使 QTimer/QMessageBox import Qt 合法，无需改架构规则。
  - `src/livetranslate/ui/app_services/worker_config.py` — CREATE `WorkerSwitchPlan` dataclass + `build_worker_config(config, settings, ctl)` 纯函数，复现 app.py 404-448 + 463-524（`normalize_asr_engine_selection`、device/hub/download_proxy 默认、whisper vs funasr 的 model_size/path/cache_model_key、remote url|token、signature、display_name、worker_config 含条件 pad_seconds + download_root + pythonpaths 经 `active_variant`/`variant_site_packages`、target_state）。Qt 之；只 import `modeling.manager` + `core.engine_runtime`；无 ui/asr import。
  - `src/livetranslate/ui/app_services/settings_applier.py` — CREATE 模块级函数 `apply_settings(settings, *, vad, asr_ctl, pipeline, audio, overlay, subwin, transcript, config, switcher)` 复现 app.py 287-345 verbatim；ASR 引擎分支调 `switcher.switch(...)`。Qt 之；只 import 非 output；用 fakes 可测。（纯函数非类——避免一个可被后续模块 import 再耦合的新服务层。）
  - `src/livetranslate/core/pipeline.py` — MODIFY（仅加，不拆类）：加公开 `reset_interim()` 复位 `_interim_active`/`_interim_pending`/`_last_interim_samples`/`_last_interim_check_time`/`_interim_committed_tail` + `self._vad.reset()`。修掉潜伏 no-op（app.py:456-460 设的 app 属性从未被读；真 interim 状态在 Pipeline）。可选：把 `_compute_cost` + 噪声过滤谓词 + interim trim 数学挪到新 Qt 之 `core/pipeline_text.py` 并调用（内聚重构）——**不**引入 `PipelineRuntime` 类（会破坏锁定 test_pipeline.py）。
  - `src/livetranslate/app.py` — MODIFY：用普通方法拆分或薄 `MemoryMonitor` 闭包替换内存状态+方法，保留 snapshot 收集（读 `_asr_ctl.client.pid`/`_pipeline.vad.buffered_samples()`/`_asr_count`/`_translate_count`/`_overlay.message_count()`/`torch`）于 app.py，只外泄 threshold/warn-once/timer 格式化；保留 `_on_pipeline_started`/`_on_pipeline_stopping`/`_set_memory_warning_callback` 为薄 forwarder 使 app_shell.py:419 与 Pipeline start/stop 钩子保持接线。路由 `panel.settings_changed → apply_settings`。用 `reset_interim_cb() → pipeline.reset_interim()` 替换死 `self._interim_*` reset。保持公开面 + `_runtime_gate_variant` + main() 不变。目标 < ~800 行。
- **Tests:** `tests/test_app_services.py`（NEW）：`worker_config` 纯测试（whisper vs funasr vs remote-whisper url|token 的签名；变体 active 时 pythonpaths 被填、base-native sensevoice-onnx/remote 时不填；pad_seconds 按引擎键控）；`settings_applier` 用 fakes 的路由测试（每个 settings 键→对应 collaborator；ASR 键调 switcher.switch；pipeline.set_asr_language 收 snapshot）。`tests/core/test_pipeline.py`：**必须原样绿**（这是 Pipeline 不拆的原因）；可选加 `reset_interim` 覆盖。`tests/test_runtime_gate.py`：保持过（`_runtime_gate_variant` 留在 app.py）。
- **Gate:** `livetranslate-pr` 绿；`test_architecture.py` 绿（app_services 在 ui/ 下；无新非空 `__init__.py`；无 importlib/sys.path 外溢；无 package 级 livetranslate.app import）；`test_pipeline.py` 原样绿；`test_runtime_gate.py` 绿；app.py 行数 < ~800。
- **Risk:** `_switch_asr_engine` dialog/QTimer/rollback 路径**无现有单测**——保留在 app.py（或只外泄 ready-detection/cache 谓词），勿搬无测 modal 代码；纯决策部分（cache 检查 + missing-model 过滤若可上移则上移）靠 `--smoke` + 手动引擎切换覆盖 modal 流。`MemoryMonitor` 构造须经闭包懒读 `self._asr_ctl/_pipeline`（AsrController 先于 pipeline 建）。interim-reset 修正是**真实行为变更**（vs 今天的惰性赋值）——显式 flag，推荐修而非保留。新 `app_services` 层可能被误当成可再耦合逻辑层——保持 app.py-only 并加 CLAUDE.md note。任何搬入的 memory 代码里 torch import 必须复现 `try/except-ImportError (torch=None)` 模式，否则 base（无 torch）安装在 import 时崩。
- **Effort:** M-L
- **Doc sync:** CLAUDE.md §6 + §8（app_services 模块于 ui/ 下；注明组合根规则——只有 app.py import 服务，服务永不 import livetranslate.app）；§17（注明已复位的 interim-reset 行为——引擎切换现在真 reset Pipeline interim；接受 app.py <800 债）；`重做执行计划.md` §0。

---

## 4. 路径决策：接受的债（本方案克制的原因）

| 放弃/收敛 | 理由 |
|---|---|
| **`pipeline.py` 不拆并发/纯逻辑** | 它用 Protocol 注入保纯是**设计正确**，且 `test_pipeline.py` 被锁定——拆出 `PipelineRuntime` 反而破坏既有测试。接受 939 行为债；M-COMPOSE 只做加法（`reset_interim`）+ 可选 `pipeline_text.py` 内聚重构。 |
| **引擎 venv 不必真"仅引擎"** | `--no-dev` 去掉 dev 泄漏即达 M2 目标；用 `uv pip compile` 去 base 闭包引入 hash 复现与维护风险，而 base 闭包对 worker 是无害冗余（worker 已从冻结 base 继承）。不做，文档写明。 |
| **`--Sign` 签名流水线不建** | Windows 证书决策未定 → 建 `-Sign` 是 YAGNI。默认标 **UNSIGNED**，g7 检查单拆两诚实态。 |
| **`_switch_asr_engine` 217 行模态不动** | 无单测、深耦合 dialog/QTimer/rollback——挪新层即引入未测量风险。留在 app.py，只外加 ready-detection/cache 谓词。 |
| **mypy 分层 strictness 路线图测试** | 脆、YAGNI；mypy 仍走现有 overrides 渐进推进。 |
| **SenseVoice-ONNX 运行时下载器** | `export_sensevoice_onnx.py` 是构建期，无运行时下载源。明确不声称已修——切换被 `sensevoice_onnx_model_present()` 门控，缺模型给"导出/社区指引"，等 D13 真 pin-sha256 ONNX 源。 |
| **文档漂移守卫 scope** | 只覆盖 module 存在 + 已删 import + token 监控，不覆盖"无 sys.platform 断言"等语义（diag_wayland/GNOME no-tray 有意保留）。 |

---

## 5. 多 agent 开发流程纪律契约（直接回应"常换 agent 工具"痛点）

- **唯一权威门禁 = `uv run livetranslate-pr`**。所有新防线都是**放进这道门内的 pytest**，**绝不新增第二个手搓门禁脚本**——你换的每个 agent 跑同一条命令即可入门。
- `AGENTS.md`+`CONTRIBUTING.md` 写死"提交前必须"：① `livetranslate-pr` 全绿；② 凡动结构/配置/CI，**同一 commit** 同步 CLAUDE.md §8 + 重做执行计划 §0，并重跑 `test_docs_drift`；③ Conventional Commits、无 Co-Authored-By。
- 任何新/删模块必须在**同一 commit** 反映到 CLAUDE.md §8——否则 `test_docs_drift` 当场红。
- 配合仓库已有的分层 AST 测试 + gitignore 审计 + 发布冒烟，这套让"换工具不换纪律"。

---

## 6. 诚实边界与剩余风险（本方案**未**声称解决的事）

1. **SenseVoice-ONNX 运行时下载**：未解决，仅做了存在性门控与降级指引（D13 前）。
2. **代码签名 / SmartScreen**：默认不签名，属诚实话术而非已解决。
3. **base 闭包冗余**：保留，未移除（文档化）。
4. `pipeline.py`/`SubtitleOverlay`/`SubtitleWindow`/`VadTab` 各自仍偏大——M-SPLIT 是"减文件数"而非"减单个类的 god-ness"，属接受债。
5. **需真机/真流水线验证项**（本方案静态范围外）：WASAPI 回环、RegisterHotKey 占用回退、OBS 字幕、`--smoke` 冻结、nvidia-smi 探测、`release.yml` 实跑、Ed25519 更新器密码学专项 review、覆盖率 80% 目标实测。
6. **跨平台残留引用有意留下**：diag_wayland、GNOME no-tray、hotkeys docstring、孤儿 i18n 键（integrity_*、err_linux_no_monitor/err_wayland_hotkeys）——本次标记不删，后续单独立项。

---

## 7. 推荐执行顺序与检查清单

依赖结构：`M-VENV`（无依赖，S-M）、`M-SPLIT`（无依赖，M）、`M-SETTINGS`（无依赖，M）可并行起步；`M-MATRIX` 依赖 `M-SPLIT`；`M-WINONLY` 依赖 `M-MATRIX`；`M-GUARD` 依赖 `M-WINONLY`+`M-VENV`；`M-COMPOSE` 依赖 `M-MATRIX`+`M-SETTINGS`+`M-WINONLY`。

**推荐序（每个里程碑结束都独立绿、独立 commit、同步文档）：**

```
1. M-VENV     (最小、立竿见影、无依赖；dev 泄漏立即止血)
2. M-SPLIT    (机械、风险低；为 M-MATRIX 打稳定基座)
3. M-MATRIX   (功能修复；基于 M-SPLIT 的干净文件)
4. M-SETTINGS (独立、中风险；immutability 收敛)
5. M-WINONLY  (清理；顺手修文档)
6. M-GUARD    (收口；在 4/5 之后的最终模块集上建 drift 守卫)
7. M-COMPOSE  (收尾；瘦 app.py + 真 reset_interim)
```

**每里程碑完成前的检查清单（逐项打勾）：**
- [ ] `uv run livetranslate-pr` 全绿（含新增守卫测试先红后绿）
- [ ] 该里程碑新增/修改的测试全绿，既有测试**未被改动而变红**（除非明确标红再修）
- [ ] `tests/test_architecture.py` 原样绿（未放宽任何红线）
- [ ] 无新非空 `__init__.py`；无 `importlib`/`sys.path` 外溢 asr；base 仍 torch-free
- [ ] 新版/删模块已同步 CLAUDE.md §8 + `重做执行计划.md` §0（**同一 commit**）
- [ ] 该段 enginetype/设置相关副作用已在 load-migrate/测试断言中覆盖
- [ ] Conventional Commits 规范提交、无 Co-Authored-By、不 force push

---

## 8. 待执行时的展开说明

执行时（获得许可后）用 `superpowers:subagent-driven-development`（每任务一个 fresh subagent + 两阶段评审）或 `superpowers:executing-plans`（本会话内批量执行+检查点）。每个里程碑的 concrete changes 即任务的来源：细化为"写失败测试 → 跑测试确认红 → 最小实现 → 跑测试确认绿 → 全量门禁 → 提交+同步文档"的 TDD 子步骤（详见 writing-plans 的 task 结构）。凡是 3.x 里程碑中标 `M` 的含多个独立文件改动，可拆为多个 task；`S` 可单 task；`L` 建议拆为 2-3 个 task（如 M-MATRIX = "registry 引擎表" / "GUI 下拉 + app 接线" / "i18n + 回归测试"）。
