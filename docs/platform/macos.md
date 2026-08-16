# macOS 平台指南

> **如实标注**：macOS 后端代码完整 + CI 构建通过；**真机验收待执行**，见 ../checklists/g3-macos.md。

> **音频采集接线未完成（D13 spike 待做）**：coreaudio 后端 `open_capture` 抛 `NotImplementedError`，真机 macOS 目前无法启动采集；ScreenCaptureKit 路径待 Phase 3 spike。

## 音频采集（三级链，自动选择）

1. **ScreenCaptureKit / 系统音频**：macOS 14+ 原生支持；需要「屏幕录制」权限
2. **BlackHole 虚拟声卡**：老系统或一级不可用时引导安装免费 BlackHole（设置 → 音频设备 → 重新检测）
3. **麦克风回退**：最后手段

权限缺失/被永久拒绝都有对应引导文案（§3.6 err_mac_mic/err_mac_screen/err_mac_denied），诊断面板权限卡显示三态（麦克风/屏幕录制/辅助功能）。

## 权限

- **麦克风**：系统设置 → 隐私与安全 → 麦克风
- **屏幕录制**：采集系统声音必需；授权后重启应用生效
- 被拒且不再询问 → 手动勾选后点「重新检测」

## 热键

- Carbon 注册（零权限）；Cmd+Q 干净退出；托盘在菜单栏

## 打包

- onedir → codesign（APPLE_SIGN_IDENTITY）→ DMG → notarytool + stapler（APPLE_API_KEY_*）
- 未签名 DMG Gatekeeper 会警告（CI 冒烟可用，发布必须签名）
- Sparkle 2 运行时接入为待办真机项；当前更新形态 = 关于页检查（latest.json 验签）+ 下载 DMG 手动安装

