# 远程 Whisper ASR（局域网 GPU 服务器）

把语音识别放到一台**独立的 GPU 机器**上跑，LiveTranslate 通过 HTTP 与它通信。
适用于运行 LiveTranslate 的电脑没有 NVIDIA GPU（CPU-only faster-whisper 对实时来说太慢）、
但局域网里另有一台带 GPU 机器的场景。

```
LiveTranslate（本机） ──HTTP──> livetranslate-server（GPU 机器） ──> faster-whisper / CUDA
      RemoteASREngine                /transcribe, /health
```

## 1. 在 GPU 机器上运行服务

需要 Python 3.10+ 与 NVIDIA GPU。服务端是 workspace 里的**独立包
`livetranslate-server`**（源码在 `src/livetranslate_server`，FastAPI + faster-whisper），
不是主包的一部分；faster-whisper 由该服务端包自身的 dependencies 声明（主包 base 不含它，
它在主包的 `engine-whisper` extra 里）。在仓库内安装并启动：

```bash
uv sync --package livetranslate-server
# 运行必须带 --package：直接 uv run livetranslate-server 会报 program not found
uv run --package livetranslate-server livetranslate-server --host 0.0.0.0 --port 8765 --model large-v3 --device cuda --compute-type float16
```

（如果服务端机器不用 uv，也可用等价方式装齐依赖后运行：
`pip install faster-whisper fastapi uvicorn numpy`，再执行 `livetranslate-server ...`）

`--model` 接受任意 faster-whisper 尺寸：`tiny`、`base`、`small`、`medium`、`large-v3`。
8 GB 显存下 `large-v3`（float16）约用 4 GB、精度最高；`medium` 更轻量。模型首次运行
时从 Hugging Face 下载。

当日志显示 `Uvicorn running on http://0.0.0.0:8765` 时即就绪：

```bash
curl http://localhost:8765/health      # {"status":"ok","model":"large-v3"}
```

### CUDA 运行库

CTranslate2（faster-whisper 的后端）需要 CUDA 12 的 cuBLAS + cuDNN 9 在库路径上。
如果遇到 `Library libcublas.so.12 is not found`：

```bash
uv pip install nvidia-cublas-cu12 nvidia-cudnn-cu12
export LD_LIBRARY_PATH=`python3 -c 'import os, nvidia.cublas.lib, nvidia.cudnn.lib; print(os.path.dirname(nvidia.cublas.lib.__file__) + ":" + os.path.dirname(nvidia.cudnn.lib.__file__))'`
```

（或改用系统 CUDA toolkit 安装。）

### 模型下载慢？

启动前设置 Hugging Face 镜像：

```bash
export HF_ENDPOINT=https://hf-mirror.com
```

### 作为服务运行（可选，Linux/systemd）

让服务开机自启、失败自动重启：

```ini
# /etc/systemd/system/asr.service
[Unit]
Description=LiveTranslate Remote ASR Server
After=network-online.target

[Service]
User=youruser
WorkingDirectory=/home/youruser
Environment=HF_ENDPOINT=https://hf-mirror.com
ExecStart=/usr/bin/livetranslate-server --host 0.0.0.0 --port 8765 --model large-v3 --device cuda --compute-type float16
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable --now asr.service
journalctl -u asr.service -f          # 跟踪日志
```

> 注意：`ExecStart` 指向已安装的 `livetranslate-server` 控制台脚本（例如 pip 装到
> 系统/虚拟环境后位于 `/usr/bin` 或对应 venv 的 `bin` 下）；不要用已迁移的
> `server/asr_server.py` 旧路径。

## 2. 在 LiveTranslate 中指向服务器

1. 打开 **设置 → 识别**。
2. 把 **ASR 引擎** 设为 **Remote Whisper（远程 GPU 服务器）**。
3. 在 **Remote ASR Server URL** 填入地址，例如 `http://192.168.1.10:8765`。

识别此时在 GPU 机器上运行，本地无需下载 ASR 模型；翻译仍使用「翻译」页里配置的模型。

## HTTP API

| Method | Path | Body | Response |
|--------|------|------|----------|
| `POST` | `/transcribe` | `[uint32 lang_len][lang bytes][float32 PCM 16 kHz mono]` | `{"text", "language", "elapsed"}` |
| `GET`  | `/health` | — | `{"status": "ok", "model": "..."}` |

`lang_len` + `lang` 是可选的语种提示（例如 `de`）；发送长度 `0`（或 `auto`）让 Whisper
自动检测。
