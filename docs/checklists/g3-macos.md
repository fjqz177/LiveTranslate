# G3 macOS 真机验收清单

> 状态：**待执行**。本仓库开发环境为 Windows，macOS 后端以代码 + CI 构建交付；以下逐项需在真机完成并回填结果。

## 环境

- macOS 12+（Apple Silicon 至少一台；Intel 一台如可用）
- 构建：uv sync + pyinstaller（或 CI 产物 DMG）

## 音频（coreaudio 三级链）

- [ ] ScreenCaptureKit 系统声音采集（接线未完成，D13 spike 前置）：播放视频 → 诊断音频链路卡显示后端与设备，悬浮窗出现识别结果
- [ ] 无 ScreenCaptureKit 可用时自动降级 BlackHole 引导（文案 §3.6 err_blackhole）
- [ ] 麦克风混入开关与设备选择
- [ ] 权限三态：未授予 → 引导；已授予 → 正常；永久拒绝 → 手动勾选 + 重新检测文案

## 权限

- [ ] 屏幕录制权限引导与重启生效
- [ ] 麦克风权限
- [ ] 辅助功能（如热键需要）

## 热键（Carbon）

- [ ] 四组热键注册与触发
- [ ] 冲突处理（与其他应用抢占）

## 系统集成

- [ ] 菜单栏托盘 + 状态图标变色
- [ ] Cmd+Q 干净退出
- [ ] 开机自启（SMAppService/登录项）
- [ ] 单实例唤醒

## 打包

- [ ] codesign + notarytool + stapler 后 Gatekeeper 无警告安装
- [ ] DMG 挂载安装使用

## 记录

| 项 | 结果 | 备注 |
|---|---|---|
| | | |

