# 发布流程（§5.4）

## 版本与触发

- release-please 驱动（Conventional Commits）→ 合并版本 PR → 自动 tag v* → release.yml 构建**未签名**产物 → GitHub Release
- i18n/CHANGELOG_{zh,en}.md 从产物生成（面向用户的双语变更日志，关于页渲染）

## 仓库 Secrets（需管理员配置；签名默认关，见下方「签名」节）

| Secret | 用途 |
|---|---|
| WINDOWS_CERT_PFX / WINDOWS_CERT_PASSWORD | **可选** Windows 代码签名（SmartScreen 信誉）；未配置时产物为未签名（默认） |

> Ed25519 更新清单签名（`UPDATE_ED25519_PRIVATE_KEY`）已随自研 Ed25519 更新器移除，不再需要。

> 目标平台仅 Windows 10/11。Apple 签名/公证相关 Secrets（codesign / notarytool）已随 macOS 发布删除。

## 签名（默认 **UNSIGNED**）

当前发布链**默认构建未签名**安装器：证书路线未定（不建 `-Sign` 流水线，YAGNI），`WINDOWS_CERT_PFX` / `WINDOWS_CERT_PASSWORD` 是可选的未来增强。**未签名是诚实默认，不是缺陷。**

- **未签名产物**：首次运行 SmartScreen 会提示「Windows 已保护你的电脑」→ 点 **「更多信息 (More info)」→「仍然运行 (Run anyway)」** 即可。这是已知、有意为之的首次体验，不为此鲁莽地修改打包链。
- **未来签名**（仅当决定走证书路线后启用）：用 signtool 对 `setup.exe` 一次性签名，然后 `signtool verify /pa` 验证：
  ```
  signtool sign /fd SHA256 /a /f WINDOWS_CERT_PFX /p WINDOWS_CERT_PASSWORD setup.exe
  signtool verify /pa setup.exe
  ```
  （密钥经 CI Secret `WINDOWS_CERT_PFX` / `WINDOWS_CERT_PASSWORD` 提供；代码仓库不含私钥。）

## 步骤

1. 质量门全绿 + 计划执行记录同步
2. 打 tag 或手动触发 release.yml → Windows 产物 + 冻结冒烟 → `softprops/action-gh-release` 发布 `LiveTranslate-*-setup.exe` + 对应 `.sha256` 到 GitHub Release（App「检查更新」读 GitHub releases API，指向该 Release 下载页）
3. 按下方检查单人工核验并记录到 Release Notes

## 发布检查单（每次发布人工过一遍）

- [ ] Windows L4 冒烟记录（--smoke exit 0 + Smoke OK）
- [ ] 签名验证：**默认 UNSIGNED** — 未签名走「更多信息 → 仍然运行」；仅配置证书并签名后才 `signtool verify /pa`
- [ ] GitHub Release 资产核查：`LiveTranslate-*-setup.exe` 与对应 `.sha256` 均已发布（`softprops/action-gh-release`）
- [ ] setup.exe 的 `.sha256` 与实际文件一致（未签名态下这是唯一完整性校验）
- [ ] 「检查更新」升级路径实测（读 GitHub releases API，semver 比对；稳定用户不被预发布/老版本误报）
- [ ] 坏包回滚演练：发布坏包后删除 Release 资产或作废 tag，App 更新检查不再提示该版本（待真机验收）
- [ ] 引擎运行时安装与模型下载冒烟（网络可达性）
- [ ] 双语文案抽查（zh/en 奇偶测试绿）

## 已知限制（如实标注）

- 更新器回归（C4）待真机打包产物后执行
- winget manifest 待提交

