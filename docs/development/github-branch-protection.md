# GitHub 分支保护配置（仓库 Owner 操作，非代码）

`rewrite`/`main` 的分支保护是流程纪律的**第 0 层**——唯一真正"拦得住"的机器强制。任何 agent（Cline/Cursor/Copilot/Codex/Claude Code…）即使绕过了本地 pre-commit 或没跑 `uv run livetranslate-pr`，也**无法越过这一层**。这段配置不能在 CI/代码里推进，必须由仓库 Owner 在 GitHub 设置一次。

> 为什么需要：脚本/文档只能"提醒"；分支保护才"强制"。这是"滴水不漏"的最后一米。

## 配置步骤（Settings → Branches → Add rule）

### `rewrite` 分支
1. **Rule name**：`rewrite`（Branch name pattern 填 `rewrite`）。
2. **Require a pull request before merging** → 勾选（拒绝直接 push；合入必须走 PR）。可留空 `Require approvals` 允许单人 self-approve。
3. **Require status checks to pass before merging** → 勾选 → 在搜索框勾选 `check`（ci.yml 的 `check` job，即 `livetranslate-pr` 全门）。
4. **Block force pushes** → 勾选。
5. **Require branches to be up to date before merging** → 可选勾选（强制基于最新 rewrite）。
6. Save。

### `main` 分支
1. Branch name pattern `main`。
2. 同上：Require PR + Require `check` 状态 + Block force pushes。
3. 额外可勾 **Require review from Code Owners**（若有 OWNERS）。
4. Save。

## 配置后验证
- 直接 `git push origin rewrite` 应**被拒**（提示"protected branch"）。
- `git push origin --force rewrite` 应**被拒**。
- 建 `feat/xxx` PR → 看到 CI `check`（跑 `livetranslate-pr`）→ 全绿后才可 Merge（squash）。
- 若 CI 未运行/失败，Merge 按钮应置灰（受状态检查约束）。

## CLI 版本（可选）
```bash
gh api -X POST repos/{owner}/{repo}/branches/rewrite/protection \
  -f required_status_checks[][context]=check \
  -f enforce_admins=true
```
（以 GitHub REST `branches/{branch}/protection` 端点为准；网页配置更直观。）

## 与 CI 的关系
- `ci.yml` 的 `check` job 跑 `uv run livetranslate-pr`——**与人/agent 本地跑的是同一扇门**。
- 所以"CI 绿" == "`livetranslate-pr` 通过"，二者不可分叉。
