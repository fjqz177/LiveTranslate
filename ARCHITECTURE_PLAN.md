# LiveTranslate 架构优化方案（目录重构与分层治理）

> 状态：待评审实施 ｜ 适用范围：Phase 0 原型 → Phase 1（C++ DirectShow Audio Tap Filter）过渡期
> 配套评估报告见对话历史中的《架构评估报告》；本文档是完整、可执行的实施计划。

---

## 1. 方案摘要

**目标**：把当前"38 个模块平铺在根目录、分层仅靠命名前缀约定"的结构，重构为分层包结构，使：

1. 依赖方向**可被自动验证**（架构守卫测试），不再靠自觉；
2. 新增功能有明确的"加入点"（新 ASR 引擎、新 UI 窗口、Phase 1 的 C++ 组件）；
3. 消除对 stdlib/第三方包名的遮蔽风险，消除 `models/` 包名与运行时 `models/` 目录的冲突隐患；
4. 10 处散落的 `Path(__file__).parent` 路径耦合收拢为单一锚点；
5. 为 Phase 1 的 C++ 组件预留 `native/` 目录与音频后端接缝。

**非目标（明确不做）**：不引入 `src/` 布局；不改为 pip 可安装包；不改任何类名/函数名/协议/数据格式；不重写业务逻辑。本次只动**模块路径、导入语句和路径锚点**。

**验收标准**：16 个现有测试全部迁移并通过；新增架构守卫测试通过；`uv run main.py` 正常启动；一次完整 release 构建冒烟通过。

---

## 2. 现状问题回顾（摘要）

| # | 问题 | 证据 |
|---|------|------|
| P1 | 平铺命名空间无扩展性，遮蔽 stdlib 风险真实存在 | 38 个根级 `.py` 模块，无包边界 |
| P2 | 跨层依赖已出现 3 处渗漏 | `asr_engine.py:14` 从 `translator` 导入语言表；`main.py:61-71` 用 `control_panel` 的 `_load_saved_settings`/`_save_settings` 私有函数；`model_manager.py:71/95` 延迟导入 |
| P3 | UI 巨石文件 | `control_panel.py` 1500+ 行承载 7 个 Tab |
| P4 | 路径耦合散落 10 处 | 见 §4.1 修正表，模块一移动运行时目录就漂移 |
| P5 | 第三方 vendored 代码混居 | `funasr_nano/` 在第一方代码同级 |
| P6 | 独立应用混居 | `asr_server.py`（FastAPI 服务，自有依赖组）与 GUI 模块同级 |
| P7 | Phase 1 C++ 无归属地 | 仓库没有原生代码的位置与构建约定 |
| P8 | 死代码 | `asr_worker.py:155-163`：`raise ValueError` 之后的 `gc.collect()`/`torch.cuda.empty_cache()` 不可达 |

---

## 3. 目标目录结构

```
LiveTranslate/  (仓库根)
├── main.py                          # 入口 shim（唯一保留的根级模块，见 §4.3）
├── config.yaml
├── pyproject.toml / uv.lock / .python-version
├── README.md / README_zh.md / REMOTE_ASR.md / CLAUDE.md / ARCHITECTURE_PLAN.md
├── .gitignore / .github/ / LICENSE
├── i18n/                            # 数据目录，保留在根（zh.yaml / en.yaml / CHANGELOG_*.md）
├── server/
│   └── asr_server.py                # ← 根 asr_server.py（独立 FastAPI 应用）
├── scripts/
│   └── test_audio.py                # ← 根 test_audio.py（开发调试脚本）
├── release_templates/               # 不变（start.bat.tpl / bootstrap.ps1.tpl）
├── native/                          # 新增：Phase 1 C++ 预留（含 README.md 占位说明）
├── tests/
│   ├── test_requirements.py         # 元测试，保留在根
│   ├── test_architecture.py         # 新增：分层守卫（见 §3.2）
│   ├── core/
│   │   ├── test_segment_text.py / test_pipeline.py / test_theme.py
│   │   ├── test_settings.py         # ← test_settings_store.py
│   │   ├── test_startup_environment.py / test_torch_env.py
│   │   └── test_translator_pure.py / test_translator_thinking.py
│   ├── audio/
│   │   └── test_vad_segmenter.py
│   ├── asr/
│   │   ├── test_controller.py       # ← test_asr_controller.py
│   │   ├── test_protocol.py         # ← test_asr_protocol.py
│   │   └── test_worker.py           # ← test_asr_worker.py（含真实 spawn 往返测试）
│   ├── modeling/
│   │   ├── test_cache.py            # ← test_model_cache.py
│   │   └── test_registry.py         # ← test_model_registry.py
│   └── ui/
│       └── test_hotkeys.py          # ← test_hotkeys.py
└── livetranslate/                   # 第一方包（所有 __init__.py 保持为空）
    ├── __init__.py
    ├── app.py                       # ← main.py 实质内容（MainApp/图标/日志，组合根）
    ├── core/                        # 无 Qt、无引擎的核心层
    │   ├── __init__.py
    │   ├── paths.py                 # 新增：PROJECT_ROOT 唯一锚点（§4.1）
    │   ├── i18n.py                  # ← 根 i18n.py；LANGUAGE_DISPLAY 收编于此
    │   ├── segment_text.py / theme.py / pipeline.py
    │   ├── translator.py / transcript_writer.py / benchmark.py
    │   ├── settings.py              # ← settings_store.py 的纯持久化部分（§4.4）
    │   └── torch_env.py
    ├── modeling/                    # 模型表/缓存/管理（⚠ 刻意不叫 models，避免与运行时 models/ 目录混淆）
    │   ├── __init__.py
    │   ├── registry.py              # ← model_registry.py（纯表，无 I/O）
    │   ├── cache.py                 # ← model_cache.py（缓存检测）
    │   └── manager.py               # ← model_manager.py（下载 + 环境变量）
    ├── audio/                       # 采集 + VAD；Phase 1 的后端接缝（§4.6）
    │   ├── __init__.py
    │   ├── capture.py               # ← audio_capture.py
    │   └── vad/
    │       ├── __init__.py
    │       ├── processor.py         # ← vad_processor.py
    │       ├── scorer.py            # ← vad_scorer.py
    │       └── segmenter.py         # ← vad_segmenter.py
    ├── asr/
    │   ├── __init__.py
    │   ├── protocol.py              # ← asr_protocol.py（契约层，全项目最稳定的模块）
    │   ├── worker.py                # ← asr_worker.py（worker_main，spawn 目标）
    │   ├── client.py                # ← asr_client.py
    │   ├── controller.py            # ← asr_controller.py
    │   ├── remote.py                # ← asr_remote.py（远程 Whisper HTTP 客户端）
    │   ├── engines/
    │   │   ├── __init__.py
    │   │   ├── whisper.py           # ← asr_engine.py
    │   │   ├── sensevoice.py        # ← asr_sensevoice.py
    │   │   ├── funasr.py            # ← asr_funasr.py（facade）
    │   │   ├── funasr_nano.py       # ← asr_funasr_nano.py
    │   │   └── anime_whisper.py     # ← asr_anime_whisper.py
    │   └── vendor/
    │       └── funasr_nano/         # ← 根 funasr_nano/ 原样移入（第三方 vendored 代码）
    └── ui/
        ├── __init__.py
        ├── app_shell.py             # ← 根 app_shell.py
        ├── overlay.py               # ← subtitle_overlay.py
        ├── subtitle_window.py       # ← subtitle_window.py
        ├── subtitle_settings.py     # ← subtitle_settings.py
        ├── dialogs.py               # ← dialogs.py
        ├── log_window.py            # ← log_window.py
        ├── hotkeys.py               # ← hotkeys.py
        ├── settings_bridge.py       # ← settings_store.py 的 SettingsStore(QObject)（§4.4）
        └── panel/
            ├── __init__.py
            ├── panel.py             # ← control_panel.py 主类 + Tab 组装 + 信号（§4.5）
            ├── _tab_base.py         # 新增：TabBase 共享基类（自动保存防抖等）
            └── tabs/
                ├── __init__.py
                ├── vad_tab.py / translation_tab.py / style_tab.py
                ├── subtitle_tab.py / benchmark_tab.py / cache_tab.py
                └── changelog_tab.py
```

> 38 个第一方模块 + `funasr_nano/` 全部映射完毕，无遗漏。`i18n/` 数据目录与 `config.yaml` 保留在根——它们被启动脚本、release 打包和用户直觉共同依赖，移入包内只会增加路径噪音。

### 3.1 分层与依赖规则

层级自底向上：

| 层 | 允许依赖 | 禁止 |
|----|---------|------|
| `core/` | 标准库、第三方；core 内部互引 | `PyQt6`；`ui/`、`asr/`、`audio/`、`modeling/` |
| `modeling/` | `core`（仅 paths 等） | `PyQt6`；`ui/`、`asr/`、`audio/` |
| `audio/` | `core` | `PyQt6`；`ui/`、`asr/`、`modeling/` |
| `asr/`（protocol/worker/client/controller/remote） | `core`、`modeling` | `PyQt6`；`ui/` |
| `asr/engines/*` | `asr.protocol`、`core.i18n`、`modeling`、`asr.vendor` | `PyQt6`；`ui/`；`core.translator`、`core.pipeline` |
| `ui/` | 所有下层（core/modeling/audio/asr 的 controller 侧） | `asr.engines.*`、`asr.worker`（GUI 进程不加载引擎——既有硬约束） |
| `app.py`（组合根） | 所有层 | 被其他模块反向 import |
| 根 `main.py`（shim） | `modeling.manager`、`app` | — |

**全局禁令**：除 `main.py` 外，任何模块不得再依赖"torch 必须先于 PyQt6"的导入顺序（由 shim 一次性保证）；根目录除 `main.py` 外不得新增 `.py` 模块。

### 3.2 强制手段：架构守卫测试

新增 `tests/test_architecture.py`（纯 AST 扫描，零第三方依赖）：

1. 逐文件解析 `import`/`from`，按上表校验层级违规；
2. 断言根目录模块白名单 == `{"main.py"}`；
3. 断言 `livetranslate/` 内所有 `__init__.py` 为空（防止隐式 import 级联）；
4. 断言只有 `main.py` 出现 `import torch` 且位于 `PyQt6` 导入之前。

> 若未来需要更丰富的规则（例如依赖图可视化、契约级检查），可换用 import-linter；现阶段手写守卫更透明、无新增依赖。

---

## 4. 关键机制设计

### 4.1 统一路径锚点（`core/paths.py`）

新增 `livetranslate/core/paths.py`：

```python
from pathlib import Path
PROJECT_ROOT = Path(__file__).resolve().parents[2]   # livetranslate/core/paths.py → 仓库根
```

收拢现有 10 处位置耦合：

| 位置 | 现状 | 改为 |
|------|------|------|
| `i18n.py:7` | `Path(__file__).parent / "i18n"` | `PROJECT_ROOT / "i18n"` |
| `model_cache.py:25` | `DEFAULT_MODELS_DIR = Path(__file__).parent / "models"` | `PROJECT_ROOT / "models"` |
| `model_manager.py:65` | `APP_DIR = Path(__file__).parent` | `APP_DIR = PROJECT_ROOT` |
| `control_panel.py:55` | `SETTINGS_FILE = Path(__file__).parent / "user_settings.json"` | `PROJECT_ROOT / "user_settings.json"` |
| `control_panel.py:1030` | `Path(__file__).parent / "transcripts"` | `PROJECT_ROOT / "transcripts"` |
| `dialogs.py:706` | `_I18N_DIR = Path(__file__).parent / "i18n"` | `PROJECT_ROOT / "i18n"` |
| `main.py:76/147/184` | logs / config.yaml / transcripts | `PROJECT_ROOT / ...` |
| `subtitle_window.py:49` | `Path(__file__).parent / p` | `PROJECT_ROOT / p` |
| `subtitle_settings.py:34` | `_PROJECT_DIR = Path(__file__).parent` | `PROJECT_ROOT` |
| `torch_env.py:22` | `Path(__file__).parent / ".venv" / ".torch-index"` | `PROJECT_ROOT / ".venv" / ".torch-index"` |
| `asr_funasr_nano.py:15` | `dirname(__file__) / "funasr_nano"` | `Path(__file__).parent / "vendor" / "funasr_nano"`（包内相对，不用 PROJECT_ROOT） |

### 4.2 ASR 子进程可导入性（spawn）

现状：`asr_client.py:8` 顶层 `from asr_worker import worker_main`，`Process(target=worker_main)`。Windows spawn 会按引用重新解析模块路径，且 multiprocessing 会把父进程 `sys.path` 复制给子进程。

迁移后：

- `asr/client.py` 顶层改为 `from livetranslate.asr.worker import worker_main`——**必须保持顶层导入**（不要改成函数内延迟导入，spawn 按引用 pickle 目标函数时需要它在模块命名空间可解析）；
- `asr/worker.py` 的引擎加载**继续保持函数内延迟导入**（现状即如此），仅把路径改为 `livetranslate.asr.engines.whisper` 等——保证 worker 进程启动时不加载无关引擎；
- 硬验证门：`tests/asr/test_worker.py` 中已有的真实 spawn 往返测试（L139-175）必须在新路径下通过。

### 4.3 入口 shim 与导入顺序咒语

根 `main.py` 收窄为唯一 shim（约 20 行），`torch`-before-`PyQt6` 顺序只在这里保证：

```python
"""LiveTranslate - Phase 0 Prototype (entry shim)."""
from livetranslate.modeling.manager import apply_cache_env

apply_cache_env()                 # 必须在 import torch 之前
import torch                      # noqa: F401  # 必须在 PyQt6 之前（DLL 冲突）

from livetranslate.app import main

if __name__ == "__main__":
    main()
```

收益：`start.bat`、`update.bat`、`release_templates/start.bat.tpl` 全部继续执行 `uv run main.py`，**零改动**；`app.py` 及以下所有模块从此可以自由按字母序导入 Qt，E402 豁免可以收窄到 shim 一处。

### 4.4 settings 拆分（顺带消灭 P2 渗漏）

现状 `settings_store.py` 混合了纯持久化函数与 Qt 信号对象。拆为：

- `core/settings.py`：`load_settings_from()` / `save_settings_to()`（原子写）+ 新增公共 `load_user_settings()` / `save_user_settings()`（含 `migrate_funasr_settings` 调用与 `SETTINGS_FILE` 常量）——**无 Qt**；
- `ui/settings_bridge.py`：`SettingsStore(QObject)` 原样保留，内部调用 `core.settings` 的纯函数。

调用点更新：`main.py` 与 `dialogs.py` 改从 `core.settings` 用公共加载函数（**替换对 `control_panel._load_saved_settings` 的私有访问**）；`control_panel.py` 从 `ui.settings_bridge` 导入 `SettingsStore`。删除 `control_panel.py` 顶部的 legacy helper（`_load_saved_settings`/`_save_settings`）。

### 4.5 control_panel Tab 拆分

实测共享机制：`SettingsStore` 生命周期、`_auto_save()`/`_do_auto_save()` 300ms 防抖、QDoubleSpinBox 圆整保存、`_apply_settings()` 分发、8 个 `pyqtSignal`。

拆分方案（只动结构、不动行为）：

- `ui/panel/panel.py`：保留 `ControlPanel` 类——信号定义、`SettingsStore` 生命周期、`QTabWidget` 组装、`apply_settings()` 分发；
- `ui/panel/_tab_base.py`：新增 `TabBase(QWidget)`——持有 `self.panel` 引用，提供防抖自动保存与圆整 helper；
- 每个 `_create_xxx_tab()` 方法体 → `tabs/xxx_tab.py` 的 `XxxTab(TabBase)` 类，`ControlPanel.__init__` 中改为 `tabs.addTab(VadTab(self), ...)`；
- 跨 Tab 通信继续走 `ControlPanel` 的现有信号，不引入新机制（例如 `model_changed`、`reset_positions` 保持原样）；
- `ModelEditDialog` 留在 `ui/dialogs.py` 不动（translation_tab 引用它）。

验收：由于当前没有 UI 自动化测试，本步需一份手动 smoke 清单（见 Phase 3 gate）。

### 4.6 AudioBackend 接缝（Phase 1 预留，Phase 6 实施）

在 `audio/capture.py` 内定义后端协议，为 C++ Tap Filter 铺路：

```python
class AudioBackend(Protocol):
    def start(self) -> None: ...
    def stop(self) -> None: ...
    def list_devices(self) -> list[DeviceInfo]: ...
    def switch_device(self, device_id) -> None: ...
    def read_chunk(self) -> np.ndarray: ...   # float32, 16k mono
```

现状 `AudioCapture` 改名为 `WasmAudioBackend`（对外可保留 `AudioCapture = WasmAudioBackend` 别名避免涟漪改动）。Phase 1 落地时：`native/` 构建产物（DLL/pyd）→ `audio/tap_backend.py` 实现同一协议 → `pipeline.py` 注入。本方案 Phase 6 只做协议抽取与 `native/` 目录占位，不实现 C++。

---

## 5. 分阶段实施计划

> 每阶段独立 commit（用 `git mv` 保留历史）、独立验收门；任一 gate 失败直接 revert 该 commit，不影响后续。

### Phase 0 —— 依赖方向净化（不动目录结构）｜约 0.5 天

1. `LANGUAGE_DISPLAY` 从 `translator.py` 移入 `i18n.py`（与 `LANGUAGES` 相邻）；`translator.py` 改为 `from i18n import LANGUAGE_DISPLAY` 并保留 re-export 兼容；`asr_engine.py:14`、`control_panel.py:1317` 改从 `i18n` 导入。
2. `settings_store.py` 新增公共 `load_user_settings()`/`save_user_settings()`；`main.py` 与 `dialogs.py` 改用它，弃用 `control_panel._load_saved_settings`（legacy helper 保留至 Phase 3 删除）。
3. 处理 `asr_worker.py:155-163` 死代码：确认原意（`torch.cuda.empty_cache()` 应在 transcribe 后调用还是删除），修复后提交。

**Gate**：`uv run pytest tests/` 全绿 + `uv run ruff check .` 全绿。

### Phase 1 —— 建包骨架 + 迁移核心层（core / modeling / audio）｜约 1 天

1. 创建 `livetranslate/` 与各子包目录，所有 `__init__.py` 为空；新增 `core/paths.py`。
2. `git mv` 迁移：`i18n`、`segment_text`、`theme`、`transcript_writer`、`pipeline`、`translator`、`benchmark`、`torch_env` → `core/`；`model_registry`/`model_cache`/`model_manager` → `modeling/`；`audio_capture`、`vad_*` → `audio/`、`audio/vad/`。
3. 更新全部内部导入（含暂未移动的 `main.py`、`control_panel.py`、`dialogs.py`、`asr_*` 对它们的引用）。
4. 按 §4.1 修正表替换 10 处路径锚点。
5. 可选清理：`modeling/manager.py` 的向后兼容 re-export 面——包内调用点全部直连 `registry`/`cache` 后可删除。
6. 迁移测试：`tests/core/`、`tests/modeling/`、`tests/audio/`，import 改新路径。

**Gate**：`pytest` 全绿（asr 测试仍走旧路径，不受影响）+ `ruff` 全绿。

### Phase 2 —— 迁移 ASR 层（含 spawn 硬验证）｜约 1 天

1. `git mv`：`asr_protocol`/`asr_worker`/`asr_client`/`asr_controller`/`asr_remote` → `asr/`；`asr_engine`/`asr_sensevoice`/`asr_funasr`/`asr_funasr_nano`/`asr_anime_whisper` → `asr/engines/`。
2. `funasr_nano/` → `asr/vendor/funasr_nano/`；`_NANO_DIR` 同步（§4.1）。
3. `client.py` 顶层导入与 `worker.py` 惰性导入路径更新（§4.2）。
4. 迁移测试 → `tests/asr/`；**spawn 往返测试是硬 gate**。

**Gate**：`pytest` 全绿（重点 spawn 往返 + 控制器状态机测试）+ `ruff` + 手动验证一次真实 ASR 引擎切换（funasr ↔ whisper）。

### Phase 3 —— 迁移 UI 层 + settings 拆分 + Tab 拆分｜约 1.5-2 天

1. `git mv`：`app_shell`、`dialogs`、`hotkeys`、`log_window`、`subtitle_overlay`/`subtitle_window`/`subtitle_settings` → `ui/`。
2. 执行 §4.4 settings 拆分；删除 `control_panel.py` legacy helper。
3. 执行 §4.5 Tab 拆分（本阶段工作量主体）。
4. 迁移 `tests/ui/test_hotkeys.py`。

**Gate**：`pytest` + `ruff` + 手动 smoke 清单：
- 7 个 Tab 全部打开无异常；各控件 300ms 防抖自动保存生效；
- 样式预设切换、字幕窗口设置、ModelEditDialog 编辑当前模型即时生效；
- 托盘菜单、热键、Overlay/字幕窗口/面板三端同步正常。

### Phase 4 —— 入口与外围模块｜约 0.5 天

1. `main.py` 主体 → `livetranslate/app.py`（`MainApp`、`create_app_icon`、`setup_logging` 等原样搬移）；根 `main.py` 改为 §4.3 shim。
2. `asr_server.py` → `server/asr_server.py`（`REMOTE_ASR.md` 的启动命令同步更新）。
3. `test_audio.py` → `scripts/test_audio.py`。
4. `build_release.ps1` DropList 更新：`test_audio.py` → `scripts/test_audio.py`（`git archive` 自动包含所有子目录，其余无需改）。

**Gate**：`uv run main.py` 冷启动 + 一次完整 `build_release.ps1` 构建 + 解压冒烟（确认 `livetranslate/`、`i18n/`、`server/` 都在 zip 内、`uv run main.py` 可运行）。

### Phase 5 —— 架构守卫与文档｜约 0.5 天

1. 新增 `tests/test_architecture.py`（§3.2）。
2. `pyproject.toml`：`[tool.ruff] exclude = ["funasr_nano"]` → `["livetranslate/asr/vendor/funasr_nano"]`；E402 收窄为 `per-file-ignores` 只豁免 `main.py`。
3. 重写 `CLAUDE.md` 架构章节为新目录结构；`README`/`README_zh.md`/`REMOTE_ASR.md` 路径更新。
4. CI 无需改动（`ruff check .` 与 `pytest tests/` 依旧有效，守卫测试随 pytest 自动运行）。

**Gate**：CI 全绿。

### Phase 6 —— 前瞻预留（可选，可延后到 Phase 1 立项时）｜约 0.5 天

1. 创建 `native/` 目录 + `native/README.md`（约定 CMake/vcpkg 构建、产物放置、与 Python 的绑定方式）。
2. 执行 §4.6：`AudioBackend` 协议抽取（`AudioCapture` 保留别名）。

---

## 6. 测试迁移映射（16 个文件全量）

| 原路径 | 新路径 |
|--------|--------|
| `tests/test_asr_controller.py` | `tests/asr/test_controller.py` |
| `tests/test_asr_protocol.py` | `tests/asr/test_protocol.py` |
| `tests/test_asr_worker.py` | `tests/asr/test_worker.py` |
| `tests/test_hotkeys.py` | `tests/ui/test_hotkeys.py` |
| `tests/test_model_cache.py` | `tests/modeling/test_cache.py` |
| `tests/test_model_registry.py` | `tests/modeling/test_registry.py` |
| `tests/test_pipeline.py` | `tests/core/test_pipeline.py` |
| `tests/test_segment_text.py` | `tests/core/test_segment_text.py` |
| `tests/test_settings_store.py` | `tests/core/test_settings.py`（拆分后覆盖纯持久化部分） |
| `tests/test_startup_environment.py` | `tests/core/test_startup_environment.py` |
| `tests/test_theme.py` | `tests/core/test_theme.py` |
| `tests/test_torch_env.py` | `tests/core/test_torch_env.py` |
| `tests/test_translator_pure.py` | `tests/core/test_translator_pure.py` |
| `tests/test_translator_thinking.py` | `tests/core/test_translator_thinking.py` |
| `tests/test_vad_segmenter.py` | `tests/audio/test_vad_segmenter.py` |
| `tests/test_requirements.py` | `tests/test_requirements.py`（不动） |
| —（新增） | `tests/test_architecture.py` |

`pyproject.toml` 的 `pythonpath = ["."]` 保持不变（`livetranslate/` 位于根目录，根在 sys.path 上即可导入）。

---

## 7. 风险登记册与回滚策略

| ID | 风险 | 缓解措施 | 验证点 |
|----|------|---------|--------|
| R1 | spawn 子进程找不到 `worker_main` 新路径 | 顶层导入保留 + sys.path 由 spawn 复制（根目录在路径上） | `tests/asr/test_worker.py` 真实 spawn 往返 |
| R2 | `__file__` 路径漂移导致模型/配置/日志写到错误位置 | §4.1 单锚点收拢，全部 10 处一次修正 | 启动后核对 `models/`、`logs/`、`user_settings.json` 位置 |
| R3 | torch-before-PyQt6 顺序被破坏 | 顺序只存在于根 shim；守卫测试断言唯一性 | 冷启动无 DLL 冲突 |
| R4 | `funasr_nano` chdir 行为受影响 | chdir 目标是模型目录而非 vendor 目录；`_NANO_DIR` 同步更新 | funasr nano 引擎切换实测 |
| R5 | release zip 丢文件 | `git archive` 自动含子目录；DropList 更新后构建验证 | Phase 4 构建冒烟 |
| R6 | 包名与运行时目录冲突 | 命名 `modeling` 不用 `models`；根目录白名单断言 | 守卫测试 |
| R7 | UI Tab 拆分引入行为回归 | 只动结构不动逻辑 + 手动 smoke 清单 | Phase 3 gate |

**回滚**：每 Phase 一个 commit，`git revert` 即可整体回退；`git mv` 保留文件历史；迁移期间新旧路径并存（根模块未移动前继续可导入），任何中间状态都可运行测试。

---

## 8. 工作量估算

| 阶段 | 内容 | 估算 |
|------|------|------|
| Phase 0 | 依赖方向净化 | 0.5 天 |
| Phase 1 | 骨架 + core/modeling/audio | 1 天 |
| Phase 2 | ASR 层 | 1 天 |
| Phase 3 | UI 层 + settings 拆分 + Tab 拆分 | 1.5-2 天 |
| Phase 4 | 入口 + 外围 + release 验证 | 0.5 天 |
| Phase 5 | 守卫 + 文档 + 配置 | 0.5 天 |
| Phase 6（可选） | native 预留 + AudioBackend | 0.5 天 |
| **合计** | | **约 5-6 个工作日** |
