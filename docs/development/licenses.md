# 许可快照

> 状态：**部分完成**——依赖与模型许可整理如下；SenseVoice 模型许可的最终结论**待人工复核后归档**（计划要求在其成为默认引擎前完成；当前推荐默认引擎为 sensevoice-onnx（ONNX 导出，模型 SenseVoiceSmall），funasr 为 legacy torch 路径）。

## 应用代码

- LiveTranslate 自身代码：MIT（见仓库根 LICENSE）

## 主要运行时依赖（base）

| 依赖 | 许可 |
|---|---|
| PyQt6 | GPLv3 / 商业双许可（发行打包需确认 GPL 合规或商业授权） |
| onnxruntime | MIT |
| numpy | BSD-3-Clause |
| openai | Apache-2.0 |
| httpx / PyYAML / pydantic / platformdirs / psutil / pysbd / cryptography / packaging | MIT / Apache-2.0 / BSD（各包 METADATA 为准） |
| PyAudioWPatch | MIT |

> SelfServe P0-A2 起 modelscope / huggingface_hub 已从 base 移除（模型下载改由 `modeling/hub_downloader.py` httpx 直连）；二者仅作为 engine-funasr 的传递依赖存在（Apache-2.0）。

## 引擎 extras（可选安装）

| 依赖 | 许可 |
|---|---|
| funasr / torch / torchaudio / transformers / librosa | Apache-2.0 / BSD-3-Clause / Apache-2.0 / ISC |
| modelscope / huggingface_hub（engine-funasr 传递依赖） | Apache-2.0 |
| faster-whisper / ctranslate2 | MIT |

## 模型权重

| 模型 | 许可 | 状态 |
|---|---|---|
| Silero VAD | CC BY-NC 4.0（非商用）——商用场景需替换 | 已记录 |
| SenseVoiceSmall（iic/SenseVoiceSmall，ModelScope） | 以 ModelScope 模型卡为准 | **待复核归档** |
| faster-whisper 系列（Systran） | 以 HuggingFace 模型卡为准 | 以模型卡为准 |
| Whisper（OpenAI） | MIT | 已记录 |

## 供应链信任与模型代码执行风险（SEC-4 记录）

- **已接受风险**：SenseVoice/FunASR 模型经 `hub_downloader` 按 revision 下载并在 worker 进程内以 `trust_remote_code=True` 加载（`asr/engines/sensevoice.py`、`asr/engines/funasr_nano.py`、vendored funasr_nano）——若上游仓库被攻破，攻击面 = worker 进程内代码执行。
- **缓解（2026-08-20 落地）**：① 下载经 `hub_downloader` 逐文件 sha256 校验（hub 提供时）；② 下载路径穿越校验（`_safe_dest`，拒绝 `..`/绝对路径/保留设备名）；③ silero torch.hub 回退 pin 到稳定 tag `v5.1`（不再跟随可变 master）；④ relaxed-SSL 回退默认关闭（`LIVETRANSLATE_RELAX_SSL=1` 显式门控）。
- **残余缺口（待 D13/后续）**：ASR 模型仓库的**固定 revision pin** 尚未落实（ModelScope 树接口按文件返回各自 revision，无法整体 pin；HF 侧可达时补）；trust_remote_code 的模型侧消除需上游模型改为纯权重加载。

## 发布前待办

- [ ] SenseVoice 模型许可复核归档（docs/development/licenses.md 本页）
- [ ] 依赖 license 快照生成脚本（pip-licenses/uv 依赖树导出）接入发布检查单
- [ ] PyQt6 发行许可确认（GPL vs 商业）
