# 更新体系（§4.9）

## 清单格式（latest.json）

```json
{
  "version": "1.2.0",
  "channel": "stable",
  "notes": "…",
  "assets": {
    "win32": {"url": "…/setup.exe", "sha256": "…", "size": 0}
  },
  "min_version": "0.9.0"
}
```

签名：整份 JSON 的 **Ed25519** 签名，十六进制存 latest.json.sig（分离文件）。

## 校验流程（core/updater.py）

1. HTTP 拉取 latest.json + latest.json.sig
2. Ed25519 验签（公钥随包：packaging/update_public.key）→ 结构校验（版本/通道/资产 https/sha256 格式/min_version）
3. semver 比对：稳定通道不推 beta；min_version 高于当前 → 需手动安装
4. 平台资产选择（win32）
5. 下载 → 流式 sha256 校验 → 应用

## 应用桥

| 平台 | 机制 | 状态 |
|---|---|---|
| Windows 安装版 | 新 Inno 安装器 /VERYSILENT 静默重装（安装器先结束运行进程） | 脚本就绪，接线待收尾 |

## 密钥管理

- 私钥：packaging/.update_private.key（本地，gitignored）或 CI Secret UPDATE_ED25519_PRIVATE_KEY（PEM）
- 公钥：packaging/update_public.key（随包/随仓库）
- 生成/签名/验签：uv run scripts/sign_release.py generate|sign|verify
- 私钥泄露 → 重新 generate，全部渠道换公钥并发新版

## CI（.github/workflows/release.yml）

- tag v* 或手动：Windows 打包（scripts/package_windows.ps1）→ 冻结 --smoke 冒烟 → SHA256SUMS → build_latest_json.py 装配 → 签名+验签 → GitHub Release

