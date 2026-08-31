# 引擎矩阵与引擎包分发

## 分发机制（ADR-006 → ADR-007/SelfServe）

| 形态 | 引擎依赖 | 机制 |
|---|---|---|
| 开发版 / uvx | extras：engine-funasr / engine-whisper / engine-sensevoice-onnx / engine-cuda | uv sync --extra |
| PyInstaller 冻结版 | 运行时由内嵌 uv 拉入安装目录 `data\engines` 引擎区（变体 cpu/cu126） | SelfServe（ADR-007）——**P1 运行时管理器未完成**；旧 ADR-006「引擎包 zip」方案已被取代 |

GUI 进程不加载引擎（架构守卫）；只有 worker 子进程 import 引擎后端，缺依赖时优雅降级并给出「安装（N MB）」引导。

## 引擎矩阵（asr/registry ENGINE_REGISTRY）

| 引擎 | 依赖组 | 说明 |
|---|---|---|
| sensevoice-onnx | engine-sensevoice-onnx（空占位） | **推荐默认**（CPU/无 CUDA 时）；base-only/torch-free——fbank 为纯 numpy `asr/fbank.py`，推理走 base onnxruntime，分词器 base sentencepiece；与 funasr 版对拍通过（测试守护）；暂无 ITN 后处理 |
| funasr（SenseVoiceSmall） | engine-funasr | legacy torch 路径；中/日/韩/粤/英；torch |
| whisper（faster-whisper） | engine-whisper | ctranslate2，多语种，尺寸可选；CUDA 平台默认 |
| anime-whisper | engine-whisper | 日文动漫/生肉特化 |
| remote-whisper | 基础依赖 | 远程 GPU 服务器（livetranslate_server 包） |
| mlx / whispercpp | engine-mlx / engine-whispercpp | 死桩/空占位，随 mlx-whisper/whisper-cpp 删除（darwin 专属/无实现）。**Nano 不再是独立 ENGINE**——Nanos 作为 MODEL 活在 legacy "funasr" 引擎的模型下拉下（`engine-nano` 已从 pyproject/registry 删除） |

## 推荐逻辑（asr/registry.recommend_engine）

`recommend_engine(platform, accelerator)`（`src/livetranslate/asr/registry.py`）：

- Windows：CUDA → faster-whisper；CPU → sensevoice-onnx

设置 → 识别 显示推荐标签、所需下载体积与缺失依赖；引擎切换失败自动回退上一引擎。M-MATRIX（2026-08-31）：识别页引擎下拉直接取自 `GUI_ENGINE_ORDER`/`ENGINE_REGISTRY`（userData = registry id，label = registry display_name），`sensevoice-onnx` 已真实可选（不再是 FunASR 别名）；`app.py` 的 `_UI_ENGINE_ALIAS` 已删除，推荐经 `recommend_engine() → ENGINE_REGISTRY[id].engine_type` 解析。

## SelfServe 变化（P0-A5）

- 引擎依赖不再走「引擎包 zip」：改为运行时由内嵌 uv 拉入安装目录 `data\engines` 的引擎区（变体 cpu/cu126/cu128）——P1 运行时管理器已就绪（meta 状态机/uv 执行器/worker 注入/完整性门）。
- 模型下载走 `src/livetranslate/modeling/hub_downloader.py`：httpx 直连 ModelScope / HuggingFace REST；modelscope / huggingface_hub SDK 已从 base 移除。

## 镜像源实测（P2-C3，2026-08-17）

依赖安装的镜像选择只作用于 PyPI；pytorch 索引恒为官方（`download.pytorch.org/whl/<cu>`）。实测依据：

| 源 | PyPI 索引 | pytorch cu 索引 | 实测延迟 |
|---|---|---|---|
| 官方 | ✅ | ✅（唯一可用） | PyPI 447ms / torch 188ms |
| 清华 TUNA | ✅（最快） | 不提供 | 211ms |
| 阿里云 PyPI | ✅ | 不提供 | 819ms |
| 阿里云 pytorch-wheels | — | ❌ 扁平 wheel 目录，**非 PEP 503 索引**，uv 解析失败（dry-run 实证） | 906ms |
| 上交 SJTU pytorch-wheels | — | ❌ 同上（非索引结构） | 2306ms |

结论：`UV_DEFAULT_INDEX`/`--index-url` 用清华或官方即可；torch 大件走官方索引（实测不慢）。未来若出现 PEP 503 化的国内 torch 镜像，在 `core/uv_runner.py` 恢复镜像矩阵。

## 模型缓存

- 源：ModelScope（国内）/ HuggingFace（国际），hub 设置可切
- 下载：断点续传 + 真实进度 + 可取消；校验失败自动重下；磁盘不足给体积提示
- 清理：设置 → 数据与存储 → 模型缓存（占用/删除/打开目录）

## 已知取舍（如实记录）

- sensevoice-onnx 引擎暂无 ITN（逆文本归一）后处理，输出与 funasr 版有轻微差异（数字/标点风格）
- 冻结 bundle 已瘦身（SelfServe P0-A2 移除 modelscope / huggingface_hub SDK，约 626→188MB）；残余传递依赖后续轮次继续收紧 excludes
