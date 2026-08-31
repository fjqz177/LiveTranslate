# AGENTS.md — 给任何在本仓库工作的 AI 编码代理

本文件是设计给**所有 agent**（Claude Code、Cursor、Copilot、Cline、Codex…）与人的统一协作纪律。规则是机器强制的，不是靠自觉——你只需要**遵守入口，剩下的交给命令**。

## 唯一的门：改代码前/提交前必须跑

```bash
uv run livetranslate-pr          # 权威质量门：lock --check → ruff → mypy → pytest 全量
uv run livetranslate-pr --smoke  # 另加打包冒烟（改到打包/启动路径时）
uv run livetranslate-pr --git-audit  # 另加 .gitignore 自检（防提交运行时数据/生成物）
```

- **`uv run livetranslate-pr` 通过 == 真绿**；任何一步红就停下修，不要绿着你的部分、留下红的交给别人。
- 门里已含 `ruff format --check`——格式不符会红，先 `uv run ruff format .` 再跑门。
- **这条命令是所有 agent/人/CI 共用的唯一权威入口**，不要用别的命令组合代替。

## 提交前必须（M-GUARD 流程契约）

1. **`uv run livetranslate-pr` 全绿** 才算完（含 `ruff format --check`）。任何一步红停下修，不要把红的留给人/CI。
2. **凡动结构 / 配置 / CI**（新增或删除模块、改 pyproject extras、改打包/CI 路径等），**同一 commit** 同步三处真相源：
   - `CLAUDE.md` §8 的 `src/livetranslate/` 模块地图；
   - `docs/development/重做执行计划.md` §0 执行记录表；
   - 若新增/删除模块，重跑 `tests/test_docs_drift.py`（它把 §8 → 磁盘、无已删模块 import、无 cu128/mlx token 固化为 pytest）。
3. **Conventional Commits**（`feat|fix|refactor|chore|docs|test|ci(scope): 英文摘要`，可附中文说明），**无 Co-Authored-By**。
4. **守卫都是门禁内 pytest**（`tests/test_docs_drift.py`、`tests/test_architecture.py`、`tests/test_runtime_requirements.py`、`tests/test_engine_matrix.py` 等），**不要手搓平行 doc-check**——需要新守卫就在 `tests/` 写 pytest 并纳入 `uv run livetranslate-pr`，而不是另起脚本。

## 分支纪律

- 唯一开发线是 **`rewrite`**。小改（格式/文档/单行修复）可直接提交；探索性或跨模块改动走 `feat/xxx` → PR → CI 绿 → squash 进 `rewrite`。
- **禁止 `git push --force` 到 `rewrite`/`main`**（分支保护会挡，别试）。
- `main` 冻结，仅 critical 热修（`hotfix/xxx` → PR → `main`）。

## 提交规范

- Conventional Commits：`feat|fix|refactor|chore|docs|test|ci(scope): 英文摘要`（可附中文说明），**无 Co-Authored-By**。
- 提交前跑 `uv run pre-commit`（自动修格式/空白/秘密/大文件）。
- **不要提交运行时数据**：`settings.json`/`models/`/`data/`/`engines/`/`dist/`/`coverage` 等一律忽略。用 `uv run livetranslate-pr --git-audit` 自检。

## 首选文档

- 权威手册：`CLAUDE.md`（用户级/项目级总索引）。
- 架构红线：`docs/development/architecture.md` + `tests/test_architecture.py`（AST 守护，违反即红）。
- 当前进度与里程碑：`docs/development/重做执行计划.md` §0。

## 一句话总结

**改什么之前，先想到 `uv run livetranslate-pr`。跑绿了才算完。**
