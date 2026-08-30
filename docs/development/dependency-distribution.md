# 依赖管理与分发体验深度报告

> 状态：调研报告（2026 修订版）
> 范围：开发版依赖配置、冻结版打包链路、引擎/模型交付、跨平台安装包（Windows-only 决策前设想）、用户侧依赖管理 UX
> 面向：接手开发者、发布者、产品决策
> 结论导向：本文先给结论，再给证据；所有"现状"描述均标注代码出处，与代码不一致的文档以代码为准。
>
> 历史状态说明：2026-08-30 起项目只支持 Windows 10/11，本文为 Windows-only 决策之前的跨平台设想/历史分析报告，文中"现状/三平台/待真机验收"等描述未随该决策回写，仅作历史存档。
>
> 现状校准（2026-08-30 M-VENV）：报告 §5.2③ 的"内嵌 uv 运行时 venv"（ADR-007/SelfServe）已落地并成为唯一引擎分发形态。本文 §1 以下属历史分析；引擎路由与边界以 `scripts/build_runtime_variants.py`、`core/uv_runner.py` 与下方边界段为准。

---

## 引擎 venv 依赖边界（2026-08-30 M-VENV，现状权威段）

引擎 venv（端用户机由内嵌 uv 装入安装目录 `data\engines`）的内容由
`runtime/requirements/{cpu,cu126}.txt` 全权决定，两个文件均由
`scripts/build_runtime_variants.py` 用 `uv export --no-dev` 从项目导出：

- **边界 = 引擎 extras + 传递闭包**：`--extra engine-funasr --extra engine-whisper`
  选中两组引擎依赖，`--no-dev` 确保 `[dependency-groups] dev`（mypy/ruff/pytest/
  pre-commit/pyinstaller/pillow/silero-vad/onnx 等）被剔除——内嵌 uv 在用户机上
  直接 `uv pip install -r`，绝不能把开发工具链装进引擎 venv。
- **base 闭包保留冗余、并非移除**：`[project.dependencies]` 的闭包（numpy/
  onnxruntime/httpx/PyQt6…）结构上仍被 `uv export` 携带进这些文件；这是无害冗余
  ——worker 子进程本就继承冻结 base 环境，引擎 venv 不会再装一份。**不要声称
  base 闭包被移除**。
- **唯一真相源**：变体文件的精确内容 = `uv export` 输出（`[tool.uv.sources]`
  torch 索引、`[project.optional-dependencies]` 为本源），生成与校验共用同一脚本；
  校验咒语是 `tests/test_runtime_requirements.py`（DEV_DENY / hash / 变体名集合），
  发布侧 drift 门在 `.github/workflows/release.yml`（重新 export 后
  `git diff --exit-code -- runtime/requirements`）。

---

## 0. 结论先行

1. **"打不出 Windows 安装包"不是操作者的错，是链路本身未闭环。** （决策前）仓库里 macOS/Linux 都有一键打包脚本（`scripts/package_macos.sh`、`package_linux.sh`），唯独 Windows 没有；Inno Setup 编译器不在依赖里、没有自动安装步骤；`installer.iss` 注释自认"编译于 CI，未在本机构建过"。任何人按现有文档操作都会卡住。
2. **"完整包 = 应用 + 引擎"的交付机制（ADR-006 引擎包）两端都未实现。** 生产端（构建引擎包 zip 的脚本）不存在；消费端（冻结版下载解压）不存在——GUI 里"安装缺失依赖"按钮在冻结版被显式禁用（`vad_tab.py:404-408`），只留一个 tooltip 占位。因此当前冻结版用户选 funasr / faster-whisper 后**没有安装路径**。
3. **默认配置对多数用户是错的。** `pyproject.toml` 把 torch 硬路由到 PyTorch `cu126` 索引；README 的默认命令因此会让**没有 N 卡的用户下载约 3–4 GB 用不上的 CUDA 依赖**。CPU 变体要靠一长串 `--index ... --index-strategy unsafe-best-match` 黑话命令才能得到——这就是"接手配置有负担"的直接来源。
4. **你设想的方向（轻安装包 + 运行时拉依赖 + 国内/国际镜像 + 按硬件自适应 + 设置内可管理）方向正确、可实现**，且与仓库现有资产（模型下载对话框、缓存管理页、无 torch 加速器探测、引擎状态探测）高度契合。但正确落法是分三步：**先补断点（引擎包双端 + Windows 一键脚本）→ 再组件化安装器 → 远期再评估内嵌 uv 运行时 venv（ADR-007）**，而不是一步跳到"源码 + uv"形态——后者会让"首启离线可用"这一底线消失。
5. **目标体验一句话**：安装 1 分钟、首启 3 分钟出字幕；依赖像游戏客户端的资源一样——可见、可暂停、可删除、可换源；接手开发者一条命令进入开发态。

---

## 1. 现状地图：三条交付链

仓库实际存在三条并行的依赖交付链，普通用户和开发者都会撞上它们的交界处。逐一盘点（✅ 已实现 / 🔶 部分实现 / ❌ 缺失）：

### 链 A：开发版（uv workspace）

| 环节 | 状态 | 证据 |
|---|---|---|
| uv workspace 双包 + extras 分组 + lockfile | ✅ | `pyproject.toml`、`uv.lock` |
| 基础依赖刻意无 torch，测试守护 | ✅ | `pyproject.toml:11-14`、`tests/test_requirements.py` |
| CPU / CUDA 双变体 | 🔶 | 变体靠命令行 `--index` 覆盖，不是一等公民；lockfile 只有 cu126 一份 |
| torch 索引路由 | ✅（cu126）/ ❌（无镜像、无 cpu 默认） | `pyproject.toml:112-119` |
| 引擎安装按钮（开发版） | 🔶 | 跑裸 `uv sync`（`vad_tab.py:416-445`）：要求 PATH 里有 uv、cwd 是仓库根、失败只有 stderr 后 400 字符 |
| 文档命令 | 🔶 | README 只有两行命令；README 说 sensevoice-onnx"走 onnxruntime"，但实际前端 fbank 用 torchaudio（`sensevoice_onnx.py:44-45`、`pyproject.toml:83`），而 torchaudio 依赖 torch——**装该 extra 会经 cu126 索引拉 torch** |

### 链 B：冻结版（PyInstaller + 原生安装器）

| 环节 | 状态 | 证据 |
|---|---|---|
| 主应用 onedir spec（base 封闭、排除引擎） | ✅ | `packaging/livetranslate.spec` |
| sidecar（更新器）spec | ✅ | `packaging/sidecar.spec` |
| Windows 安装器（Inno，每用户、无 UAC、静默更新桥） | 🔶 | `packaging/installer.iss`；注释自认未本机构建过；**无 LicenseFile 页、无 Components 页** |
| 便携 zip | ✅ | `scripts/build_portable.py`；注意它期望 `dist/update_sidecar.exe`，而 sidecar.spec 注释写的是 `dist/update_sidecar/`——文档漂移 |
| macOS DMG / Linux AppImage+deb+rpm 脚本 | 🔶 | `scripts/package_macos.sh`、`package_linux.sh`（存在；签名 Secrets 门控、待真机验收） |
| **Windows 一键打包脚本** | ❌ | `scripts/` 下没有 `package_windows.*`；Windows 打包命令散落在 `release.yml`（bash 片段 + `choco install innosetup`），本机不可复现 |
| CI 打包 | 🔶 | `release.yml` 链路完整但从未首跑（G7 待执行）；`ci.yml` 三平台只跑 lockfile+lint，Windows 腿跑 pytest，**不跑 pyinstaller** |

### 链 C：引擎与模型（ADR-006 的领地）

| 环节 | 状态 | 证据 |
|---|---|---|
| 引擎注册表 + 平台/加速器推荐 | ✅ | `asr/registry.py` |
| 引擎状态探测（available / needs-extras / needs-model / unsupported） | ✅ | `asr/availability.py` |
| 无 torch 加速器探测（nvcuda.dll / nvidia-smi / procfs / Metal） | ✅ | `core/systeminfo.py` |
| 模型下载（进度/断点/取消/双 hub ms-hf） | ✅ | `ui/dialogs.py:327` `ModelDownloadDialog` |
| 模型缓存管理（占用/删除/打开目录） | ✅ | `ui/panel/tabs/cache_tab.py` |
| zip 下载→sha256→解压→回滚 的可复用机制 | ✅ | `core/updater.py:184-204`（应用更新器，不是引擎安装） |
| **引擎包 zip 生产端（构建脚本）** | ❌ | `scripts/` 无任何引擎包构建脚本；`release.yml` 无引擎包 job |
| **引擎包消费端（冻结版下载解压到"引擎区"）** | ❌ | 全 `src/` 无引擎区路径定义、无解压逻辑；`vad_tab.py:404-408` 按钮禁用 + tooltip 占位 |
| "引擎区"路径 | ❌ | `core/paths.py` 只有 models/transcripts/logs，没有 engines 目录 |

**一句话现状**：应用本体与模型链已闭环，**引擎交付链是断的**——设计（ADR-006）写进了文档，实现没有跟上。

---

## 2. 根因诊断：断点清单

按"谁被卡住"排序，每条给证据、影响、修复方向。

### 断点 1：Windows 打包无一键入口（卡住你本人的点）

- 证据：`scripts/` 只有 `package_macos.sh` / `package_linux.sh`；`CLAUDE.md §3` 的打包冒烟只写 `pyinstaller` 一步，不提 iscc、不提便携 zip、不提 sidecar。
- 影响：任何接手者在 Windows 上要自行拼出 4 步（base sync → 主 spec → sidecar spec → 装 iscc → iscc 编译 → build_portable），其中 iscc 的安装方式没有任何文档。
- 修复：新增 `scripts/package_windows.ps1`，一条命令完成全部步骤（iscc 缺失时自动下载 Inno Setup 便携 zip 或提示 winget 安装）。

### 断点 2：默认索引 = cu126，无 N 卡用户被默认命令惩罚

- 证据：`pyproject.toml:112-119` 将 torch/torchaudio 固定路由到 `download.pytorch.org/whl/cu126`；README 默认命令（`uv sync --extra engine-funasr --extra engine-whisper`）因此拉约 3–4 GB CUDA 依赖；CPU 变体需要 `--index` 覆盖 + `--index-strategy unsafe-best-match` 黑话。
- 影响：新手（无 N 卡的绝大多数人）第一次 sync 就下载巨大无用依赖或失败；国内网络下 download.pytorch.org 慢且不稳定。
- 修复方向：README 先问"有没有 N 卡"分流两条命令；中期把 CPU 变体做成 `uv sync --extra engine-cpu-default` 之类的默认项，或提供 `scripts/dev_setup.py` 交互式安装器。

### 断点 3：引擎包双端缺失（ADR-006 只有决策没有实现）

- 证据：见链 C 表格；`i18n/zh.yaml:516` 的 tooltip 文案"冻结版引擎以引擎包分发（ADR-006），随发布版本提供"——但发布侧（`release.yml`）没有任何引擎包产物。
- 影响：冻结版用户选 funasr/faster-whisper 后无安装路径（按钮禁用）；"完整带 CUDA 的安装包"因此无从谈起——**这是你前几轮问题的真正答案：不是方案难，是这个环节根本没写**。
- 修复：定义引擎区路径（如 `DATA_DIR/engines/<engine_id>/`）→ 写生产脚本（uv 在 CI 里把 extras 装进独立目录再 zip）→ 写消费端（复用 updater 的 zip 校验解压 + ModelDownloadDialog 的进度 UI）→ worker 启动时把引擎区 site-packages 注入 `sys.path`（GUI 进程仍不加载，架构红线不破）。

### 断点 4：sensevoice-onnx 的依赖口径在文档与代码间不一致

- 证据：`CLAUDE.md` 与 README 称"SenseVoice-ONNX 引擎走 onnxruntime、基础依赖即可跑"；但 `pyproject.toml:83` 的 `engine-sensevoice-onnx = ["torchaudio==2.11.0"]`，`sensevoice_onnx.py:44-45` 的前端 fbank 用 `torchaudio.compliance.kaldi`，而 torchaudio 依赖 torch（且 torch 被路由到 cu126）。`availability.py:25` 的探针也是 torchaudio。
- 影响：文档承诺的"base 装完即用"在代码上不成立；装这个 extra 会经 cu126 拉 torch，绕回断点 2。
- 修复方向：二选一——（a）用纯 numpy 实现 kaldi fbank（约 200 行，彻底去 torchaudio，保住"base 可离线出字幕"底线，推荐）；（b）接受 torchaudio 依赖并如实改文档。

### 断点 5：开发者命令矩阵分散、无单一入口

- 证据：README（安装）、`CLAUDE.md §3`（环境与运行）、`docs/development/*`、`release.yml` 各写各的；无 justfile/Makefile/一键脚本（`glob` 证实）。
- 影响：接手者要读 4 份文档才能拼出完整命令集；你自己"很多操作搞不明白"的体感来源。
- 修复：`justfile`（跨平台）或 `scripts/dev.py`，提供 `setup / dev / test / package / smoke` 五条命令；文档只引用这一个入口。

### 断点 6：状态分散在多份文档，没有单一真值表

- 证据：进度在 `重做执行计划.md §0`（同目录，`docs/development/`）；能力矩阵在 `CLAUDE.md §2`；发布待办在 `docs/release.md` + `docs/checklists/g7-release.md`；引擎分发在 `docs/development/engine-packs.md`。四份文档对同一事实（如引擎包）的口径需要人肉对齐。
- 修复：在 `CLAUDE.md` 顶部维护一张"链路完成度真值表"（代码为准，CI/文档跟随），其余文档引用它。

### 断点 7：文档体系内部存在矛盾与过时内容（2026 文档调研确认）

- **默认引擎推荐口径冲突**：`docs/development/engine-packs.md:16,25` 写"funasr 默认推荐、CPU→whisper"，而 `asr/registry.py` 实际实现与 README/`CLAUDE.md §11`/计划 §4.5 一致（CPU→sensevoice-onnx、CUDA→faster-whisper）。engine-packs.md 落后于代码。
- **engine-packs.md:21** 把 mlx/whispercpp/nano 列为已落地引擎，实际 extras 为空占位（`pyproject.toml:85-87`）、绑定待 D13 spike——文档把占位写成了能力。
- **remote-asr.md 过时且英文**：引用已迁走的 `server/asr_server.py`（现为独立包 `livetranslate_server`）、旧设置页名（"VAD/ASR"→现"识别"）、已不存在的依赖组（`--group remote-server`），且称 faster-whisper 在基础依赖（实际在 engine-whisper extra）。普通用户照做必失败。
- **macOS 音频口径**：README/`CLAUDE.md` 如实标注"采集接线未完成"，但 `docs/platform/macos.md:3` 只写"后端代码完整、真机验收待执行"，未提接线缺口；`g3-macos.md:12` 的清单还把采集列为可勾选项——照文档操作的 macOS 用户会撞上 `NotImplementedError`。
- **licenses.md:3** 仍称"默认引擎为 FunASR/SenseVoice 旧路径"，与 sensevoice-onnx 已成为推荐引擎的现状不符。
- 影响：接手者与用户按文档操作会走进死胡同；文档承诺与代码能力脱节是"心智负担"的最大来源之一。
- 修复：以上五处逐一按代码事实修正；`remote-asr.md` 翻译并重写（引用 `livetranslate_server` 包与"识别"页）；确立"engine-packs.md 的推荐逻辑只引用 `recommend_engine` 一处"的单一事实源原则。

---

## 3. 三个角色的体验现状与目标

### 3.1 普通用户

**现在**：下载几百 MB 安装器 → 安装（无组件选择）→ 首启向导 → 模型下载约 1 GB → 想用 funasr/faster-whisper 时按钮是灰的（工具提示指向"随发布版本提供"，但发布版本里没有）→ 不知道去哪找引擎 → 只能靠 sensevoice-onnx / remote。文档侧同样有坑：quickstart 的"安装包"方式没有实际下载入口与版本号；macOS 平台文档让用户预期"装上就能采集声音"，但采集接线实际未完成；remote-asr.md 全英文且引用已不存在的文件路径。

**目标剧本**（v1.1）：

> 双击安装 → 1 分钟内完成（每用户、无 UAC）→ 首启向导（语言 + 翻译服务）→ 模型下载 → 出字幕。
> 打开"识别"页：顶部卡片显示"已检测到 RTX 4060"。两枚可选项：
> - **CUDA 引擎包**（约 4.2 GB）：faster-whisper GPU 加速，速度最快
> - **CPU 引擎包**（约 1.1 GB）：faster-whisper int8，所有电脑可用
> 点安装 → 真实进度 + 来源（当前镜像）→ 完成即自动启用。之后任何时候可回此页：换镜像、删除、重装、切换变体，磁盘占用实时显示。

关键点：**引擎是增强项，不是门槛**——sensevoice-onnx（或断了 torchaudio 的等价物）保证首启离线可用。

### 3.2 接手开发者

**现在**：读四份文档 → 判断自己有无 N 卡 → 从两条命令里选 → 面对 3 GB 下载 → 想打包时发现 Windows 无一键脚本 → 卡住。

**目标剧本**：

> clone → 装 uv → `just setup`（交互式：有无 N 卡？→ 自动选 CPU/cu126 变体；国内？→ 自动切清华镜像）→ `just dev` 启动 → `just package` 出 setup.exe + 便携 zip → `just smoke` 验证。

### 3.3 发布者

**现在**：`release.yml` 未首跑；签名 Secrets 未配齐；引擎包 job 不存在；G7 检查单空白。

**目标**：tag 推送 → CI 三平台产物 + 引擎包矩阵（cpu / cu126）+ latest.json 签名 → Release 页面资产齐全；发布前按 G7 检查单核验。

---

## 4. 设计原则（品位与底线）

1. **出厂即用**。基础包必须能离线出字幕。运行时下载的依赖只负责"更快/更强"，永不负责"能用"。
2. **一次决策，永远可改**。硬件方案、镜像源、引擎变体全部是设置里的可逆操作；切换失败自动回滚（现有引擎切换回滚机制扩展即可）。
3. **依赖可见**。占用、进度、来源 URL、校验结果全部展示；"黑盒下载"是信任杀手。
4. **默认值对多数人正确**。无 N 卡用户默认绝不碰 CUDA；国内用户默认 ModelScope + 可选国内 PyPI 镜像。
5. **开发者一条命令**。一切多步流程收敛到 justfile / 脚本；文档只引用入口，不复制命令。
6. **诚实标注**。文档与代码不一致时改文档；未真机验证的继续标"待验收"，这是本仓库一贯纪律。

---

## 5. 目标形态设计

### 5.1 用户侧：识别页升级为"引擎与依赖"中心

复用现有资产，不新造轮子：

| 新元素 | 复用 |
|---|---|
| 硬件探测 → 推荐卡片（CPU / CUDA 变体 + 体积） | `core/systeminfo.py`（已有，需扩展读驱动版本以映射 cu126/cu128 支持）+ `asr/registry.py` |
| 镜像选择（模型源 ms/hf 已有；依赖源 PyPI 官方/清华/阿里 新增） | `modeling/manager._proxy_env` 模式扩展为索引切换 |
| 引擎包下载/校验/解压/回滚 | `core/updater.py:184-204` 的 zip 机制 + `ModelDownloadDialog` 进度 UI |
| 占用/删除/重装/变体切换 | `cache_tab.py` 的统计与删除模式 |

### 5.2 交付侧：三步走（而非一步到位）

| 选项 | 内容 | 工作量 | 时机 |
|---|---|---|---|
| **① 补断点** | `package_windows.ps1`、引擎区路径、引擎包生产脚本、冻结版消费端、README 分流、justfile | 中 | 立即可做，发布前必须 |
| **② 组件化安装器** | `installer.iss` 加 `[Components]`（CPU/CUDA 引擎包内嵌，`nvcuda.dll` 检测默认勾选）；引擎包仍是 zip，安装时解压进引擎区 | 小（依赖①的产物） | 随①一起，首个完整发布即受益 |
| **③ ADR-007：内嵌 uv 运行时 venv** | 打包内嵌 uv 二进制；设置页选镜像 + 硬件变体；uv 拉取引擎到 venv；worker 注入 site-packages；变体 lockfile 矩阵 | 大；动更新器、worker 注入、CI 矩阵 | v1.2 评估 |

为什么不是一步跳到③：③ 把"首启离线可用"变成"首启必须联网且跑完一次解析"，对直播机/游戏本用户是体验倒退；② 已经实现你想要的用户自由（选择、镜像、管理），且全部建立在①的引擎包机制上。**①和②共同构成"完整的带 CPU/CUDA 支持的安装包"**。

### 5.3 开发者侧：傻瓜化入口

- `justfile`：`setup`（交互式选硬件/镜像）`dev` `test` `package` `package-windows` `smoke`
- `scripts/package_windows.ps1`：sync base → 三个 spec → 自动获取 iscc → Inno → 便携 zip → 冒烟
- `scripts/build_engine_packs.py`：在 CI/本机用 uv 把 `engine-funasr`/`engine-whisper` 的 cpu 与 cu126 变体装进临时目录 → zip + sha256 → `dist/engines/`
- README「安装」节重写为三行分流（我有 N 卡 / 我没有 N 卡 / 我只想用打包产物）

### 5.4 目录结构评估与建议

现状结构（`src` 分层 + `docs` + `scripts` + `packaging`）本身健康：分层清晰、`__init__.py` 纪律、架构测试守护，**不需要动 src 布局**。需要动的只有：

```
scripts/
  package_windows.ps1        # 新增：Windows 一键打包（补齐 mac/linux 不对称）
  build_engine_packs.py      # 新增：引擎包矩阵生产
  dev.py 或 justfile         # 新增：开发者单一入口
packaging/
  engine-packs/              # 新增：变体清单（cpu/cu126 的 extras + 索引定义）
dist/engines/                # 引擎包产物（CI artifact）
```

另建议把 `CLAUDE.md §2` 的"平台成熟度表"扩展为"三条交付链完成度真值表"，成为唯一状态来源。

---

## 6. 落地路线图

| 步 | 内容 | 依赖 | 验收 |
|---|---|---|---|
| 1 | 断点 1/2/4/5/7 修复：`package_windows.ps1`、justfile、README 分流、sensevoice-onnx fbank 去 torchaudio（或如实改文档）、sidecar 输出路径注释修正、五处文档矛盾按代码事实修正（remote-asr.md 重写、engine-packs.md 推荐逻辑对齐、macOS 口径统一） | 无 | 本机一条命令出 setup.exe；无 N 卡新机器 sync 后 `uv run livetranslate --smoke` 通过 |
| 2 | 引擎区路径 + 生产脚本 + 冻结版消费端（下载/解压/回滚/worker 注入） | 步 1 | 冻结版内安装 CPU 引擎包 → 引擎状态变 available → 真实转写通过 |
| 3 | 组件化 installer.iss（Components + nvcuda 检测）+ CI 引擎包 job + release.yml 装配 | 步 2 | G7 全链路冒烟；tag 后 Release 含 setup.exe（内嵌引擎包）/便携 zip |
| 4 | 依赖管理 UX：推荐卡片、镜像选择、占用/删除/重装 | 步 2 | 普通用户剧本 3.1 走通 |
| 5 | ADR-007 评估（内嵌 uv venv） | v1.1 反馈 | 决策：采纳 / 搁置（本文档存档理由） |

步 1–3 是"把 Windows 完整安装包打出来"的最小闭环；步 4 是你要的"自由操作空间"；步 5 是长期形态问题。

---

## 7. 风险与代价（如实记录）

- **引擎包矩阵维护成本**：cpu/cu126 双变体 × 2 引擎 = 4 个 zip，随 torch/funasr 升级重打；CI 时间与存储增加（可控，矩阵小）。
- **国内镜像**：清华 PyPI 镜像有同步延迟与限速策略；引擎包若放 GitHub Release，国内直连慢——可考虑引擎包走镜像分流（如 gh-proxy 或自建 CDN），模型侧已有 ms/hf 双源先例。
- **worker 注入引擎区的风险**：site-packages 注入需处理 torch 与主进程隔离（架构上 GUI 不加载引擎，风险低，但 spawn 子进程的 `sys.path` 设置要加测试）。
- **更新器回归**：① 不动更新器；② 若安装器内嵌引擎包，静默更新（/VERYSILENT）需确认引擎区不被覆盖/删除。
- **licenses 红线不变**：Silero VAD（CC BY-NC）与 SenseVoice 许可复核结论不因分发方式改变；引擎包 zip 内应附带 licenses 清单（G7 检查单项）。

---

## 附录：证据索引

| 关键事实 | 出处 |
|---|---|
| torch 硬路由 cu126 索引 | `pyproject.toml:112-119` |
| 冻结版引擎安装按钮禁用（占位） | `src/livetranslate/ui/panel/tabs/vad_tab.py:404-408` |
| 开发版引擎安装 = 裸 uv sync | `vad_tab.py:416-445` |
| 引擎包双端缺失 | `scripts/` 无生产脚本；`src/` 无引擎区解压；`release.yml` 无引擎包 job |
| sensevoice-onnx 前端依赖 torchaudio | `asr/engines/sensevoice_onnx.py:44-45`；`pyproject.toml:83` |
| Windows 无打包脚本（mac/linux 有） | `scripts/` 目录清单 |
| installer.iss 未本机构建 | `packaging/installer.iss:8` |
| zip 下载/校验/解压机制（可复用） | `core/updater.py:184-204` |
| 无 torch 加速器探测（可扩展驱动版本） | `core/systeminfo.py` |
| 引擎状态探测 | `asr/availability.py` |
| 模型缓存管理 UI | `ui/panel/tabs/cache_tab.py` |
| 便携 zip 与 sidecar 输出路径不一致 | `scripts/build_portable.py:33` vs `packaging/sidecar.spec:9` |
| 文档矛盾五处（推荐逻辑/占位引擎/remote-asr/macOS 口径/licenses） | `docs/development/engine-packs.md:16,21,25`；`docs/platform/remote-asr.md`；`docs/platform/macos.md:3`；`docs/development/licenses.md:3` |
| 四份验收清单「记录」节均为空 | `docs/checklists/g3/g4/g6/g7` |
