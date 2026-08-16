# 发布流程（§5.4）

## 版本与触发

- release-please 驱动（Conventional Commits）→ 合并版本 PR → 自动 tag v* → release.yml 构建签名 → GitHub Release
- i18n/CHANGELOG_{zh,en}.md 从产物生成（面向用户的双语变更日志，关于页渲染）

## 仓库 Secrets（需管理员配置）

| Secret | 用途 |
|---|---|
| WINDOWS_CERT_PFX / WINDOWS_CERT_PASSWORD | Windows 代码签名（SmartScreen 信誉） |
| APPLE_SIGN_IDENTITY + APPLE_CERT_P12 / APPLE_CERT_PASSWORD | macOS codesign |
| APPLE_API_KEY_ID / APPLE_API_KEY_ISSUER / APPLE_API_KEY_PATH | notarytool 公证 |
| UPDATE_ED25519_PRIVATE_KEY | latest.json 签名（PEM） |

## 步骤

1. 质量门全绿 + 计划执行记录同步
2. 打 tag 或手动触发 release.yml → 三平台产物 + 冻结冒烟 + latest.json 装配签名 → Release 发布
3. 按下方检查单人工核验并记录到 Release Notes

## 发布检查单（每次发布人工过一遍）

- [ ] 三平台 L4 冒烟记录（--smoke exit 0 + Smoke OK）
- [ ] 签名验证：signtool verify / codesign --verify --deep --strict + spctl --assess / GPG 验证
- [ ] latest.json 验签（sign_release.py verify）
- [ ] beta 升级路径实测（稳定通道不推 beta）
- [ ] 回滚演练：便携版 sidecar 换血失败回滚 / 安装版坏包 sha256 拦截
- [ ] 引擎运行时安装与模型下载冒烟（网络可达性）
- [ ] 双语文案抽查（zh/en 奇偶测试绿）

## 已知限制（如实标注）

- macOS/Linux 真机验收（G3/G4）待执行——发布前必须完成对应清单并归档记录
- Sparkle 2 运行时接入待办；macOS 更新当前为「验签检查 + 手动安装」
- winget manifest / Homebrew Cask 待提交

