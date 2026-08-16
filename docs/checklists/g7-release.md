# G7 分发全链路冒烟清单

> 状态：**待执行**（需 release.yml 三平台首跑产物；Windows 便携链路已本机实测）。

## Windows

- [ ] setup.exe 安装 → 使用 → /VERYSILENT 静默升级 → 卸载（默认保留数据；勾选删除数据）
- [ ] 便携 zip：解压 → start.cmd → 数据在包内 → sidecar 更新（✅ 换血本机实测，端到端 zip 升级待 CI 产物）
- [ ] SmartScreen：签名构建无警告（未签名如实标注）

## macOS

- [ ] DMG 安装 → 使用 → 验签检查 → 手动安装新 DMG → 卸载（拖废纸篓 + 数据目录说明）
- [ ] 公证产物 Gatekeeper 无警告

## Linux

- [ ] AppImage 运行 + AppImageUpdate 增量更新
- [ ] deb/rpm 安装/升级/卸载

## 更新管线

- [ ] latest.json 验签（sign_release.py verify）
- [ ] 稳定通道不推 beta；min_version 门槛
- [ ] 坏包拦截：sha256 不符拒绝 + 回滚演练记录
- [ ] 引擎运行时安装/校验/回滚（ADR-007/SelfServe）

## 记录

| 平台 | 安装 | 使用 | 更新 | 卸载 | 签名验证 |
|---|---|---|---|---|---|
| Windows | | | | | |
| macOS | | | | | |
| Linux | | | | | |

