# Linux 平台指南

> **如实标注**：Linux 后端代码完整 + CI 构建通过；**真机验收待执行**，见 ../checklists/g4-linux.md。

## 音频采集

- 后端：PipeWire/PulseAudio（pactl/parec 子进程），采集 monitor 源（系统声音）
- 找不到回环源 → 诊断卡提示检查 PipeWire/PulseAudio 状态后「重新检测」（§3.6 err_linux_no_monitor）
- 麦克风混入：PulseAudio/PipeWire 输入源

## 桌面会话差异

| 能力 | X11 | Wayland |
|---|---|---|
| 全局热键 | XGrabKey ✅ | 不可用（portal 待接入）→ 降级提示，托盘/悬浮窗兜底 |
| 窗口位置保存 | ✅ | move() 被忽略 → 自动跳过持久化（常规页「平台提示」说明） |
| 置顶 | ✅ | 合成器决定（GNOME 不遵守）→ 诊断卡标注 |
| 托盘 | SNI ✅ | SNI ✅；GNOME 需 AppIndicator 扩展，缺失时启动横幅提示一次 |

## 安装

- AppImage：带 zsync update info（增量更新通道）；首启提示桌面集成（AppImageLauncher）
- deb/rpm：fpm 构建（ubuntu-22.04 runner）
- 开机自启：XDG autostart（~/.config/autostart）

