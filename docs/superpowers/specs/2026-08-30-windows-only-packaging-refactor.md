# LiveTranslate Windows-Only 打包与首启补全重构方案（Design Spec）

- **日期**：2026-08-30
- **范围**：产品收敛为 Windows 10/11 单平台；打包流水线重做为"单一安装版 + 单一 Inno 更新桥"；首次运行依赖补全收敛为"首启向导 + 引擎装态窗"两门；一并修掉审查确认的缺陷。
- **前置阅读**：`docs/development/runtime-dependency-plan.md`（SelfServe 与 on-demand 引擎背景）、`docs/development/重做执行计划.md`（§3/§4 技术规格）。
- **决策记录**：
  - 【用户拍板】不再支持 Windows 以外平台（无设备可测试），删除全部跨平台代码/文档/CI。
  - 【用户拍板】分发形态 = **仅安装版 `setup.exe`**（Inno per-user），砍掉便携版与其 sidecar 换血机制，更新统一走 Inno `/VERYSILENT` 静默重装。
  - 【用户拍板】首次运行 = **装完引擎才进主界面**（保留完整性门控），但收敛为两门：首启向导 → 引擎装态窗。
  - 【用户拍板】引擎变体（cpu/cu126/cu128）**保留手动切换/重装**，但默认自动检测、用户不必理解变体概念。

---

## 1. 概述与目标

把当前"多平台 × 可变体 × 多分发形态 × 双实现 CI"重构为一条**单一、确定、低心智负担**的 Windows 流水线：

- **开发→产出**：一个脚本 `package_windows.ps1`，CI 直接调用它（终结"ps1 与 CI 双实现漂移"）。
- **用户→首达可用**：安装 → 首启向导（语言/翻译）→ 引擎装态窗（自动检测变体/真进度/可切/可重试）→ 主界面。
- **维护→发布**：单机一键打包 + 单腿 CI + 单一 Inno 更新桥；把"必须手同步的约束"变成可执行测试。

**非目标**：不做 macOS/Linux、不做便携版、不做 web installer、不做离线完整版、不做 Sparkle/AppImageUpdate。

---

## 2. 现状痛点（审查确认）

| # | 痛点 | 依据 |
|---|---|---|
| P1 | `release.yml` 用 bash 重写 Windows 腿，与 `package_windows.ps1` 双实现 → uv pin / python copy / ISCC / sha256 四处可静默分叉；header "no divergence" 不实 | build 审查 |
| P2 | 6 条"手同步不变式"仅靠记忆：uv 0.12.5 三处、CPython glob 须匹配 `uv_runner.bundled_python`、requirements 须在 spec 前、`installer.iss` UTF-8 BOM、per-user + data 隔离、`tools\{uv,python}` 四处 | build 审查 |
| P3 | 首次运行 4 门串行（单实例/商务向导/下载向导/引擎安装），任一取消=静默退出，用户看不到任何界面 | first-run 审查 |
| P4 | **needs-extras 循环**（真 bug）：`availability.engine_status()` 在 GUI 进程用 `find_spec`，而 GUI 进程拿不到变体 site-packages（只注入 worker）→ 即使装好仍报"需安装"→ 反复重建装"variant already installed" | engine-ui 审查 |
| P5 | **dev 一键安装坏**（真 bug）：`['uv','sync'] + ['--extra engine-whisper']` 单 token 带空格 → uv(clap) 报未知选项 | engine-ui 审查 |
| P6 | `uv_runner` 冻结缺 python 分支 `raise` 但**不** `abort_install` → 卡 `state=installing`，本次运行重试被 in-flight 守卫阻断（须重启 recover） | engine-install 审查 |
| P7 | `engine_runtime.py` docstring 谎称 `.complete` 文件标记，实际只有 meta 布尔（无文件、不重 probe） | engine-install 审查 |
| P8 | `cu128` 在 `VARIANTS` 但 torch 未发布 → 永远软跳过（仅 WARNING），静默缺口 | build 审查 |
| P9 | 面板引擎安装无进度（`runtime_progress` emit 无 consumer）、无取消；`download_gb` 显示的是模型大小非安装占量 | engine-ui 审查 |
| P10 | 引擎变体概念（cpu/cu126/cu128、active、complete、8 个有效状态）对用户暴露过多 | engine-install 审查 |
| P11 | 跨平台复杂度：platform 分发链、audio 3 后端、ASR darwin 条目、CI 3 腿、更新 3 桥——全是用户不需要的死代码 | 删除面研究 |

---

## 3. 目标架构

```
[开发者]  uv sync --group dev
              → build_runtime_variants.py        (requirements 进包，spec 前；软跳过 variant)
              → pyinstaller livetranslate.spec   (base only onedir)
              → 捆绑 tools\uv.exe + tools\python
              → iscc installer.iss               (per-user setup.exe)
              → 冻结 --smoke → sha256
      （单一 package_windows.ps1；release.yml 直接调它）

[用户]    LiveTranslate-setup.exe → %LOCALAPPDATA%\Programs\LiveTranslate
          {app}\app {app}\data {app}\tools\{uv,python}
   首次打开:
     ① 首启向导(语言 + 翻译模型)            —— 非空即拒绝→退出
     ② 引擎装态窗(自动检测变体, 真进度, 可切/可重试) —— 装完才进；允许"跳过/稍后"作为显式按钮
     ③ 主界面(Overlay/SubtitleWindow/Panel/tray) + _deferred_init + on_start
[更新]   拉 latest.json → Ed25519 验签 → semver 比对 → 下载新 setup.exe → 运行 /VERYSILENT → 重启
          (唯一更新桥 = Inno 静默重装；删 sidecar 换血)
```

分层硬规则不变：`core`/`modeling`/`audio`/`asr` 不 import Qt；`platform` 不 import ui/asr.engines；`window.py` 是唯一可 import Qt 的 platform 模块；`asr/engines` 只被 worker 加载。

---

## 4. 打包流水线重构

### 4.1 `scripts/package_windows.ps1`（保真 + 强化）
- 单安装版步骤收敛为 **9 步**：sync → requirements → main spec → tools\uv → tools\python → ISCC → iscc → smoke → hash（删除原 sidecar 与 portable 步骤），保留 `-SetupOnly`（只出安装器）。
- 头部注释改为 Windows-only 单一形态。
- **强化（机器化）**：
  - uv 版本提为脚本开头的常量，`release.yml` 经环境变量注入，`tests` 断言二者一致。
  - `build_runtime_variants.py` 保持在 main spec 前，且加一个**可执行守护**（见 §9）。
  - uv 下载换用 `Get-RemoteFile` 的 `MinBytes` 校验（堵截断）。
  - `cu128`：从 `VARIANTS` 移除，或仅在 resolve 探测成功时输出（消除静默缺口）。

### 4.2 `packaging/installer.iss`
- 保持 per-user（`PrivilegesRequired=lowest`、`{localappdata}\Programs`）、UTF-8 带 BOM、`[Code]` PascalScript、`deletedata` 任务与 `CurStepChanged/CurUninstallStepChanged`（数据隔离保留）。
- **无 `[Components]` 段**（引擎 on-demand，已在上次改动确认）。
- 更新桥就绪：`/VERYSILENT` 静默重装（单安装版唯一更新路径）。

### 4.3 更新体系统一
- `core/updater.py`：`platform_tag()` 恒 `'win32'`；`apply` 改为"下载新 setup.exe → 以 `/VERYSILENT /SUPPRESSMSGBOXES` 启动 → 退出主程序 → Inno 完成重装并重启"。
- **删除** `updater/swap.py`、`updater/__main__.py`、`packaging/sidecar.spec`（sidecar 换血机制整体退役）；相应 `swap` 相关测试删除。
- `packaging/latest.json`：资产仅 `win32`（删除 `win32-portable` 键——便携版已退役）。

### 4.4 CI
- `release.yml`：矩阵塌缩为单 `windows-latest` 腿；**Windows 附加步骤改为 `pwsh -File scripts/package_windows.ps1`**（删除 9 步 bash 重写）；删 `macOS DMG`/`Linux AppImage` 步骤；`build_latest_json` 只传 `win32` 资产；signed 密钥仅保留 `WINDOWS_CERT_PFX` 与 `UPDATE_ED25519_PRIVATE_KEY`。
- `ci.yml`：单 `windows-latest` 腿（sync + pytest + ruff）；删 `if: matrix.os == 'windows-latest'` 门槛（恒真则拍平）。

---

## 5. 首次运行补全重构

### 5.1 门 ① 首启向导（合并）
- 把 `BusinessWizardDialog` 与 `SetupWizardDialog` 合并为**一个** `FirstRunWizard`（语言 → 翻译模型），取消在一页内完成，不再有两个 exec() 往返。
- 下载/代理等高级项收进"进阶"折叠，用默认值，普通用户无需触碰。
- 结果写入 settings：`asr_language`/`target_language`/`models`/`active_model`；**只保留一条写入路径**（`save_first_run(answers)`，由向导调用一次，删除 `main()` 里第二次 merge+save）。

### 5.2 门 ② 引擎装态窗（装完才进，用户已选）
- 独立模态窗 `EngineBootstrapDialog`（重写自 `RuntimeInstallDialog`，取代现状嵌入下载向导内的模型下载 + 独立 `RuntimeInstallDialog` 的两段式）：
  - **默认自动检测变体**（`detect_variant()`，nvidia-smi 驱动号：≥570→cu128、≥560→cu126、否则 cpu），但顶部展示当前变体 + "切换"下拉（保留手动切换/重装，但默认无感）。
  - **真进度条 + 可取消/可重试**：把 `uv_runner.install_variant` 的 `progress_cb` 接进 Qt 信号（修 P9），失败给 retry + 诊断（网络/磁盘/校验）。
  - **"装完才进"是唯一主路径**（你已选）：成功装完并激活变体才进主界面；失败仅提供**重试**或**退出（exit 0，干净退出不写半截 settings）**，不提供"跳过继续用"。装态窗退出后可从识别页重新拉起。
  - 引擎 + 模型一并处理（`setup_silero + download_asr` 移进这里，含进度）。
- 门控由 `_SMOKE` 统一关断（非交互跳过 + 10s 自动退出不变）。

### 5.3 修 needs-extras 循环（P4，关键）
- **根因**：`availability.engine_status()`（GUI import-spec）与 `engine_runtime.active_variant()`（venv 存在性）两套独立判断，GUI 进程看不到变体 site-packages。
- **修法**：对 venv-backed 引擎（whisper/funasr/anime-whisper），面板 status 与 `needs-extras` 判定改为主参考 `engine_runtime.active_variant()`（装好 = active 且 variant_dir 存在），`find_spec` 探测仅用于 `available/not-implemented/unsupported` 等与 venv 无关的分类。装态窗完成后 active_variant 已置，面板立即显示可用，不再反复要求重建装。
- 顺带统一：变体 `variant_site_packages` 由 `uv_runner.venv_python` 的 `os.name` 分支派生（消除 P11-linux 布局硬编码）。

### 5.4 修复清单
| 引用 | 修法 |
|---|---|
| P5 | `['uv','sync','--extra',e]`（换 `--extra=<e>` 亦可） |
| P6 | 冻结缺 python 分支补 `er.abort_install(variant)` 再 raise |
| P7 | 改 docstring 为"completeness 是 meta 布尔"（或真写 `.complete` 文件并 probe） |
| P8 | `cu128` 移出 `VARIANTS` 或探测成功才输出 |
| P9 | 接 `runtime_progress`，面板安装加取消/进度 |
| P10 | 默认自动检测；变体切换/重装收进"高级/识别页"入口，初装不暴露概念 |

---

## 6. 完整删除面清单

### 6.1 源码删除（Windows-only）
| 文件 | 理由 |
|---|---|
| `src/livetranslate/platform/hotkey_backends/{macos,x11,unavailable}.py` | Carbon / X11 / 兜底后端 |
| `src/livetranslate/platform/system_backends/{macos,linux,unavailable}.py` | LaunchAgent / XDG / 兜底 |
| `src/livetranslate/platform/permission_backends/`（整个目录） | macOS 是唯一权限平台；无门控平台后返回 `NullPermissionStatus` |
| `src/livetranslate/platform/session.py` | `is_wayland_session()` 恒 False |
| `src/livetranslate/audio/backends/{coreaudio,pipewire}.py` | macOS / Linux 采集 |
| `src/livetranslate/asr/registry.py` 中 `mlx-whisper`、`whisper-cpp` 条目 | darwin 专属 / 死桩；`recommend_engine` 删 darwin/linux 分支仅剩 win32 一行 |
| `src/livetranslate/updater/{swap,__main__}.py` | sidecar 换血退役 |
| `src/livetranslate/asr/availability.py` 中 `engine-mlx` 探测 | 随 mlx-whisper 删除 |

### 6.2 源码修改
| 文件 | 改动 |
|---|---|
| `platform/registry.py` | 删 `sys.platform` 分发链，`create_hotkey_backend()`/`create_system_integration()` 直接返回 Win32 实例 |
| `platform/permission_registry.py` | 无条件返回 `NullPermissionStatus()` |
| `platform/hotkey_backends/win32.py` | 硬编码 `ctypes.windll.user32`，删 `_WINDOWS` 守卫 |
| `platform/system_backends/win32.py` | 删 `lock_path` 参（跨平台构造遗留） |
| `platform/window.py` | 删非 win32 分支：click-through 仅 ctypes、`prefers_reduced_motion` 仅 SPI、删 `wayland_positioning_supported` 与死 `raise_for_fullscreen_overlay` |
| `core/systeminfo.py` | `detect_variant` 删 darwin 分支、`detect_accelerator` 删 metal/linux、`_cuda_linux` 删 |
| `core/updater.py` | `platform_tag()` 恒 `win32`；`apply` 改为 Inno `/VERYSILENT` |
| `ui/platform_notes.py` | 删整个 wayland 块 |
| `ui/app_shell.py` | 删两个 `wayland_positioning_supported()` 门包装 |

### 6.3 构建/CI/打包删除
`scripts/package_macos.sh`、`scripts/package_linux.sh`、`scripts/build_portable.py`、`packaging/sidecar.spec`；`release.yml` macos/linux 腿与步骤、`ci.yml` macos/linux 腿；`build_latest_json`/`latest.json` 的 darwin/linux 资产。

### 6.4 依赖/标记删除（pyproject）
`engine-mlx` extra、`engine-whispercpp` extra、`platform` pytest marker、mypy override `platform.permission_backends.macos`、mypy 第三方 no-stub `AVFoundation`/`miniaudio`、`engine-cuda` 的 `sys_platform != 'darwin'` 标记、`PyAudioWPatch` 的 win32 标记（可选）。

### 6.5 测试删除/修改
- **删**：`tests/platform/{test_macos_hotkey_tables,test_x11_hotkey_tables,test_session}.py`、`tests/audio/{test_coreaudio_tiers,test_coreaudio_lazy,test_pipewire_logic}.py`、`tests/core/test_updater_swap.py`（sidecar 退役）。
- **改**：`test_click_through.py`（去 `_non_win32` fixture）、`test_platform_notes.py`（去 wayland）、`test_general_tab.py`（平台 note 键）、`test_i18n.py`（去 `err_*` 平台键）、`test_systeminfo*.py`（去 darwin/linux）、`test_registry.py`/`test_availability.py`（去 mlx/whisper-cpp/darwin）、`test_updater.py`（`platform_tag == 'win32'`）。

### 6.6 文档删除/修剪
- **删**：`docs/checklists/{g3-macos,g4-linux}.md`、`docs/platform/{macos,linux}.md`。
- **修剪**：`CLAUDE.md`（§1 平台成熟度、§2 目标平台、§11 引擎矩阵 mlx/whisper-cpp、§12 更新桥、§13 平台差异降级、§15 三平台矩阵、§16 g3/g4）、`README.md`/`README_en.md`（平台声明/badges）、`mkdocs.yml`（平台指南与验收清单导航）、`docs/index.md`、`docs/guide/{quickstart,hotkeys-and-tray,faq}.md`、`docs/release.md`（Apple secrets、三平台冒烟）、`docs/development/{updater.md 等}`。
- **保留为历史记录（不回写）**：`docs/development/重做执行计划.md`、`完全重做分析报告.md`、`REVIEW整改方案.md`、`改造执行手册.md`、`runtime-dependency-plan.md`、`dependency-distribution.md`——只改其中"声称当前跨平台"的措辞。

---

## 7. 测试守护（机器化手同步约束）

| 守护 | 断言 |
|---|---|
| uv-pin 一致性 | `package_windows.ps1`/`release.yml`/测试三处 uv 版本一致（读常量） |
| requirements-before-spec | 打包入口在 `build_runtime_variants` 后才调 spec；或守护 `runtime/requirements/*.txt` 存在且非空 |
| 变体完整性 | `active` 必指向 `complete` 的变体；`variant_dir().exists()` 复核 |
| settings 单一写入 | 首启向导只走 `save_first_run()` |
| `_SMOKE` 门控 | 每个交互对话框都带 `_SMOKE` 关断（`run_if_interactive` helper） |
| 架构硬规则 | 现有 `test_architecture.py` 保留（AST 扫描） |

---

## 8. 实施路径（Phase A–D，每阶段独立可回滚 + 质量门）

### Phase A — Windows-only 死代码删除（纯删，风险最低）
1. 删 §6.1/§6.3 源码与脚本；改 §6.2 源码（registry/systeminfo/window/updater/platform_notes/app_shell）。
2. 删 §6.4 依赖标记、§6.5 测试；改 `ci.yml`/`release.yml` 单腿。
3. 验收：`ruff`/`mypy`/`pytest` 全绿；无 `macos`/`linux`/`wayland`/`darwin` 残留引用。

### Phase B — 打包流水线重构
1. 删 portable/sidecar（`sidecar.spec`、`swap.py`、`build_portable.py`），`package_windows.ps1` 去 sidecar/portable 步骤。
2. `release.yml` 改为调 `ps1`；机器化 pin 常量 + 守护（§7）。
3. 验收：本机跑一次 `package_windows.ps1` 产出安装包 + `--smoke` 通过；`release.yml` 语法校验。

### Phase C — 首启补全重构
1. 合并向导为 `FirstRunWizard` + 单一 `save_first_run`。
2. 重写 `EngineBootstrapDialog`（自动检测、真进度、可切/可重试；成功才进主界面）。
3. 修 P4–P10（needs-extras 循环、dev argv、abort、docstring、cu128、变体 UI）。
4. 验收：模拟首次运行（temp 数据根）走完"向导→装态窗→主界面"，smoke 不变；面板无 needs-extras 循环。

### Phase D — 文档同步
修剪 CLAUDE.md/README/mkdocs/docs；保留历史计划文档仅改"当前跨平台"措辞。验收：无平台残留表述；质量门全绿。

---

## 9. 风险与权衡

| 风险 | 应对 |
|---|---|
| 删除面大（~20 文件 + 13 测试 + CI 单腿） | Phase A 独立先行，每步质量门兜底；删除全部先呈现在本 spec（用户批准即授权） |
| 仅安装版缺失"免安装/U 盘"场景 | 用户已接受；如需可后补 portable 变体（但会引回 sidecar） |
| 引擎装态窗"装完才进"= 首次需联网且等待 | 你已选；失败可重试或干净退出（exit 0）+ 诊断信息，不静默卡死；装态窗可从识别页重新拉起 |
| 更新只用 Inno /VERYSILENT：无 sidecar 兜底 | 单安装器目标下唯一一条路；保留坏包回滚演练（`docs/release.md` 检查单） |
| `cu128` 移除后 N 卡新驱动用户装 cu126 | 保留"检测出一种 + 可手动切换"能力；驱动≥570 时提示可选 cu128（若未来 torch 发布） |

---

## 10. 最终验收标准

1. GUI 可启动（offscreen `--smoke` exit 0 + 日志 `Smoke OK`）。
2. `uv run ruff check .`、`uv run mypy src`、`uv run pytest tests/` 全绿。
3. `scripts/package_windows.ps1` 一键产出 `dist/LiveTranslate-<v>-setup.exe` + `--smoke` 通过；`release.yml` 单 Windows 腿语法正确。
4. 首次运行：向导 → 引擎装态窗（自动检测/真进度/可切/可重试）→ 主界面；面板不再出现"装好了仍提示安装"循环。
5. 更新：拉清单 → 验签 → Inno `/VERYSILENT` 重装（本机或 CI 验证）。
6. 仓库无 `macos`/`linux`/`wayland`/`darwin` 死代码引用；文档平台表述收敛为 Windows。
