# G7 分发全链路冒烟清单

> 状态：**待执行**（需 release.yml 首跑产物；目标平台仅 Windows 10/11）。macOS/Linux 已随 Windows-only 决策移除。

## Windows

- [ ] setup.exe 安装 → 使用 → /VERYSILENT 静默升级 → 卸载（默认保留数据；勾选删除数据）
- [ ] 引擎运行时安装：首次打开联网下载变体（cpu/cu126）进 `data\engines` → 装态窗 → 主界面
- [ ] 关于页检查更新：下载 setup.exe → 验 sha256 → Inno 静默重装
- [ ] SmartScreen（**诚实双态，记录实际产物**）：
  - [ ] **UNSIGNED**（当前默认）：首次运行出现「Windows 已保护你的电脑」→ 点「更多信息 (More info)」→「仍然运行 (Run anyway)」能正常启动；记录「Unknown Publisher」
  - [ ] **SIGNED**（仅配置证书后）：`signtool verify /pa setup.exe` 通过，无 SmartScreen 警告；记录签名证书主题

## 更新管线

- [ ] latest.json 验签（sign_release.py verify）
- [ ] 稳定通道不推 beta；min_version 门槛
- [ ] 坏包拦截：sha256 不符拒绝 + 回滚演练记录
- [ ] 引擎运行时安装/校验/回滚（ADR-007/SelfServe）

## 记录

| 平台 | 安装 | 使用 | 更新 | 卸载 | 签名验证 |
|---|---|---|---|---|---|
| Windows | | | | | |
