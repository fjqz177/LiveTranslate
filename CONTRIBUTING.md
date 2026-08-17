# Contributing

LiveTranslate is being rebuilt on the `rewrite` branch (see docs/development/重做执行计划.md).

## Commit convention

Conventional Commits: `feat|fix|refactor|chore|docs|test|ci(scope): summary`.
Scopes that exist today: ui, core, modeling, audio, asr, platform, deps, ci,
tests, docs, packaging. No Co-Authored-By trailers.

## Setup

```bash
uv sync --extra engine-funasr --extra engine-whisper
uv run pre-commit install
```

## Quality gates (all must pass before merging)

```bash
uv run ruff check .          # extended ruleset, see pyproject [tool.ruff]
uv run ruff format --check .
uv run pytest tests/         # 453+ tests; engine-marked ones self-skip when models are absent
uv run mypy src              # progressive: core/platform strict, see [tool.mypy]
```

Architecture rules live in `tests/test_architecture.py`: core never imports
Qt/engines, only the ASR worker imports engine backends, the repository root
stays module-free, and the entry shim owns the Windows torch-before-Qt order.
