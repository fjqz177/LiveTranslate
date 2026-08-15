# 隐私与数据

## 数据位置（全部本机）

| 数据 | 安装版路径 | 便携版 |
|---|---|---|
| 设置（含 API Key） | %APPDATA%\LiveTranslate\settings.json | 解压目录内 |
| 模型缓存 | %LOCALAPPDATA%\LiveTranslate\models（或旧仓库根 models/） | 解压目录\models |
| 转录 | %LOCALAPPDATA%\LiveTranslate\transcripts | 解压目录\transcripts |
| 日志 | %APPDATA%\LiveTranslate\Logs | 解压目录 |

(macOS/Linux 对应平台数据目录：~/Library/Application Support/LiveTranslate、~/.local/share/livetranslate 等，由 platformdirs 决定)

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
- 单实例锁仅在本机（配置文件目录下的锁文件）


