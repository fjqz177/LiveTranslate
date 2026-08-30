# 从零到打包：一张卡（LiveTranslate 开发者速查）

> 目标：5 分钟内把整条开发-打包链路在脑子里摆平。**所有操作都是 uv 命令，
> 不需要任何其他工具**（打包底层用 Windows 自带的 PowerShell 脚本，由 uv 命令代跑）。
> 细节在 `docs/development/architecture.md` 与 `改造执行手册.md`，坑位记录在 `CLAUDE.md` §17。

## 1. 心智模型：只有两套世界

| | 开发态（写代码） | 打包态（出产物） |
|---|---|---|
| 你跑的是 | `uv run livetranslate`（源码） | `dist\` 里的 exe（冻结产物） |
| 依赖在哪 | 仓库的 `.venv`（含引擎） | 安装目录 `data\engines`（**首次运行按需下载，几 GB**） |
| 数据在哪 | 仓库根（settings/logs/transcripts/models，已 gitignore；`LIVETRANSLATE_PLATFORM_DIRS=1` 才退回平台目录） | 安装目录 `data\` |
| 引擎缺失时 | `uv sync --extra` 装上 | GUI 里一键装（内嵌 `tools\uv.exe` 完成） |

记住一条：**打包产物永远不带引擎，引擎是用户机器上按需装的**——这是刻意的设计（否则安装包 4GB+）。

## 2. 从零配置（clone 之后，全部 uv）

```powershell
git clone https://github.com/fjqz177/LiveTranslate
cd LiveTranslate

# 1) 装 uv（唯一的系统级前置；uv 自己管理 Python，不需要系统 Python）
winget install astral-sh.uv

# 2) 装开发依赖（按显卡二选一；国内网络加镜像前缀）
uv sync --extra engine-funasr --extra engine-whisper          # NVIDIA 显卡
uv sync --extra engine-funasr --extra engine-whisper ^
  --index "pytorch=https://download.pytorch.org/whl/cpu" --index-strategy unsafe-best-match   # 无 N 卡
# 国内镜像：$env:UV_DEFAULT_INDEX="https://pypi.tuna.tsinghua.edu.cn/simple"; 再跑上面的 sync

# 3) 跑起来
uv run livetranslate
```

### 2.1 在全新机器（无开发环境）上打包

除了上面的 uv + `uv sync`，**什么都不用装**——打包脚本会自动搞定其余依赖：

| 依赖 | 脚本怎么处理 |
|---|---|
| 引擎解释器 CPython 3.12 | `uv sync` 自动下载到 `%APPDATA%\uv\python`，打包第 4b 步复制进产物 `tools\python` |
| 产物内嵌 uv.exe | 优先复制本机 uv（就在 PATH 里）；无则 pinned 下载（多源回退） |
| Inno Setup 编译器 | 自动装（winget 优先 → 直装 `.tools\`，多源下载 + 大小校验） |
| Inno 中文语言文件 | 缺失时自动拉取（issrc 多源回退） |
| PowerShell | 用系统自带的 Windows PowerShell 5.1 即可（本机实测全链通过），无需装 PowerShell 7 |
| C++ 编译器 | **不需要**（全部依赖都是预编译 wheel，PyInstaller 不编译 C） |

打包命令照旧：`uv run livetranslate-package -SetupOnly`（或全套不加开关）。

国内网络额外提示：uv 下载托管 Python 走 GitHub，慢时可设
`$env:UV_PYTHON_INSTALL_MIRROR`（uv 官方支持 `--mirror`，如公司/高校镜像）；
脚本内 GitHub 直连均已带 gh-proxy 回退。

## 3. 日常开发：2 条 uv 命令

```powershell
uv run livetranslate        # 启动
uv run livetranslate-check  # 提交前全绿门（ruff + format + pytest + mypy，一个命令跑完）
```

## 4. 打包：1 条 uv 命令

```powershell
uv run livetranslate-package -SetupOnly   # 只要 setup.exe（约 2 分钟）→ dist\LiveTranslate-0.1.0-setup.exe
uv run livetranslate-package              # 全套（+ sidecar + 便携 zip；引擎由运行时按需下载，不再预装）
```

**打包与开发环境互不干扰**：打包第 1 步会把 `.venv` 剪成基础依赖（保证产物干净），
结束后**自动恢复**引擎 extras（脚本 `[post] restoring engine extras`，失败中断时也会恢复）；
若你手动中断了脚本，重跑一次第 2 步的 `uv sync --extra ...` 即可。

产物含义（都在 `dist\`；体积基线 2026-08-18 实测）：

| 文件 | 是什么 |
|---|---|
| `LiveTranslate-0.1.0-setup.exe` | 用户安装包 84MB（引擎首启按需下载） |
| `LiveTranslate\` | 绿色主程序，双击即用 |
| `LiveTranslate-portable-0.1.0.zip` | 便携版 128MB（含 `tools\uv.exe` + `tools\python`） |
| `tools\uv.exe` + `tools\python\` | 引擎运行时安装器与其声明的 CPython 3.12，打包链自动捆绑，**别删**；运行期永远不发现用户机 Python |

## 5. 测试

```powershell
uv run livetranslate-check                 # ruff + pytest（527 项）+ mypy，一个命令
uv run livetranslate --smoke              # 开发版冒烟（offscreen，10 秒自动退出）
uv run pre-commit install                 # 可选：提交时自动跑 hooks（新 clone 后跑一次）
# 冻结版冒烟由打包命令自动执行（exit 0 + 日志 Smoke OK）
```

## 5.1 进阶（平时不用）

```powershell
# 远程 GPU ASR 服务（workspace 第二包，运行必须带 --package）
uv run --package livetranslate-server livetranslate-server --host 0.0.0.0 --port 8765

# 重新生成引擎变体 requirements（改了引擎依赖 pin 之后才需要）
uv run python scripts/build_runtime_variants.py
```

## 6. 最容易懵的 4 个问题

1. **"打包完我的开发环境怎么坏了？"** — 没坏。重跑第 2 步的 `uv sync` 恢复。
2. **"为什么安装包才 84MB？"** — 引擎在用户首次运行时下载（cu128≈4.5GB /
   cpu≈1.5GB），但解释器是包内置的（`tools\python`），用户机不需要装任何东西；
   体积目标 200MB 内。
3. **"用户数据在哪？"** — 安装目录 `data\`（升级/卸载默认都保留，卸载勾选才删）。
4. **"打包脚本内部做了什么？"** — 不用记。`scripts/package_windows.ps1` 是唯一入口，
   11 步顺序（sync→requirements→onedir→sidecar→uv.exe→python→iscc→便携→冒烟→sha256）写在该脚本头部。
