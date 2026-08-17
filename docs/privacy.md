# 隐私与数据

## 数据位置（全部本机，统一数据根）

安装版与便携版数据全部在应用目录 `data\` 下；开发版默认在仓库根；设 `LIVETRANSLATE_PLATFORM_DIRS=1` 时开发版退回平台目录（Windows `%LOCALAPPDATA%\LiveTranslate`、macOS `~/Library/Application Support/LiveTranslate`、Linux `~/.config/LiveTranslate`，由 platformdirs 决定）。

| 数据 | 路径（相对数据根） |
|---|---|
| 设置（含 API Key） | `settings.json`（原子写入；旧 platformdirs 设置/仓库根 user_settings.json 单向迁移，原文件保留） |
| 模型缓存 | `models\`（MODELSCOPE_CACHE/HF_HOME/TORCH_HOME 全部指向这里） |
| 引擎运行时 | `engines\`（运行时引擎 venv） |
| uv 安装缓存 | `uv-cache\`（仅冻结版：内嵌 uv 的 UV_CACHE_DIR 钉在这里，不在用户 profile 留缓存） |
| 转录 | `transcripts\` |
| 日志 | `logs\` |

白名单例外（仅这些会写到数据根之外）：开机自启登录项（Windows 注册表 HKCU Run / macOS LaunchAgents / Linux XDG autostart）、系统临时目录的瞬时文件（funasr-nano 临时 wav、`--smoke` 冒烟目录、Linux/macOS 单实例唤醒 socket，均即用即删）、你手动导出的字幕/设置/诊断 zip（自选位置）。

## 网络请求

- **翻译**：只把当前句发送给你配置的 API 端点（OpenAI 兼容）；不上传任何其他数据
- **模型下载**：ModelScope（国内）/ HuggingFace（国际）双源，按设置选择
- **更新检查**：只拉取 latest.json 与签名；验签失败即拒绝，不会执行任何下载
- **不上报**：无遥测、无崩溃自动上报、无统计埋点

## 诊断打包（默认脱敏，四规则强制执行）

1. API Key / API 地址 / 自定义代理 URL 打码（保留前 4 位）
2. 所有文件路径折叠为 <user>/...（不出现真实用户名）
3. 日志中的转录/原文内容默认剔除（勾选「包含最近一条字幕用于复现」才附带，默认不勾选）
4. 生成后展示内容清单（将包含/不含），确认后才保存

## 转录

- 转录自动保存默认开启（设置 → 数据与存储 可关）：每次会话 3 份文件（原文/译文/全部），实时追加
- 仅保存在本机；导出由你手动触发

## 单实例与登录项

- 开机自启写入当前用户的登录项（Windows HKCU Run / macOS 登录项 / Linux XDG autostart），卸载/取消勾选即移除
- 单实例锁仅在本机（数据根下的锁文件 single-instance.lock）


