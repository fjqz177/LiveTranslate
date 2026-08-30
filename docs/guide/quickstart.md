# 快速开始

> 目标：5 分钟内看到第一条双语字幕。完整任务清单见 docs/checklists/g6-user-test.md。

## 1. 安装

### 方式 A：开发版（uv）

```bash
uv sync --extra engine-funasr --extra engine-whisper
uv run livetranslate
```

CPU-only torch：追加 `--index "pytorch=https://download.pytorch.org/whl/cpu" --index-strategy unsafe-best-match`。

### 方式 B：安装包

- Windows：setup.exe（安装后全部数据在安装目录 `data\` 下；首次打开联网下载引擎运行时进 `data\engines`）

## 2. 首次向导

1. **识别语言**：默认「自动检测」（SenseVoice 自动区分中/日/韩/粤/英；其他引擎建议固定语言）
2. **翻译目标语言**：默认按系统语言（中文系统 → 中文，其余 → 英文）
3. **翻译服务**：模板下拉（DeepSeek / 阿里云百炼 Qwen / OpenAI / Ollama / 自定义）→ 填 API Base、Key、模型名 → **测试连接**；可以「稍后配置」，之后悬浮窗空态会引导你回来
4. **模型与引擎运行时**：按需联网下载当前引擎模型与运行时变体（装态窗，装完才进主界面）；非首启缺模型时由下载对话框补齐

界面语言可在 设置 → 常规 切换（跟随系统 / 简体中文 / English，重启生效）。

## 3. 开始使用

1. 播放外语视频（浏览器/播放器/会议均可，系统声音即可，无需麦克风）
2. 悬浮窗出现字幕：上半原文、下半译文；流式逐字上屏
3. 热键控制：`Ctrl+Alt+P` 暂停、`Ctrl+Alt+H` 悬浮窗、`Ctrl+Alt+S` 字幕窗、`Ctrl+Alt+C` 清空
4. 悬浮窗头部：暂停/清空/紧凑模式/设置；第二行可调模型与源/目标语言；鼠标穿透与置顶按需开关

## 4. 常见起步问题

- **没有字幕**：托盘 → 诊断 → 音频链路卡（设备/后端状态）与翻译网络卡（最近错误）会直接告诉你卡在哪一步
- **只有原文没有译文**：目标语言与源语言相同会跳过翻译；检查翻译服务配置与最近错误
- **识别不准**：设置 → 识别 → 换引擎/固定识别语言；日语/动漫场景可试 Anime-Whisper
- **一直提示内存占用**：长时间运行后引擎缓存累积，方便时重启应用即可（仅日志与诊断卡提示，不会弹窗打断）

## 5. 下一步

- [翻译服务配置](translation.md) — 流式/JSON/思考禁用/计费
- [字幕与 OBS](subtitles-obs.md) — 直播与录制
- [热键、托盘与更新](hotkeys-and-tray.md) — 个性化控制

