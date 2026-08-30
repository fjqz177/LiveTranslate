# 发布流程（§5.4）

## 版本与触发

- release-please 驱动（Conventional Commits）→ 合并版本 PR → 自动 tag v* → release.yml 构建签名 → GitHub Release
- i18n/CHANGELOG_{zh,en}.md 从产物生成（面向用户的双语变更日志，关于页渲染）

## 仓库 Secrets（需管理员配置）

| Secret | 用途 |
|---|---|
| WINDOWS_CERT_PFX / WINDOWS_CERT_PASSWORD | Windows 代码签名（SmartScreen 信誉） |
| UPDATE_ED25519_PRIVATE_KEY | latest.json 签名（PEM） |

> 目标平台仅 Windows 10/11。Apple 签名/公证相关 Secrets（codesign / notarytool）已随 macOS 发布删除。

## 步骤

1. 质量门全绿 + 计划执行记录同步
2. 打 tag 或手动触发 release.yml → Windows 产物 + 冻结冒烟 + latest.json 装配签名 → Release 发布
3. 按下方检查单人工核验并记录到 Release Notes

## 发布检查单（每次发布人工过一遍）

- [ ] Windows L4 冒烟记录（--smoke exit 0 + Smoke OK）
- [ ] 签名验证：signtool verify（SmartScreen 信誉）
- [ ] latest.json 验签（sign_release.py verify）
- [ ] beta 升级路径实测（稳定通道不推 beta）
- [ ] 安装版坏包 sha256 拦截 / 静默重装实测
- [ ] 引擎运行时安装与模型下载冒烟（网络可达性）
- [ ] 双语文案抽查（zh/en 奇偶测试绿）

## 已知限制（如实标注）

- 更新器回归（C4）待真机打包产物后执行
- winget manifest 待提交

