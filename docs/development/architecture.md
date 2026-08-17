# 架构

> 依据：src/livetranslate 分层 + tests/test_architecture.py 依赖守卫。

## 分层（依赖单向向下）

```
src/livetranslate/__main__.py    唯一入口：cache 环境 → torch（win32，可选）→ app.main()
  |-- app.py                    组合根：setup_logging、LiveTranslateApp、main()
  |-- core/                     纯核心：无 Qt、无引擎（i18n/settings/paths/pipeline/translator/segment_text/theme/benchmark/transcript_writer/systeminfo/diagnostics/errors/updater）
  |-- modeling/                 模型注册表/缓存/下载（models_dir 参数化）
  |-- audio/                    采集后端 + resample + VAD（onnxruntime）
  |-- asr/                      ASR 协议/worker 子进程/客户端/引擎
  |-- platform/                 平台抽象：热键/系统集成/窗口/权限（每 OS 一后端）
  |-- ui/                       全部 Qt：悬浮窗/面板/向导/诊断/图标
  |-- updater/                  sidecar 换血（无 Qt，独立冻结）
```

硬规则（架构测试守护）：core 不 import Qt；modeling/audio/asr 不 import Qt/ui；ui 不 import asr/engines（只有 worker 进程加载引擎）；app 是组合根，包内无人 import 它（除 __main__）；仓库根无 .py 模块。

## 线程 / 进程模型

| 实体 | 职责 |
|---|---|
| 主线程 | Qt 事件循环（全部 UI） |
| 采集线程 | Pipeline 读音频块 + VAD |
| ASR 队列线程 | 段排队 + AsrController.transcribe |
| ASR worker 进程 | 引擎后端与模型推理（multiprocessing.Pipe）；崩溃自动重启 |
| 翻译线程池 | LLM 请求（8 workers）；额外语言并行 |
| sidecar 进程 | 便携更新换血（独立冻结 exe） |

跨线程 UI 更新一律 Qt 信号；ASR 就绪状态由 AsrController.ready 跟踪。

## 配置与数据

- config.yaml：出厂默认（音频/ASR/翻译/字幕）
- settings.json：运行时设置，原子写入；统一数据根 = 应用目录（冻结版安装目录 `data\`，开发版仓库根，`LIVETRANSLATE_PLATFORM_DIRS=1` 退回 platformdirs）；旧 platformdirs 设置与旧版 user_settings.json 一次性单向迁移（原文件保留）
- 模型缓存：数据根 `models/`；退回 platformdirs 时旧仓库根 models/ 仍优先；apply_cache_env() 先于 torch 导入设置 MODELSCOPE_CACHE/HF_HOME/TORCH_HOME
- 引擎区：数据根 `engines/`（冻结版运行时引擎 venv）；冻结版内嵌 uv 的缓存经 `UV_CACHE_DIR` 钉在数据根 `uv-cache`，不写用户 profile
- 转录/日志目录见 privacy.md

## 关键机制

- **引擎矩阵**：asr/registry ENGINE_REGISTRY + recommend_engine（按平台/加速器推荐）；引擎 extras 缺依赖时 worker 优雅降级（用户可见提示）
- **错误分类**：core/errors.classify_translate_error → §3.6 文案，三面一致（行内/横幅/诊断卡）
- **更新体系**：core/updater（清单验签/比对/下载校验）+ updater/swap（sidecar）——详见 development/updater.md
- **减少动效**：platform/window.prefers_reduced_motion（Windows SPI/macOS defaults），设置键 reduce_motion 双向应用
- **单实例**：平台锁 + QLocalServer 唤醒通道（ui/single_instance.py）

