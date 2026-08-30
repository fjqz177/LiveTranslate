# 仓库开发流程纪律建设（多 agent 兼容）完整执行方案

> **日期**：2026-08-30 ｜ **状态**：可执行（已获用户拍板：全链硬门+打包冒烟 / 仓库内单命令权威门 / 单一 rewrite+PR 门）
> **类别**：architectural（git / CI / agent 协作 / 质量门 / .gitignore 五面）
> **合并**：本方案取代 `2026-08-30-dev-workflow-discipline.md` 初稿，并把 `.gitignore` 审计 + cu128 死链清理并入。

## 1. 问题与根因

### 1.1 用户痛点
- 仓库开发流程纪律性不足；用不同 agent 开发，各自为政。
- `.gitignore` 多次漏条目（`data/` 没挡、`runtime/` 没细分、coverage 产物漏），导致运行时数据/生成物被误提交。

### 1.2 根因
1. **纪律靠人脑记忆**：质量门写在 CLAUDE.md/CONTRIBUTING，接手的 agent 不读就漏。
2. **同一门有三处实现**（pre-commit / `devtools.check_main` / CI），迟早漂移，没有单一权威入口。
3. **无机器强制层**：可直接 push 到 rewrite/main；无分支保护、无 PR 门禁——agent 绕过本地照样合入。
4. **`.gitignore` 是"事后补救"而非"前置防线"**：靠人记，不是机器扫。

### 1.3 方案原则
> **把纪律下沉成机器强制门槛**：任何 agent 指向仓库内唯一权威入口（`uv run livetranslate-pr`）；GitHub 分支保护是不绕过的一米；`.gitignore` + `--git-audit` 把"误提交"从"事后发现"变成"提交前自检"。

## 2. 分层架构

```
第0层  GitHub 分支保护   rewrite/main 拒直接 push；[必过] CI 全绿才可合并；禁 force push
第1层  单命令权威门       uv run livetranslate-pr = ruff + format + mypy + pytest 全量 + uv lock --check (+ --smoke + --git-audit)
第2层  提交钩子 pre-commit  快反馈+自动修（ruff --fix / format / gitleaks / whitespace / large-file / merge-conflict）
第3层  发布门 release.yml    PyInstaller 冻结 + --smoke + 产物 sha256 + latest.json 验签
底部   .gitignore + git-audit   挡住运行时数据/生成物；提交前自检暂存区该忽略而未忽略的文件
```

## 3. 权威入口与多 agent 兼容

### 3.1 单命令门 `uv run livetranslate-pr`
- pyproject `[project.scripts]` 新增 `livetranslate-pr = "livetranslate.devtools:gate_main"`。
- `devtools.gate_main()`：复用现有 `_GATE` 并增强：
  - 每步命令改 `uv run` 前缀（agent 未激活 venv 也能跑）。
  - `_GATE` 追加 `uv lock --check`。
  - flags：`--smoke`（跑 `livetranslate --smoke` 打包冒烟）、`--git-audit`（跑 gitignore 审计）。
  - 首个失败即停 + 打印失败步骤；返回非 0。
  - 保留 `check_main` 为向后兼容别名（`livetranslate-check` 不变）。

### 3.2 文件（所有 agent 指向权威入口）
| 文件 | 动作 |
|---|---|
| `AGENTS.md` | **新增**：任何 agent 在 `git add` 前必须 `uv run livetranslate-pr`；禁止绕过分支保护；改 CHANGELOG 用 `docs:` 前缀。 |
| `CLAUDE.md` | §4 质量门指向 `uv run livetranslate-pr`；§5 提交规范补 PR 纪律与"提交前跑 git-audit"。 |
| `CONTRIBUTING.md` | 重写为单命令门 + 分支纪律 + PR 门禁三节。 |
| `.github/pull_request_template.md` | **新增**：PR 描述必填"质量门已跑（uv run livetranslate-pr）+ 有无模型/冻结产物改动"。 |

### 3.3 为什么不做各 agent 全局配置
换机器就丢、各 agent 各写各。仓库内自描述（AGENTS.md + 单命令门）让任何 agent 进仓库即照做，不绑定单一 agent。

## 4. Git 与分支纪律

### 4.1 分支模型
```
rewrite (唯一开发线, 受保护)
├─ 直接提交  小改/自审（格式/文档/单行修复）
├─ feat/xxx  探索性/需评审 → PR → CI 绿 → squash 进 rewrite
└─ release   rewrite → main 一次 PR（CI 全绿 + 人工核验）
main (冻结, 受保护) —— 仅 critical 热修 (hotfix/xxx → PR → main)
```

### 4.2 GitHub 分支保护（第0层，需 Owner 在仓库 Settings→Branches 配置）
| 分支 | 规则 |
|---|---|
| `rewrite` | 拒直接 push；接受 PR；合并前必过 CI（Require status check `check`）；禁 force push；≥1 review（允许 self-approve 供单人）。 |
| `main` | 同上 + 禁止跳过 CI 合入。 |

**落地步骤**（Owner 执行一次，非代码）：
1. Settings → Branches → Add rule → `rewrite`。
2. 勾 Require a pull request before merging + Require status checks → 选 `check`。
3. 勾 Block force pushes。
4. 对 `main` 重复。若用 CLI：`gh api -X POST repos/{owner}/{repo}/rules/branches/rewrite -f required_status_checks[][context]=check`（详略以 GitHub 文档为准）。

### 4.3 提交规范
- Conventional Commits（现有）+ 无 Co-Authored-By（已有）。
- 新增：禁 force push 到 rewrite/main（被保护分支挡）；禁提交 gitignored 运行数据（`--git-audit` 自检）。
- 小改可直提；模型/引擎/冻结产物/跨模块改动必须走 PR。

## 5. CI 流水线

### 5.1 `ci.yml`
- `windows-latest`：`uv lock --check` + **`uv run livetranslate-pr`**（权威裁决，含 ruff+mypy+pytest）+ `uv sync`。
- 保留 `smoke-cpu`（workflow_dispatch 手动）。

### 5.2 `release.yml`
- `windows-latest` build → `package_windows.ps1`（含冻结 `--smoke`）→ `update-manifest`（ubuntu）验签 latest.json。
- 增强：Release Notes 显式记录 `Smoke OK` + 产物 sha256（供 G7 检查单）。

### 5.3 `release-please.yml`：保留。

## 6. `.gitignore` 加固 + cu128 死链清理

### 6.1 `.gitignore` 追加（已逐项 `git check-ignore` 验证）
```
# Frozen/unified data root: EVERYTHING lives under <install>/data (and dev
# writes to the repo root too when running a frozen build / --smoke there).
/data/

# Test coverage artifacts
.coverage
coverage.xml
htmlcov/

# Linux packaging residue (removed in Windows-only scope)
/debian/

# runtime/ only pins variant requirements; anything else is runtime noise
/runtime/*.txt
!/runtime/requirements/*.txt
```

### 6.2 cu128 死链清理（Windows-only 收敛后 cu128 已不在 VARIANTS）
| 位置 | 动作 |
|---|---|
| `runtime/requirements/cu128.txt`（1771 行） | `git rm`（死产物，`.gitignore` 挡不住已跟踪项） |
| `scripts/build_runtime_variants.py` | 删 `("cu128", …)` 条目 + docstring 提及 |
| `scripts/package_windows.ps1` | "cpu, cu126, cu128" → "cpu, cu126" |

### 6.3 `--git-audit`（把误提交从"事后"变"提交前"）
`devtools.gate_main(--git-audit)` 新增逻辑：用 `git status --porcelain` + `git check-ignore` **反向扫暂存区/工作区**，列出"将被提交、但本应被 `.gitignore` 忽略"的文件，退出非 0 提示修复。供 agent/人提交前自检。

## 7. 实现清单（Phase 1–4，每段独立可回滚 + 质量门全绿）

### Phase 1 — 单命令权威门（纯新增，最小）
1. `src/livetranslate/devtools.py`：`_GATE` 改 `uv run` 前缀 + 追加 `uv lock --check`；新增 `gate_main(*, smoke=False, git_audit=False)`；`check_main` 保留为别名。
2. pyproject `[project.scripts]`：新增 `livetranslate-pr = "livetranslate.devtools:gate_main"`。
3. `tests/test_devtools.py`：AST/纯逻辑断言 `_GATE` 含 ruff/mypy/pytest/`lock --check` 且前缀 `uv run`；不真跑门。
4. 验证：`uv run livetranslate-pr` 能跑通。

### Phase 2 — `.gitignore` + cu128 + git-audit
1. `.gitignore` 追加 §6.1 规则。
2. 删 cu128 三处（`git rm runtime/requirements/cu128.txt` + `build_runtime_variants.py` + `package_windows.ps1`）。
3. `devtools.gate_main` 实现 `--git-audit` 反向扫描。
4. 验证：`git check-ignore data/models` = ignored；`uv run livetranslate-pr --git-audit` 通过。

### Phase 3 — 文档立权威入口 + agent 兼容
1. 新增 `AGENTS.md`。
2. 改 `CONTRIBUTING.md`（单命令门 + 分支纪律 + PR 门禁）。
3. 改 `CLAUDE.md` §4/§5。
4. 新增 `.github/pull_request_template.md`。

### Phase 4 — CI/发布对齐 + 分支保护说明
1. `ci.yml`：`ruff check` → `uv run livetranslate-pr`。
2. `release.yml`：Release Notes 记录 Smoke OK + sha256。
3. workflow YAML 语法校验（python yaml.safe_load）。
4. 分支保护配置说明（写进仓库 docs，Owner 执行，非代码段，见 §4.2）。

## 8. 验收 DoD
- [ ] `uv run livetranslate-pr` 一条命令跑全门（ruff+mypy+pytest+lock），`--smoke`/`--git-audit` 生效。
- [ ] `.gitignore` 挡住 data/、coverage/、debian/、runtime 杂项（`git check-ignore` 验证）。
- [ ] cu128 死链清除（grep 无 cu128 引用残留，除历史注释）。
- [ ] AGENTS.md/CLAUDE.md/CONTRIBUTING 都指向同一权威入口。
- [ ] ci.yml 用单命令门做权威裁决。
- [ ] rewrite/main 受分支保护（Owner 配置后验证：直接 push 被拒、PR 合并需 CI 绿）。
- [ ] 全量 pytest + mypy + ruff 全绿；`uv run livetranslate-pr` 通过。

## 9. 非目标 / 权衡
- **pre-commit 不塞全量 pytest/mypy**（提交 ~80s 太慢；留第1层门）。pre-commit 只快反馈+自动修。
- **不改 Windows-only 架构**：本方案纯流程纪律，不碰业务分层。
- **分支保护在 GitHub 仓库侧**（非代码），文档给步骤、Owner 执行——任何 agent 绕不过（这正是目的）。
- **不引入 justfile/make**（仓库已用 uv scripts）。
