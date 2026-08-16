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
| sensevoice-onnx | engine-sensevoice-onnx（空占位） | **推荐默认**（CPU/无 CUDA 时）；基础依赖 onnxruntime 即可跑；与 funasr 版对拍通过（测试守护）；暂无 ITN 后处理 |
| funasr（SenseVoiceSmall） | engine-funasr | legacy torch 路径；中/日/韩/粤/英；torch |
| whisper（faster-whisper） | engine-whisper | ctranslate2，多语种，尺寸可选；CUDA 平台默认 |
| anime-whisper | engine-whisper | 日文动漫/生肉特化 |
| remote-whisper | 基础依赖 | 远程 GPU 服务器（livetranslate_server 包） |
| mlx / whispercpp / nano | engine-mlx / engine-whispercpp / engine-nano | **extras 为空占位，绑定待 D13 spike 锁定**（pyproject 三组均为空列表），未落地能力 |

## 推荐逻辑（asr/registry.recommend_engine）

`recommend_engine(platform, accelerator)`（`src/livetranslate/asr/registry.py`）：

- Windows：CUDA → faster-whisper；CPU → sensevoice-onnx
- macOS：sensevoice-onnx（D13 spike 再定 whisper-cpp vs mlx-whisper）
- Linux：同 Windows——CUDA → faster-whisper；CPU → sensevoice-onnx

设置 → 识别 显示推荐标签、所需下载体积与缺失依赖；引擎切换失败自动回退上一引擎。

## SelfServe 变化（P0-A5）

- 引擎依赖不再走「引擎包 zip」：改为运行时由内嵌 uv 拉入安装目录 `data\engines` 的引擎区（变体 cpu/cu126）——P1 运行时管理器未完成，实施中。
- 模型下载走 `src/livetranslate/modeling/hub_downloader.py`：httpx 直连 ModelScope / HuggingFace REST；modelscope / huggingface_hub SDK 已从 base 移除。

## 模型缓存

- 源：ModelScope（国内）/ HuggingFace（国际），hub 设置可切
- 下载：断点续传 + 真实进度 + 可取消；校验失败自动重下；磁盘不足给体积提示
- 清理：设置 → 数据与存储 → 模型缓存（占用/删除/打开目录）

## 已知取舍（如实记录）

- sensevoice-onnx 引擎暂无 ITN（逆文本归一）后处理，输出与 funasr 版有轻微差异（数字/标点风格）
- 冻结 bundle 已瘦身（SelfServe P0-A2 移除 modelscope / huggingface_hub SDK，约 626→188MB）；残余传递依赖后续轮次继续收紧 excludes
