# G4 Linux 真机验收清单

> 状态：**待执行**。Linux 后端以代码 + CI 构建交付；以下逐项需在真机完成并回填结果。

## 环境

- Ubuntu 22.04（CI 同版）X11 与 Wayland 会话各一（GNOME/KDE）
- 构建：uv sync + pyinstaller（或 CI 产物 AppImage/deb）

## 音频（PipeWire/PulseAudio）

- [ ] monitor 源采集系统声音（pactl/parec）
- [ ] **parec 退出自愈**：kill parec 进程 → 观察退避重启恢复采集（上限 5 次后悬浮窗横幅报"capture disabled"）——`AUD-3` 回归项
- [ ] 无回环源时的「重新检测」引导（§3.6 err_linux_no_monitor）
- [ ] 麦克风混入（**已知缺口 AUD-4：当前仅存设备 id，混音未实现**——验收时如实记录为不通过，待实现）
- [ ] 设备热切换

## 热键

- [ ] X11 XGrabKey 四组触发 + 冲突回退
- [ ] **X11 热键稳定性专项（UI-9 回归）**：连续注册/注销热键 10 次不崩溃（XGrabKey 抓真实 root window，无 BadWindow 进程终止）
- [ ] Wayland：明确降级提示（portal 待接入），托盘/悬浮窗兜底

## 桌面集成

- [ ] SNI 托盘 + 状态图标
- [ ] GNOME 无 AppIndicator → 启动横幅一次 + 兜底路径
- [ ] 置顶行为（Wayland 合成器差异 → 诊断卡标注）
- [ ] Wayland 窗口位置保存自动跳过（常规页平台提示）
- [ ] XDG autostart 开机自启
- [ ] 单实例唤醒

## 打包

- [ ] AppImage 启动 + zsync update info 存在
- [ ] deb/rpm 安装/卸载（卸载保留数据）

## 记录

| 项 | 结果 | 备注 |
|---|---|---|
| | | |

