# Contributing

LiveTranslate 在 `rewrite` 分支重做中（见 docs/development/重做执行计划.md），目标平台 Windows 10/11。

## 唯一的质量门

**改代码前 / 提交前先跑一条命令**：

```bash
uv run livetranslate-pr          # lock --check → ruff → format → mypy → pytest 全量
uv run livetranslate-pr --smoke  # + 打包冒烟（改到启动/打包路径时）
uv run livetranslate-pr --git-audit  # + .gitignore 自检（防提交运行时数据）
```

它通过 == 真绿；任何一步红即停下修。这是人、agent、CI 共用的唯一权威入口。

## 分支纪律

- 唯一开发线 **`rewrite`**：小改直提；跨模块/探索改 `feat/xxx` → PR → CI 绿 → squash。
- 禁 force push 到 `rewrite`/`main`；`main` 冻结，仅 critical 热修。
- 发布时 `rewrite` → `main` 一次 PR（CI 全绿 + 人工核验）。

## 提交前必须（M-GUARD 流程契约）

1. **`uv run livetranslate-pr` 全绿** 才算完（含 `ruff format --check`）。任何一步红停下修。
2. **凡动结构 / 配置 / CI**（新增或删除模块、改 pyproject extras、改打包/CI 路径等），**同一 commit** 同步三处真相源：`CLAUDE.md` §8 模块地图、`docs/development/重做执行计划.md` §0 执行记录表；若新增/删除模块，重跑 `tests/test_docs_drift.py`（把 §8 → 磁盘、无已删模块 import、无 cu128/mlx token 固化为 pytest）。
3. **Conventional Commits**（`feat|fix|refactor|chore|docs|test|ci(scope): 英文摘要`，可附中文），**无 Co-Authored-By**。
4. **守卫都是门禁内 pytest**（`tests/test_docs_drift.py`、`tests/test_architecture.py`、`tests/test_runtime_requirements.py`、`tests/test_engine_matrix.py` 等），**不要手搓平行 doc-check**——需要新守卫就在 `tests/` 写 pytest 并纳入 `uv run livetranslate-pr`，而不是另起脚本。

## 提交规范

- Conventional Commits：`feat|fix|refactor|chore|docs|test|ci(scope): 英文摘要`（可附中文），无 Co-Authored-By。
- 提交前 `uv run pre-commit`（自动修格式/空白/秘密/大文件）。
- **勿提交运行时数据**（settings/models/data/engines/dist/coverage）：用 `--git-audit` 自检。
- 改 CHANGELOG / 进度表用 `docs:` 前缀。

## 本地设置

```bash
uv sync --extra engine-funasr --extra engine-whisper
uv run pre-commit install
```

## 架构红线

由 `tests/test_architecture.py`（AST 扫描）守护：core 不 import Qt/引擎；仅 ASR worker 加载引擎；仓库根无 .py；入口 shim 拥有 Windows torch-before-Qt 顺序。违反即测试红。
