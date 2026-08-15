# 引擎矩阵与引擎包分发

## 双轨分发（ADR-006）

| 形态 | 引擎依赖 | 机制 |
|---|---|---|
| 开发版 / uvx | extras：engine-funasr / engine-whisper / engine-sensevoice-onnx / engine-cuda | uv sync --extra |
| PyInstaller 冻结版 | 无 pip | **引擎包（engine pack zip）**：下载 → sha256 校验 → 解压进应用目录引擎区 → 重启 worker；失败回滚删除 |

GUI 进程不加载引擎（架构守卫）；只有 worker 子进程 import 引擎后端，缺依赖时优雅降级并给出「安装（N MB）」引导。

## 引擎矩阵（asr/registry ENGINE_REGISTRY）

| 引擎 | 依赖组 | 说明 |
|---|---|---|
| funasr（SenseVoiceSmall） | engine-funasr | 默认推荐；中/日/韩/粤/英；torch |
| sensevoice-onnx | 基础依赖（onnxruntime） | 同模型 torch-free 推理；与 funasr 版对拍通过（测试守护）；暂无 ITN 后处理 |
| whisper（faster-whisper） | engine-whisper | ctranslate2，多语种，尺寸可选 |
| anime-whisper | engine-whisper | 日文动漫/生肉特化 |
| remote-whisper | 基础依赖 | 远程 GPU 服务器（livetranslate_server 包） |
| mlx / whispercpp / nano | engine-mlx 等 | macOS/Linux 轻量路线，按计划预留 |

## 推荐逻辑

- recommend_engine(平台, 加速器)：macOS+Metal → mlx 路线；Windows/Linux+CPU → whisper（ctranslate2）；中文向 → funasr
- 设置 → 识别 显示推荐标签、所需下载体积与缺失依赖；引擎切换失败自动回退上一引擎

## 模型缓存

- 源：ModelScope（国内）/ HuggingFace（国际），hub 设置可切
- 下载：断点续传 + 真实进度 + 可取消；校验失败自动重下；磁盘不足给体积提示
- 清理：设置 → 数据与存储 → 模型缓存（占用/删除/打开目录）

## 已知取舍（如实记录）

- sensevoice-onnx 引擎暂无 ITN（逆文本归一）后处理，输出与 funasr 版有轻微差异（数字/标点风格）
- 冻结 bundle 暂未瘦身：modelscope 间接拉入 transformers（624MB），后续轮次收紧 excludes

