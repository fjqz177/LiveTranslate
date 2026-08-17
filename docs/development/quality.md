# 质量门与提交规范

## 提交前必须全绿

```bash
uv run ruff check .
uv run ruff format --check .
uv run pytest tests/
uv run mypy src
```

- mypy 分层推进：core/platform 严格；其余层按 重做执行计划.md（同目录）的阶段门逐步收严
- 测试约 450 项；引擎真实模型对拍测试本机执行（CI 以 -m "not platform and not engine" 过滤）
- 打包冒烟（Phase 7+）：uv run pyinstaller packaging/livetranslate.spec && dist/LiveTranslate/LiveTranslate.exe --smoke（exit 0 且日志出现 Smoke OK）

## 提交规范

- Conventional Commits，英文摘要 + 中文说明（本仓库惯例），无 Co-Authored-By
- 示例：phase7a(更新器·打包): 更新清单核心（Ed25519 验签）+ 签名脚本 + PyInstaller onedir spec + 实机构建
- 每阶段一次里程碑提交序列；计划执行记录表同步更新（docs: 前缀）

## 架构守卫

- tests/test_architecture.py：分层依赖方向、入口唯一、仓库根无模块
- tests/test_requirements.py：依赖策略断言（base 无 torch/funasr、extras 边界、引擎 marker）
- tests/core/test_i18n.py：zh/en 键奇偶 + §3.6 文案完整
- tests/core/test_theme.py：主题校验（对比度 ≥7:1 或 ≥2px 描边补偿、单一强调色）

## 文档纪律

- 中文为主；新增 UI 文案必须 zh/en 同源入 i18n yaml（奇偶测试会拦）
- 新增错误文案按 §3.6 表：给出「用户接下来该做什么」，zh/en 双列
- macOS/Linux 真机未验证项一律如实标注（见 docs/checklists/）

