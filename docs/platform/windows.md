# Windows 平台指南

**完整可用平台（本机实测）**：WASAPI 回环、Win32 热键、单实例、开机自启（HKCU Run）、Inno/便携双渠道。

## 音频采集

- 后端：WASAPI loopback（PyAudioWPatch），采集扬声器混音，不依赖麦克风
- 设备切换热生效；输出设备拔出自动切回系统默认
- **麦克风隐私开关**：Windows 设置 → 隐私 → 麦克风 关闭「允许桌面应用访问麦克风」会静默阻断回环采集——诊断音频链路卡会提示并给出直达指引（§3.6 Windows 麦克风阻断文案）

## 热键与窗口

- 全局热键 Win32 RegisterHotKey；被其他程序占用 → 重绑回退 + 托盘提示
- 悬浮窗头部可点穿透（WS_EX_TRANSPARENT 区域切换）；字幕窗整窗穿透
- 全屏视频覆盖：置顶窗口正常覆盖（本机已验证）

## 安装渠道

- **安装版**：Inno Setup per-user（%LOCALAPPDATA%\Programs），卸载默认保留用户数据（可选勾选「删除全部数据」）；支持 /VERYSILENT 静默重装（更新桥）
- **便携版**：解压 zip → start.cmd；数据（设置/模型/转录/日志）全在解压目录内；内置 sidecar 更新器
- SmartScreen：当前安装器**未签名**（Unknown Publisher）。首次运行点 **「更多信息 (More info)」→「仍然运行 (Run anyway)」** 即可。仅当配置 `WINDOWS_CERT_PFX` / `WINDOWS_CERT_PASSWORD` 并签名后才可用（见 `docs/release.md`「签名」节），当前默认不签名（诚实默认，不是缺陷）。

## 数据位置

- 安装版/便携版：全部在应用目录 `data\`（设置/模型/转录/日志/引擎/uv 缓存），不写用户目录
- 开发版（源码运行）：默认仓库根（同规则）；`LIVETRANSLATE_PLATFORM_DIRS=1` 退回平台目录（`%LOCALAPPDATA%\LiveTranslate`）
- 旧版（重写前）仓库根 models/ 仅开发态沿用（退回平台目录时优先，避免重下多 GB），冻结版不涉及

