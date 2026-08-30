# 运行时依赖管理执行计划（代号 SelfServe）

> 状态：执行计划 v1（基于 `docs/development/dependency-distribution.md` 的调研结论）
> 前置阅读：`docs/development/dependency-distribution.md`（现状地图与断点清单）
> 目标形态：**轻安装包（onedir base + 内嵌 uv + 变体 lockfile）→ 首启离线可用 → 引擎依赖在应用内按硬件自适应拉取（镜像可选、进度可见、可删除、可切换、可重装）→ 接手开发者一条命令进入开发态。**
> 本文每项任务都标注：改动文件、验收标准、依赖关系。术语：**变体** = 硬件运行时组合（cpu / cu126 / cu128…）；**引擎** = ASR 后端（faster-whisper / funasr / sensevoice-onnx…）。

> **修订声明（2026-08-30）**：本计划的 **P2 离线完整版组件（`preload` + `[Components]`）** 与 **web installer 的 IDP 组件化（Tier 0 块 + `preload/cpu` + `preload/cuda` 边下边装）** 已**取消**——用户拍板：安装版只保留**单一形态**，引擎一律运行时 on-demand（装完打开由内嵌 uv 按硬件/联网下载进 `data\engines`，不预装）。**保留**且正是本计划目标形态的核心：onedir Tier 0 + 内嵌 `tools/uv` + 变体 lockfile + 引擎运行时拉取 + 数据不出安装目录。已删 `scripts/build_preload.py`；`installer.iss` 无 `[Components]` 段；`package_windows.ps1`/`release.yml` 的变体 requirements 改为 onedir 前共享生成。

> **历史记录声明（2026-08-30）**：自 2026-08-30 起，本仓库项目**只支持 Windows 10/11**（用户决策：无其他平台设备可测，不再跨平台）。本文件是 **Windows-only 决策之前的跨平台/安装形态设定（历史方案，未回写）**——文中"当前支持/跨平台扩展性不丢/三平台同理/G3/G4 排期"等表述均为该历史方案的语气，不代表当前支持范围。随该决策已删除：`docs/checklists/{g3-macos,g4-linux}.md`、`docs/platform/{macos,linux}.md`、src 各平台后端、便携版/sidecar（`updater/swap.py`、`scripts/build_portable.py`、`packaging/sidecar.spec`）。文中 macOS/Linux 的架构讨论、数据根机制（`LIVETRANSLATE_PLATFORM_DIRS`/platformdirs）等仅存为历史记录（platformdirs 仍是真实机制，保留）。

---

## 0. 形态决策记录（为什么是这个形状）

用户设想：安装包只含源码 + uv，首启全部拉取。本计划**保留该设想的全部精神**（安装即解压、运行时拉依赖、镜像选择、硬件自适应、设置内可管理、**安装包极简 = web installer 默认渠道**），但把"极简"落在分发通道上、把"网络化"落在预构建组件块上，理由如下，作为 ADR-007 的论证存档：

1. **离线能力不消失，而是转移兜底**。web installer（5–10 MB stub，默认渠道）让一切组件网络拉取；完整安装器（≈ 105 MB，通道②）保证断网/内网用户装完即用。字幕工具的典型场景（游戏本、直播机、会议间）存在网络受限用户，所以两个渠道并存，而不是二选一。
2. **解析漂移**。依赖若在用户机器上运行时解析，PyPI 上游变化会让每台用户机器出现不同环境；仓库 453 项测试与 CI 矩阵将失去意义。**网络拉取的是 CI 预构建封闭块（onedir 组件 + 引擎 venv），不是现场解析**——web installer 只搬运，不解析。
3. **更新器已按 onedir 设计且便携换血实测通过**（`core/updater.py` + sidecar）。改主程序形态 = 重写更新器 = 纯成本。
4. **组件块分层**。Tier 0（≈ 264 MB 解压 / 105 MB 压缩）必选；Tier 1 归零；Tier 2 引擎块（CPU ≈ 700 MB / CUDA ≈ 1.5–2 GB）按硬件预选、应用内可重装。
5. **SmartScreen / 杀软**：单个签名 exe + 封闭 onedir 比"源码目录 + 引导脚本"更可控。

**结论**：主程序 = PyInstaller onedir（Tier 0 冻结，内嵌 `tools/uv` 与变体 lockfile 矩阵）；引擎依赖 = 运行时由内嵌 uv 拉入安装目录内数据区的引擎区；worker 子进程注入；**分发 = 三通道（web installer 默认 / 完整安装器兜底 / 便携 zip）**。ADR-006（引擎包 zip）被本方案取代，其"下载→校验→回滚"精神保留。

**用户拍板决策（2026，Q1–Q14）落点**：

- **Q6 强制完整性门（KISS）**：首启或任何一次启动检查到依赖不完整 → 触发下载器把推荐配置的全部依赖（引擎变体 + 模型）**完整做好，不做好不进入主界面**。依赖种类按硬件自动检测推荐（cpu / cu126 / cu128…），用户可切换种类，切换后同样强制完整。主界面不可进，但下载器/诊断可用；网络故障给重试与诊断，不静默卡死。
- **数据不出安装目录**：安装后产生的**所有**数据（settings、模型、引擎区、托管 Python、日志、转录）一律在安装目录的 `data\` 下，不写 `%APPDATA%` 等任何外部位置（见 §2.8）。开发版默认同为仓库根（2026-08-18 统一，`LIVETRANSLATE_PLATFORM_DIRS=1` 才退回平台目录）。
- **平台**（以下为本计划在 Windows-only 决策前的历史设想）：Windows 主线；跨平台扩展性不丢——完整性门/引擎管理器/数据策略在 core 层平台无关，darwin 无 cu 种类、linux cpu/cu126，真机验收原按 G3/G4 排期（该两清单已随 2026-08-30 Windows-only 决策删除）。
- **国内默认**：界面语言为中文时默认 ModelScope + 国内镜像；英文界面默认 HF + 官方源；设置内可改（§2.2 镜像体系不变）。
- **其余按推荐**：无用户（不做迁移）、GitHub Release、不买签名（产物未签名 + 文档明示 SmartScreen）、卸载默认保留数据、依赖页简化 + 高级折叠、验收门 = 原有 ruff/mypy/pytest 全绿 + 对拍 1e-4、直接在 rewrite 小步提交、首个分发版 = 0.2.0 beta 通道。

---

## 1. 目标形态总览

```
完整安装器 LiveTranslate-setup.exe（≈ 105 MB 压缩 / 264 MB 解压，通道②）
├── LiveTranslate.exe + _internal/        # Tier 0 冻结：PyQt6、onnxruntime、numpy、httpx…
├── tools/uv.exe                          # 内嵌 uv（MIT/Apache，随包附 license）
├── runtime/lockfiles/{cpu,cu126,cu128}.lock   # 变体 lockfile（CI 生成，随包）
├── config.yaml / i18n/ / update_public.key
└── （可选组件，installer.iss [Components]）
    ├── preload/cpu/                      # 离线完整版：预装 CPU 引擎 venv
    └── preload/cuda/                     # 离线完整版：预装 CUDA 引擎 venv

web installer stub（5–10 MB，通道①，Release 页默认推荐）
└── 下载器（Inno + BITS/IDP）+ 组件清单（latest.json 资产子集 + sha256）
        │ 按硬件预选组件、选择下载源（官方/GitHub CDN/镜像）
        ▼
    服务器组件块 = 通道②的完整 setup.exe（MVP 双跳）
                  / Tier 0 块 + preload/cpu + preload/cuda 块（IDP 组件化）

用户数据区（安装目录 `data\engines\`，A4 数据根）
├── meta.json                             # 变体、版本、完整性、安装时间
├── cpu/  (uv venv：faster-whisper、ctranslate2、funasr、torch CPU…)
└── cu126/(uv venv：torch cu126、ctranslate2-cu12、funasr…)
```

### 1.1 体积预算与 Tier 分层（2026 实测数据）

分层判据一句话：**「断网 + 模型权重已下载」时能否完整出字幕？** 满足即 Tier 0（进安装包）；只在"获取资源"时用到的库，能替换就替换、不能替换才运行时拉。

| Tier | 内容 | 实测体积（.venv 解压） | 去向 |
|---|---|---|---|
| **Tier 0 核心** | PyQt6 207 MB、onnxruntime 40 MB、numpy 43 MB、httpx/openai/pydantic/cryptography/psutil/pysbd/PyAudioWPatch 等小件 ≈ 60 MB | **≈ 350 MB** | 安装包内，永远冻结 |
| **Tier 1 模型获取工具链** | modelscope 24 MB + transformers 51 MB + tokenizers 7 MB + huggingface_hub/hf_xet ≈ 20 MB + 传递依赖 ≈ 30 MB | **≈ 130 MB** | **用轻量下载器替换，从 base 归零**（见 P0-7） |
| **Tier 2 引擎变体** | torch 3957 MB（cu126）、ctranslate2 59 MB、av 63 MB、funasr 传递（jieba/sympy/sklearn/numba/onnx/llvmlite/scipy ≈ 470 MB） | **CPU ≈ 1.5 GB / CUDA ≈ 4.5 GB** | 运行时 uv 拉取（本计划核心） |

说明：engine-packs.md 记载的"modelscope 拉入 transformers 624MB"经实测为**依赖树累计值**（含 jieba/sympy/sklearn/numba 等 funasr 侧依赖），base 侧 Tier 1 真实贡献约 130 MB；transformers 本体仅 51 MB。数字方向不变：Tier 1 全部可移除。**Tier 1 的两个处理选项**：

- **方案 A（采纳）**：自研 `modeling/hub_downloader.py`——httpx 直连 ModelScope `/api/v1/models/<id>/repo` 树端点与 HuggingFace `/api/models/<id>/tree` + `/resolve` 端点，HTTP Range 断点续传 + sha256 + 进度回调（`core/updater.py` 的流式下载模式复刻）。**缓存目录布局与现有 SDK 完全一致**（`models/modelscope/`、`models/huggingface/hub/`），已下载用户的缓存无缝复用；`download_asr` / `ensure_qwen_weights` 改调用它。收益：base 减 130 MB，且不存在"先下下载器再下模型"的二次下载。
- **方案 B（回退）**：若 ModelScope 下载 API 实测不稳，保留 SDK 代码路径，把 modelscope/huggingface_hub 移到运行时 Tier 1（用户首次下载模型前先拉 ~130 MB 工具链，体验较差）。

### 1.3 分发形态：三通道（极简优先，可靠性兜底）

用户诉求「安装包尽可能极简，能网络化的都网络化」的落点不是把主程序拆碎，而是**分发通道**：默认渠道 = 极简引导安装器，组件全部网络拉取；完整安装器作为离线兜底保留。两者的组件块完全相同（同一 CI 产物），只是"下载发生在哪一步"不同。

| 通道 | 下载物 | 之后发生什么 | 场景 |
|---|---|---|---|
| **① web installer（默认推荐）** | **stub 5–10 MB** | 探测硬件 → 默认勾选组件（Tier 0 必选；CPU/CUDA 引擎按硬件预选）→ 镜像选择 → BITS/IDP 边下边装 → 装完即用 | 正常联网用户，Release 页置顶 |
| ② 完整安装器 | ≈ 105 MB（Tier 1 归零后） | 本地直接安装，装完离线可用 | 断网/内网/机构分发，兜底 |
| ③ 便携 zip | ≈ 100 MB | 解压即用 | 高级用户（现状保留） |

技术选型：
- **stub 实现（MVP）**：Inno + Windows 原生 **BITS**（系统组件：断点续传、后台下载、无需第三方插件）或 **IDP（Inno Download Plugin）**——两者都是商业 web installer 的成熟方案；下载目标 = 通道②的完整 setup.exe（`/VERYSILENT` 已实现），双跳零新技术。
- **组件化升级（P2-5 完整版）**：IDP 按 `[Components]` 逐个下载组件块（Tier 0 块 + preload/cpu 块 + preload/cuda 块），实现"勾选 CUDA 引擎就边下边装 3 GB"；组件清单 = latest.json 资产的子集，版本化 + sha256（复用 Ed25519 验签机制）。
- **CDN 与镜像**：组件块优先 GitHub Release（自带 CDN）；国内渠道镜像化（gh-proxy 类加速或自建 CDN）与 §2.2 镜像体系合并，在 stub 首页做"下载源"选择。
- **代价与兜底**：stub 需要网络（这是它的定义）；断网/内网用户走通道②；stub 首页永远提供"下载完整安装包"链接，绝不锁死用户。

**三条腿**：① 应用本体（Tier 0 冻结 + Tier 1 归零，P0）；② 引擎运行时管理器（Tier 2，P1）；③ 分发三通道（stub + 完整包 + 便携，P0/P2）。三腿独立可验收。

### 1.2 实测基线（2026 实跑）与体积下限

本次实跑 `uv run pyinstaller packaging/livetranslate.spec` 得出现状真实产物：**626.5 MB 解压**（约 3831 个文件）。拆解后暴露一个新断点：

- **spec 的 `excludes` 未能拦住引擎侧库**：`hiddenimports += ["modelscope", "huggingface_hub"]` 的 import 链把 llvmlite 115 MB、av 66 MB、scipy 70 MB、transformers 37 MB、jieba 30 MB、sklearn 12 MB、PIL 13 MB、hf_xet/tokenizers/rapidfuzz/onnx/tiktoken/pycryptodome 等**共 362.6 MB 引擎侧库拉进了"base"产物**（src 全库无任何代码 import 这些包，均为 SDK 传递依赖）。CLAUDE.md"冻结打包不含引擎依赖"在此意义下不成立。
- **P0-3（Tier 1 归零）执行后**：626.5 − 362.6 ≈ **264 MB 解压**；再裁 Qt translations（只留 zh/en，−8 MB）与杂项，≈ **250 MB 解压 / 压缩后约 105–115 MB（zip 实测压缩比 0.444；Inno LZMA2 更优约 5–10%）**。
- **体积下限（不可再砍的硬块）**：Qt 冻结部分 ≈ 65 MB（全家桶 188 MB 中 PyInstaller 只收被 import 的模块）+ onnxruntime 39 MB（VAD 与 sensevoice-onnx 的现场零件）+ numpy 26 MB（OpenBLAS 不可分割）+ Python 运行时与标准库 ≈ 15 MB + 翻译/音频/设置小件 ≈ 40 MB ≈ **底线 ~185 MB 解压 / 压缩后 ~75–80 MB**。

**结论：装完即用形态做不到 50 MB**（硬块底线就在 75 MB 以上，除非 UPX 压缩全部 DLL——杀软误报与兼容风险不可接受）。达成"下载物 50 MB 以内"的正确做法是**分发三通道**（§1.3）：默认渠道 web installer stub **5–10 MB**，一切组件网络拉取（Tier 0 块 ≈ 105 MB 压缩 + 引擎块 CPU ≈ 700 MB / CUDA ≈ 1.5–2 GB 按硬件预选），完整安装器（≈ 105 MB）作为断网兜底——Chrome / VS Code / NVIDIA 驱动同款模式，已列为 P2-5。

---

## 2. 核心机制设计

### 2.1 变体矩阵与 lockfile 生成

| 变体 | 内容 | torch 源 | 说明 |
|---|---|---|---|
| `cpu` | engine-funasr + engine-whisper，torch CPU wheel | `download.pytorch.org/whl/cpu` | 所有机器可用，约 1.1 GB |
| `cu126` | 同上 + torch cu126 + ctranslate2-cu12 | `download.pytorch.org/whl/cu126` | 主流 NVIDIA 驱动，约 4.2 GB |
| `cu128` | 同上 + torch cu128 + ctranslate2-cu12 | `download.pytorch.org/whl/cu128` | **以 torch 2.11 实际发布变体为准**，缺失则 v1 只做 cpu/cu126 |

生成方式（CI 与本地共用，见 `scripts/build_runtime_lockfiles.py`）：

```bash
uv lock --extra engine-funasr --extra engine-whisper \
  --index "pytorch=https://download.pytorch.org/whl/cpu" \
  --index-strategy unsafe-best-match --lockfile runtime/lockfiles/cpu.lock
# cu126/cu128 同理，替换索引 URL；uv.lock（主 lockfile）保持 cu126 默认不变
```

- 变体 lockfile 提交进仓库（纯文本，几 MB 级），随安装包分发，**运行时不需要联网解析版本**（`uv sync --locked --lockfile …`）。
- lockfile 内 URL 是官方源；运行时镜像切换用 `--index "pytorch=<镜像>"` 覆盖命名索引（uv 支持），lockfile 本身与镜像解耦。
- CI 加守护 job：三个 lockfile 与 pyproject 同步性检查（`uv lock --check --lockfile …`），防止变体矩阵腐化。

### 2.2 镜像体系

| 资源 | 官方 | 国内镜像 |
|---|---|---|
| PyPI wheel | `pypi.org/simple` | 清华 `pypi.tuna.tsinghua.edu.cn/simple`；阿里 `mirrors.aliyun.com/pypi/simple` |
| PyTorch cu 索引 | `download.pytorch.org/whl/<cu>` | 阿里 `mirrors.aliyun.com/pytorch-wheels/<cu>`；上交 `mirror.sjtu.edu.cn/pytorch-wheels/<cu>` |
| ASR 模型权重 | HuggingFace | ModelScope（已有机制，不变） |
| uv 二进制 | GitHub Release | 已内嵌，无需镜像 |

- 镜像选择是**设置项**（见 §3.3），默认 `auto` = 按第一次探测（下载延迟）择优，用户可显式固定。
- **发布前实测各镜像可用性与同步延迟**（阿里 pytorch-wheels 的 cu126 路径需在 P1 联调时验证；不可用则回退官方源 + 明确提示）。
- 镜像 URL 只影响引擎区 venv 的解析，**不动主程序 `pyproject.toml` 的锁定索引**（防止开发者环境被用户级镜像污染——现有注释已声明此纪律）。

### 2.3 引擎区布局与 worker 注入

```
DATA_DIR/engines/
├── meta.json                      # {"schema":1,"active":"cpu","variants":{"cpu":{"version":"...","complete":true,...}}}
├── cpu/.venv/                     # uv venv（site-packages 含引擎全家桶）
└── cu126/.venv/
```

- 安装流程（**staging 原子切换，安装中崩溃不影响当前使用**）：`tools/uv.exe venv engines/.staging-<variant>/.venv --python 3.12` → `uv sync --locked --lockfile runtime/lockfiles/<variant>.lock --index … --project <主 pyproject>` → 校验 → `rename` 到 `engines/<variant>/` → 写 meta（先写 tmp + 原子替换，复用 `core/settings.py` 纪律）→ 失败删除 staging（回滚）。
- **meta 状态机与中断恢复协议**：`idle → installing(写 meta) → ready`；应用启动时发现 `installing` 状态（上次安装被断电/崩溃打断）→ 清理 `.staging-*` 残留 → 回到 `idle`，用户重新点安装即可。任何时刻最多一个 installing。
- 变体**共存**（cpu 与 cu126 可同时装），切换 = 改 meta.active + 重启 worker（秒级）；每变体可单独删除，占用由 `dir_size` 统计（复用 `modeling/manager.py`）。
- **worker 注入**（架构红线不破：GUI 永不加载引擎）：
  - `asr/client.py` 组装 config 时追加 `"pythonpaths": [<active variant>/site-packages, <…>/site-packages 附加路径]`；
  - `asr/worker.py::worker_main` 开头（引擎工厂 import 之前）逐项 `sys.path.insert(0, p)`；
  - `tests/test_architecture.py` 增加断言：注入逻辑只存在于 `asr/`，GUI 层不出现 engines 路径引用。
- **numpy 版本共存**：引擎 venv 的 numpy 注入后优先于 base 的 numpy（sys.path 顺序）。torch 2.11 支持 numpy 2.x，与 base `numpy>=2.2.6` 兼容；P1 集成测试覆盖"注入后 base 功能（VAD、sensevoice-onnx）与引擎功能同进程各自正确"（VAD 在主进程，引擎在 worker，实际跨进程隔离，测试验证 worker 内 numpy 版本）。

### 2.4 硬件探测 → 变体推荐

扩展 `core/systeminfo.py`（无 torch 原则不变）：

- Windows：`nvcuda.dll` 存在 → `nvidia-smi --query-gpu=driver_version,name --format=csv,noheader` → 驱动版本映射：
  - 驱动 ≥ cu128 门槛 → 推荐 `cu128`（若该变体存在）
  - 驱动 ≥ cu126 门槛 → 推荐 `cu126`
  - 无 N 卡 / 驱动过低 → `cpu`
- **门槛初值**：cu126 ≈ 驱动 560 系、cu128 ≈ 驱动 570 系（PyTorch 兼容表）；**P1 联调时实测校准后写死为常量并加注释出处**。
- macOS：Metal（arm64）→ 引擎路线不变（sensevoice-onnx / 后续 mlx），变体 = `cpu`（无 CUDA 概念）；Linux：`nvidia-smi` + `/proc/driver/nvidia/version` 同 Windows 逻辑。
- 探测结果同时驱动：引擎下拉推荐（`recommend_engine` 已有）与变体推荐卡片。

### 2.5 依赖管理状态机

```
probe → idle → installable(变体卡) → resolving → downloading → verifying → activating → ready
              ↘ 失败(任意阶段) → failed(可重试，目录已回滚)
ready 状态下可执行：switch_variant（秒级）/ remove（删除变体）/ reinstall（重建）/ update（版本提升后）
```

- 状态持久化在 `meta.json`；崩溃后重进 = 检测 meta 完整性标记 + venv 可导入性，残缺即回滚重来（中断恢复协议见 §2.3）。
- 全部网络操作走现有代理上下文（`modeling/manager._proxy_env`，system/none/URL 三态）——镜像与代理正交。
- **完整性门（Q6，KISS）**：应用入口（首启 + 每次启动）执行完整性检查 = 推荐/已选依赖种类的引擎 venv（meta.complete + 导入探针）+ 该引擎所需模型文件全部就位。**不完整 → 进入强制下载流程（与首启下载器同一入口），完成前不进入主界面**；网络故障给重试 + 诊断 + 完整包兜底链接。设置中切换引擎/变体 → 目标完整性校验 → 未就绪先强制安装，完成后才生效。检查本身必须快（meta + 文件存在性，< 1s），不做全量 hash。

### 2.7 故障域与自愈矩阵（"依赖炸了怎么办"）

关键结构事实：**Tier 0（安装目录）与 Tier 2（用户数据区引擎区）物理分离**——引擎区炸了主程序照跑（只是 ASR 不可用），主程序炸了修复入口在安装器。按"炸在哪里"分层处置：

| 故障 | 软件能否启动 | 用户可见 | 恢复手段（由近及远） |
|---|---|---|---|
| 引擎 venv 损坏/误删/杀软隔离 | ✅ 能（Tier 0 完好） | 引擎状态卡变 `needs-extras`，ASR 降级 | ① 引擎卡「重装」按钮 = 全量联网重建该变体（staging → 原子切换）；② 切换另一变体 |
| 引擎安装中断（断电/断网/磁盘满） | ✅ 能 | 状态卡回 `installable` | 启动时中断恢复协议自动清理 staging；用户重装 |
| settings.json 损坏 | ✅ 能 | 设置回默认（现有机制） | 已有：损坏回退默认 + 单向迁移备份 |
| 模型缓存损坏 | ✅ 能 | 转写失败提示 | 现有：模型下载对话框重下（断点续传） |
| **Tier 0 主程序损坏**（DLL 被杀软隔离、磁盘错误、用户手删文件） | ❌ 起不来 | exe 双击无响应/报错 | ① **修复模式 = 重跑安装器**（Inno 覆盖安装，或 `/REPAIR`）；② web installer stub 重跑 = **"恢复出厂 + 全部联网重下组件"**（用户设想的补救原语）；③ 完整安装器离线覆盖 |
| 注册表/快捷方式/卸载信息损坏 | ❌ 或半残 | 卸载/更新异常 | 重跑安装器自动重建 |

**设计原则**：
- **安装器即修复工具**（P2-6 显式接线）：stub 与完整安装器都要支持"已安装时 = 修复模式"，界面文案从「安装」变「修复」；修复 = 按组件清单校验 + 重下不一致组件（sha256 比对，网络化 = 天然具备此能力）。
- **引擎区任何时刻可一键推倒重建**：引擎卡「重装」走完整 staging 流程，等价于"刚安装完后的全部联网下载"，但只重建引擎区（几百 MB–GB 级），不碰主程序（105 MB）。
- **应用内完整性验证（P2+ 可选增强）**：仿 Steam"验证文件完整性"——启动时抽查 Tier 0 关键文件 hash（清单 = CI 的 SHA256SUMS 子集），损坏即弹修复向导；"应用起不来"场景仍由安装器兜底（应用内验证只能覆盖"起得来但半残"）。
- 主程序与引擎区**永不互相破坏**：卸载默认保留用户数据区（现有 `deletedata` 任务语义）；引擎区变更只动 DATA_DIR。

### 2.8 数据目录策略：一切在安装目录内（Q 拍板）

用户要求：**安装后产生的所有数据都在安装目录下，不污染任何外部文件夹**。冻结版数据根改为应用目录内的 `data\`；开发版默认同为仓库根，平台目录（platformdirs）只保留为开发版显式逃生门（`LIVETRANSLATE_PLATFORM_DIRS=1`，2026-08-18 统一，见重做执行计划.md §0）。

```
<安装根，如 %LOCALAPPDATA%\Programs\LiveTranslate>\
├── app\                    # onedir（PyInstaller 产物，sidecar 换血对象）
│   ├── LiveTranslate.exe
│   └── _internal\
├── data\                   # 全部运行时数据（换血/重装/更新永不触碰）
│   ├── settings.json
│   ├── engines\            # 引擎区（§2.3 布局，含 staging 与 meta）
│   ├── python\             # uv 托管的 Python 3.12（uv venv 时自动下载，≈ 50 MB）
│   ├── models\             # ASR 模型缓存（复用现有 models_dir 布局）
│   ├── transcripts\
│   └── logs\
└── tools\uv.exe            # 内嵌 uv（与 data\python 区分：这是 uv 本体）
```

- **路径解析**（`core/paths.py` 改写）：冻结版 `DATA_ROOT = <exe 所在目录的父目录>\data`（app\ 与 data\ 平级）；便携 zip 同构（`LiveTranslate\`=app、`data\` 由首次运行创建，`start.cmd` 不变）；开发版默认同为仓库根（与冻结版行为同步），`LIVETRANSLATE_PLATFORM_DIRS=1` 退回 platformdirs。`LIVETRANSLATE_PORTABLE_DIR` 语义改为"显式指定 DATA_ROOT"（CI smoke 沿用）。
- **每用户可写**：安装器保持 `PrivilegesRequired=lowest`（每用户、无 UAC），安装目录天然在用户可写位置（Program Files 不可选）→ data\ 永远可写。
- **更新器**：sidecar 换血对象 = `app\` 子目录（`swap.py` 参数改为"应用目录 + 数据目录分离"，换血时排除 data\）；Inno `/VERYSILENT` 重装覆盖 app\、不碰 data\。
- **卸载**：默认保留 data\（卸载程序提示其大小与位置）；勾选"同时删除数据"则连 data\ 一并删。重装自动复用 data\。
- **不污染外部**的边界：应用唯一写外部目录的例外 = 无（托盘自启项等系统集成按平台机制注册，属安装行为非数据）；便携 zip 数据全在 zip 目录内。

---

## 3. 用户可见设计（UX 规格）

### 3.1 识别页改造："引擎与运行时"卡片

位置：引擎下拉框正上方（现有引擎状态行所在处扩展），分组标题沿用 `group_engine` 文案风格。

```
┌─ 引擎与运行时 ────────────────────────────────────────────┐
│ 硬件：NVIDIA GeForce RTX 4060（驱动 566.14）     [探测]    │
│ 运行时：CUDA 12.6 变体 · 4.1 GB · 就绪      [切换][删除]  │
│ 依赖源：[自动 ▼]（PyPI 官方 / 清华 / 阿里 / pytorch 官方/阿里）│
│ 磁盘占用：引擎 4.1 GB + 模型 1.9 GB = 6.0 GB   [管理…]    │
└──────────────────────────────────────────────────────────┘
```

- **首次未安装**：卡片显示两枚推荐卡（复刻向导的"只问用户懂的事"原则）：
  - 「CPU 运行时（约 1.1 GB）— 所有电脑可用，中文识别推荐」〔安装〕
  - 「CUDA 运行时（约 4.2 GB）— 已检测到您的显卡，速度最快」〔安装〕
- **安装进度**：单行进度条 + 阶段文案（解析依赖 → 下载 412 MB / 4.2 GB → 校验 → 激活）；取消按钮；失败显示错误分类 + 重试（复用 §3.6 错误文案三面一致纪律：行内/横幅/诊断卡）。
- **镜像选择**：下拉放在卡片底部，`自动` 默认；切换即时生效于下一次安装。
- 引擎下拉的"缺依赖"状态与卡片联动：`needs-extras` 状态点击 → 滚动/高亮到卡片（不再有"禁用按钮 + tooltip 占位"这种死胡同，现有 `vad_tab.py:404-408` 的禁用逻辑删除）。
- `i18n/zh.yaml` + `en.yaml` 新增键（双写，奇偶一致测试守护）：`runtime_card_title`、`runtime_variant_cpu/cuda`、`runtime_install_btn`、`runtime_progress_resolve/download/verify/activate`、`runtime_install_failed_retry`、`runtime_switch_btn`、`runtime_remove_btn`、`runtime_mirror_auto/official/tsinghua/aliyun`、`runtime_size_hint`、`runtime_offline_ready_note`（base 已可离线出字幕的说明）。

### 3.2 首次运行流程（Q6 强制完整性门）

现有向导（语言 → 翻译服务，可跳过）与模型下载对话框保留，但**依赖完整性从"可选增强"升级为"强制门槛"**：

```
启动（首启或任意一次）
  → 单实例锁
  → 硬件探测 → 推荐依赖种类（cpu / cu126 / cu128…）
  → 完整性检查（< 1s：引擎 venv meta.complete + 模型文件存在）
      ├─ 完整 → 进主界面
      └─ 不完整 → 依赖下载向导（强制，不可跳过主流程）：
           · 展示推荐种类与体积（用户可切换 cpu ↔ cuda 种类）
           · 镜像/下载源选择（中文界面默认 ModelScope + 国内镜像）
           · 强制下载：引擎变体（staging → 原子切换）→ 模型 → 校验
           · 完成后进主界面；失败可重试 + 诊断 + 完整包兜底链接
```

- 每次启动都做快检：引擎被删/损坏 → 走同一强制流程修复（等价"恢复出厂全联网重下"，但只重建缺失部分）。
- 设置内切换引擎/变体：目标未就绪 → 先强制安装完成，切换才生效。
- 现有"模型缺失弹下载框、拒绝则退出"的行为（`app.py:811-832`）保持不变并扩展到引擎——行为一致，只是入口统一为完整性门。

### 3.3 设置键（settings.json 新段，向后兼容）

```json
"engine_runtime": {
  "variant": "auto",          // auto | cpu | cu126 | cu128
  "mirror": "auto",           // auto | official | tsinghua | aliyun
  "auto_install_recommended": true
}
```

- 读取处全部给默认值；不存在的旧版本 settings 不受影响；`asr_engine` / `asr_device` 语义不变。

### 3.4 诊断面板

"存储"卡扩展：引擎区占用 + 变体列表 + meta 完整性（诊断收集函数只读，不触发网络）。

---

## 4. 开发者侧（傻瓜化）

### 4.1 `justfile`（仓库根，唯一命令入口）

```make
setup:        # 交互式：有无 N 卡？是否国内？→ 装 uv → uv sync（对应变体/镜像）
dev:          # uv run livetranslate
test:         # ruff + pytest + mypy 全门
package:      # 当前平台打包（Windows 走 package_windows.ps1）
package-win:  # 见 4.2
smoke:        # 打包冒烟（--smoke + 引擎状态断言）
engine-pack:  # 本地生成三个变体 lockfile
```

### 4.2 `scripts/package_windows.ps1`（新增，解决"打不出包"）

一条命令顺序执行：`uv sync --locked --group dev` → 主 spec → sidecar spec → 便携 zip → 探测 iscc（缺失则自动下载 Inno Setup 便携 zip 到 `.tools/` 或提示 `winget install JRSoftware.InnoSetup`）→ `iscc` 编译 → 全产物 `--smoke` 校验 → 打印产物清单与 sha256。**本机与 CI 共用同一脚本**（CI 直接调用，消除"CI 有、本机无"的分裂）。

### 4.3 文档改造（全部在 P0，逐条可勾选）

- README「安装」按硬件分流三块：`我有 N 卡` / `我没有 N 卡` / `我只用安装包`；每块一条命令（引用 justfile）。
- `docs/development/engine-packs.md` 重写为「引擎运行时手册」：变体矩阵、镜像表、meta 格式、worker 注入说明；推荐逻辑只引用 `recommend_engine` 单一事实源。
- `docs/platform/remote-asr.md` 翻译重写（引 `livetranslate_server` 包与「识别」页）。
- `docs/platform/macos.md` 补"音频采集接线未完成（D13）"如实标注；`g3-macos.md` 清单同步。
- `docs/development/licenses.md` 引擎口径对齐；补充 uv 二进制（MIT/Apache-2.0）与内嵌组件 license 快照。
- `CLAUDE.md` 顶部增加「三条交付链完成度真值表」（本计划 §1 的表精简版），标注代码为准。

---

## 5. 分阶段任务清单

### P0 — 断点修复（2–3 天，无新机制，纯补漏）

| # | 任务 | 改动文件 | 验收 |
|---|---|---|---|
| P0-1 | Windows 一键打包 | 新增 `scripts/package_windows.ps1`；`release.yml` 改调它 | 本机空环境一条命令出 setup.exe + 便携 zip + sha256 |
| P0-2 | sensevoice-onnx 去 torchaudio | 新增 `audio/fbank.py`（纯 numpy kaldi fbank + LFR）；`asr/engines/sensevoice_onnx.py` 改 import；`pyproject.toml:83` 的 extra 置空 | 数值对拍测试（vs torchaudio 版，容差 1e-4）通过；base sync 后 sensevoice-onnx 状态 = available |
| P0-3 | Tier 1 归零：轻量模型下载器 | 新增 `modeling/hub_downloader.py`（httpx 直连 MS/HF REST 端点，Range 续传 + sha256 + 进度回调）；`modeling/manager.py::download_asr`/`ensure_qwen_weights` 改调用；`pyproject.toml` base 依赖移除 modelscope/huggingface_hub；`app.py:96-98` 与 `livetranslate.spec:43` 的 hiddenimports 移除（**同时消除 362.6 MB 引擎侧库泄漏**）；`test_requirements.py` 加"base 无 modelscope/huggingface_hub"断言 | 缓存布局与 SDK 时代一致（旧缓存复用）；冻结产物解压从 626.5 MB 降至 ≤ 270 MB；断点续传单测 + 对现有已下载模型目录读取冒烟通过 |
| P0-4 | 文档矛盾修复 | §4.3 全部六项 | 逐项勾选；remote-asr.md 无旧路径引用 |
| P0-5 | justfile + README 分流 | 新增 `justfile`；`README.md`；`CONTRIBUTING.md` 快启 | 新机器按 README 三步进开发态 |
| P0-6 | 变体 lockfile 生成脚本 | 新增 `scripts/build_runtime_lockfiles.py` + `runtime/lockfiles/` | cpu/cu126（+cu128 若存在）三份生成且 `uv lock --check` 通过 |
| P0-7 | 数据根改造（一切在安装目录） | `core/paths.py` 冻结版 `DATA_ROOT = app 父目录\data`；`installer.iss` 布局 app\ + data\；`scripts/build_portable.py` 与 `start.cmd` 同构；`updater/swap.py` 换血对象改为 app\ 且排除 data\；卸载保留 data\ 语义 | 冻结版运行后外部无任何写入（`%APPDATA%` 等空）；换血/重装后 data\ 原样；现有 453 项测试全绿 |

### P1 — 引擎运行时管理器（5–8 天，核心新机制）

| # | 任务 | 改动文件 | 验收 |
|---|---|---|---|
| P1-1 | 引擎区路径与 meta | `core/paths.py` 加 `engines_dir()`；新增 `core/engine_runtime.py`（meta 读写/校验/原子写/目录操作，无 Qt、无网络） | 单元测试：meta 损坏恢复、原子切换、回滚、**installing 中断恢复协议** |
| P1-2 | uv 执行器 | `core/engine_runtime.py` 内 `UvRunner`（内嵌 uv 定位：冻结版 `tools/uv`，开发版 PATH；venv 创建、`uv sync --locked --lockfile`、镜像覆盖、进度解析） | 单测 mock；真机 cpu 变体安装成功且 `meta.complete` |
| P1-3 | worker 注入 | `asr/client.py` config 加 `pythonpaths`；`asr/worker.py::worker_main` 注入；`tests/test_architecture.py` 加断言 | 冻结版装 cpu 引擎 → 切 faster-whisper → 真实转写通过 |
| P1-4 | 变体探测与推荐 | `core/systeminfo.py` 扩展驱动版本解析 + 门槛常量 | 三平台单测（mock nvidia-smi 输出）；无 N 卡永远推荐 cpu |
| P1-5 | 识别页卡片 UI | `ui/panel/tabs/vad_tab.py` 重构引擎状态区；i18n 新键双写 | UI 冒烟：四状态（未装/安装中/就绪/失败）+ 切换/删除/镜像全走通 |
| P1-6 | 完整性门（Q6，KISS） | 新增 `core/integrity.py`（< 1s 快检：meta + 模型文件存在）；`app.py` 启动序列接入：首启与每次启动先过门，不完整进强制下载流程（复用首启向导与下载器），完成前进不了主界面；设置切换引擎/变体同样先过门 | 删除引擎 venv 后重启 → 强制修复流程 → 完成后进主界面；无网时重试 + 诊断可用；快检耗时 < 1s |
| P1-7 | 设置键与迁移 | `core/settings.py` 默认段；`ui/settings_bridge.py` | 旧 settings 无 `engine_runtime` 键时一切正常 |
| P1-8 | 引擎包 zip 退役 | 删除 `vad_tab.py:404-408` 禁用逻辑与 `engine_pack_note` 占位；ADR-006 在计划附录标记为被取代 | 冻结版无死按钮 |

### P2 — 交付形态（3–5 天）

| # | 任务 | 改动文件 | 验收 |
|---|---|---|---|
| P2-1 | 离线完整版组件 | `installer.iss` 加 `[Components]`（`preload/cpu`、`preload/cuda`）+ `nvcuda.dll` 检测默认勾选 + 引擎目录 `Compression=none`；CI job 预构建 preload 目录（`uv sync --lockfile` 装进 staging） | 完整版装完断网可用 faster-whisper；精简版 200MB |
| P2-2 | CI 装配 | `release.yml`：变体 lockfile 生成 → preload 构建（windows 腿）→ Inno 双组件 → latest.json 资产（setup.exe、便携 zip） | tag 后 Release 资产齐全，`--smoke` 引擎断言通过 |
| P2-3 | 镜像实测 | 清华/阿里 PyPI + 阿里 pytorch-wheels 连通性与延迟记录进 `docs/development/engine-packs.md` | 镜像表附"实测日期 + 结论" |
| P2-4 | 更新器回归 | 安装版 `/VERYSILENT` 重装后引擎区完好；便携换血后引擎区完好 | G7 检查单该项打勾 |
| P2-5 | web installer（默认渠道） | 新增 `packaging/web_installer/`：MVP = Inno + BITS/IDP 双跳（stub 下载完整 setup.exe → `/VERYSILENT` 静默重跑，含硬件探测、组件预选、下载源选择、断网兜底链接）；完整版 = IDP 按组件边下边装（Tier 0 块 + preload 块，清单复用 latest.json 资产 + sha256） | stub ≤ 10 MB；三通道冒烟：stub 装完即用 / 断网时给出完整包链接 / 完整包离线可用；G7 检查单加 web installer 行 |
| P2-6 | 修复模式（安装器即修复工具） | `installer.iss` 与 stub 支持已安装检测（`AppId` 注册表查询）→ 文案「安装/修复」切换；修复 = 组件清单 sha256 比对 → 重下不一致块；`/REPAIR` 参数；FAQ 增加「软件起不来怎么办」条目（stub 重跑 = 恢复出厂） | 人为损坏 Tier 0 文件 → stub 修复后启动成功；引擎区一键重装冒烟；G7 检查单加修复行 |

---

## 6. 测试矩阵

| 层 | 用例 |
|---|---|
| 单元 | meta 原子写/损坏恢复；变体推荐（mock 驱动版本表）；镜像 URL 装配；UvRunner 命令拼接（mock 进程） |
| 对拍 | `audio/fbank.py` vs torchaudio（1e-4）；引擎 venv 注入前后 faster-whisper 输出一致 |
| 集成 | 冻结版：cpu 变体安装 → 真实转写；cu126 变体（有 N 卡机器）；切换/删除/重装；安装中途杀进程 → 重进回滚 |
| 打包 | `--smoke` 扩展断言（引擎状态卡出现、base 引擎 available）；三个 lockfile `uv lock --check` |
| 回归 | 现有 453 项全绿；架构测试新增注入断言；`test_requirements.py` 新增"engine-sensevoice-onnx extra 为空"断言 |

---

## 7. 风险清单

| 风险 | 缓解 |
|---|---|
| torch 2.11 无 cu128 wheel | v1 只发布 cpu/cu126；cu128 由 lockfile 脚本探测后条件启用 |
| 阿里 pytorch-wheels 镜像缺失/滞后 | P2-3 实测；不可用则镜像表只保留官方源，UI 降级为"官方源（可能较慢）"提示 |
| worker 注入后 numpy/依赖版本冲突 | 引擎 venv 优先注入、VAD 在主进程隔离；P1 集成测试专测 worker 内 import 序列 |
| 内嵌 uv 增加安装包体积（~45MB） | 换取"无 pip 环境也可自愈"；与 Tier 1 归零（-130 MB）对冲后净减 |
| ModelScope/HF 下载 API 无稳定性承诺 | P0-3 方案 A 首选；P0 验收含两 hub 各一次真实下载；不稳则激活方案 B（运行时 Tier 1 回退，代码路径保留） |
| Inno 内嵌 GB 级 wheel 构建慢 | preload 组件 `Compression=none`（wheel 本身已压缩） |
| 引擎区被安全软件/用户误删 | meta 完整性标记 + 一键重装（staging 重建，等价"恢复出厂联网重下"）；诊断卡显示状态 |
| 安装中磁盘空间不足/网络中断 | staging 目录 + meta `installing` 状态：失败删 staging 回 idle，不碰现有变体 |
| 主程序 Tier 0 损坏导致无法启动 | 修复模式：stub/完整安装器重跑（组件清单 sha256 比对 + 重下不一致块，P2-6）；应用内完整性验证为 P2+ 可选增强 |
| 数据根迁移（platformdirs → 安装目录 data\） | Q3 无用户 → 干净切换不做迁移；开发版行为不变；`test_paths` 系列测试改写为冻结语义断言 |
| 更新器覆盖引擎区 | P2-4 显式回归项；引擎区在 DATA_DIR（用户数据区），安装器卸载默认不删（现有 `deletedata` 任务语义扩展提示） |

---

## 8. 排期与门

| 阶段 | 估时 | 出口门 |
|---|---|---|
| P0 | 2–3 天 | 本机一条命令出 setup.exe；新接手者按 README 三步进开发态 |
| P1 | 5–8 天 | 冻结版内安装 cpu/cu126 引擎 → 真实转写；UI 四状态走通 |
| P2 | 3–5 天 | 双组件安装器 + CI 装配 + G7 引擎相关项打勾 |
| 之后 | — | 与既有 G 门汇合：G6 用户试跑（引擎卡反馈）→ G7 全链路 → G8 beta |

**本计划（Windows-only 决策前的历史方案）完成后，Windows 交付 = 三通道（§1.3）：web installer stub 5–10 MB（默认推荐，组件全网络拉取、按硬件预选）＋完整安装器 ≈ 105 MB（断网兜底，可选预装引擎 venv）＋便携 zip。当时设想"三平台同理"（macOS 变体仅 cpu+Metal 引擎路线，Linux cpu/cu126），该设想为历史方案、未回写；2026-08-30 起实测交付只覆盖 Windows 10/11。**

---

## 附录：文件级改动清单（汇总）

**新增**：`justfile`；`scripts/package_windows.ps1`；`scripts/build_runtime_lockfiles.py`；`runtime/lockfiles/{cpu,cu126,cu128}.lock`；`src/livetranslate/audio/fbank.py`；`src/livetranslate/core/engine_runtime.py`；`src/livetranslate/core/integrity.py`；`src/livetranslate/modeling/hub_downloader.py`；`tests/core/test_engine_runtime.py`；`tests/core/test_integrity.py`；`tests/audio/test_fbank_parity.py`；`tests/modeling/test_hub_downloader.py`

**修改**：`core/paths.py`、`core/systeminfo.py`、`core/settings.py`、`modeling/manager.py`、`asr/client.py`、`asr/worker.py`、`asr/availability.py`、`asr/engines/sensevoice_onnx.py`、`ui/panel/tabs/vad_tab.py`、`ui/settings_bridge.py`、`app.py`、`updater/swap.py`、`packaging/livetranslate.spec`、`packaging/installer.iss`、`packaging/portable/start.cmd`、`scripts/build_portable.py`、`pyproject.toml`、`.github/workflows/release.yml`、`.github/workflows/ci.yml`、`i18n/{zh,en}.yaml`、`tests/test_architecture.py`、`tests/test_requirements.py`、`README.md`、`CONTRIBUTING.md`、`CLAUDE.md`、`docs/development/engine-packs.md`、`docs/development/licenses.md`、`docs/platform/{macos,remote-asr}.md`、`docs/checklists/g3-macos.md`、`docs/checklists/g7-release.md`

**退役**：`vad_tab.py` 冻结版引擎安装按钮禁用逻辑与 `engine_pack_note` 占位文案；`modeling/manager.py` 内 modelscope/huggingface_hub 的 `snapshot_download` 调用；base 依赖 `modelscope`/`huggingface_hub`；ADR-006 标记为被 ADR-007 取代（计划附录 A 更新）。
