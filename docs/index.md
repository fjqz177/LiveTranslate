# LiveTranslate 文档

LiveTranslate：采集系统声音 → 语音识别 → LLM 翻译 → 实时双语字幕。**中文为主要文档语言**；英文 README 见仓库根 README_en.md。

> 文档以 GitHub 直接渲染为准；mkdocs-material 站点配置见仓库根 mkdocs.yml（Pages 部署工作流待加）。

## 用户指南

- [快速开始](guide/quickstart.md) — 安装、首次向导、5 分钟上手
- [翻译服务配置](guide/translation.md) — API 模板、密钥、代理、提示词、流式/JSON、计费
- [字幕与 OBS](guide/subtitles-obs.md) — 悬浮窗、字幕窗、主题、样式、减少动效
- [热键、托盘与更新](guide/hotkeys-and-tray.md) — 全局热键重绑、托盘、单实例、诊断、应用内更新

## 平台指南

- [Windows](platform/windows.md) — WASAPI、麦克风隐私开关、SmartScreen
- [macOS](platform/macos.md) — 屏幕录制/麦克风权限、BlackHole、三级链
- [Linux](platform/linux.md) — PipeWire/PulseAudio、Wayland 降级、托盘

## 参考

- [常见问题](faq.md)
- [隐私与数据](privacy.md)
- [发布流程](release.md) — 版本、签名、latest.json、检查单

## 开发者

- [架构](development/architecture.md) — 分层、线程/进程模型、路径规则
- [质量门与提交规范](development/quality.md)
- [引擎矩阵与引擎包](development/engine-packs.md)
- [更新体系](development/updater.md) — §4.9 清单格式、Ed25519、sidecar

## 验收清单

- [G3 macOS 真机验收](checklists/g3-macos.md)（待执行，如实标注）
- [G4 Linux 真机验收](checklists/g4-linux.md)（待执行，如实标注）
- [G6 用户试跑](checklists/g6-user-test.md)（待执行，如实标注）
- [G7 分发全链路冒烟](checklists/g7-release.md)（待执行，如实标注）

