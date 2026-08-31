# G7 分发全链路冒烟清单

> 状态：**待执行**（需 release.yml 首跑产物；目标平台仅 Windows 10/11）。macOS/Linux 已随 Windows-only 决策移除。

## Windows

- [ ] setup.exe 安装 → 使用 → 卸载（默认保留数据；勾选删除数据）
- [ ] 引擎运行时安装：首次打开联网下载变体（cpu/cu126）进 `data\engines` → 装态窗 → 主界面
- [ ] 关于页「检查更新」→ GitHub releases API 检测新版 → 弹窗 →「前往下载」→ GitHub releases/latest 页下载 setup.exe → 覆盖安装（`app\data` 与 onedir 分离，保留数据）
- [ ] SmartScreen（**诚实双态，记录实际产物**）：
  - [ ] **UNSIGNED**（当前默认）：首次运行出现「Windows 已保护你的电脑」→ 点「更多信息 (More info)」→「仍然运行 (Run anyway)」能正常启动；记录「Unknown Publisher」
  - [ ] **SIGNED**（仅配置证书后）：`signtool verify /pa setup.exe` 通过，无 SmartScreen 警告；记录签名证书主题

## 更新管线（GitHub 检查 + 引导下载；无 manifest/签名/密钥）

- [ ] 检查更新走通：关于页「检查更新」→ GitHub releases API 对比 → 新版弹窗 →「前往下载」跳转 `github.com/fjqz177/LiveTranslate/releases/latest`
- [ ] 无新版/版本一致/未发布：界面给出「已是最新」/「没有可用更新」提示（kind=uptodate/none）
- [ ] 半自动更新走通：下载新 setup.exe → 比对 Release 页公布 sha256 → 覆盖安装 → 版本号变更；`app\data`（设置/模型/转录/日志/引擎）保留
- [ ] 引擎运行时安装/校验/回滚（ADR-007/SelfServe）

## 记录

| 平台 | 安装 | 使用 | 更新（GitHub 下载覆盖） | 卸载 | 签名状态 |
|---|---|---|---|---|---|
| Windows | | | | | |
