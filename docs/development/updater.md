# 更新体系（§4.9）

## 清单格式（latest.json）

```json
{
  "version": "1.2.0",
  "channel": "stable",
  "notes": "…",
  "assets": {
    "win32": {"url": "…/setup.exe", "sha256": "…", "size": 0},
    "win32-portable": {"url": "…/portable.zip", "sha256": "…", "size": 0},
    "darwin-arm64": {"url": "…/x.dmg", "sha256": "…", "size": 0},
    "linux-x86_64": {"url": "…/x.AppImage", "sha256": "…", "size": 0}
  },
  "min_version": "0.9.0"
}
```

签名：整份 JSON 的 **Ed25519** 签名，十六进制存 latest.json.sig（分离文件）。

## 校验流程（三平台共用 core/updater.py）

1. HTTP 拉取 latest.json + latest.json.sig
2. Ed25519 验签（公钥随包：packaging/update_public.key）→ 结构校验（版本/通道/资产 https/sha256 格式/min_version）
3. semver 比对：稳定通道不推 beta；min_version 高于当前 → 需手动安装
4. 平台资产选择（便携模式请求 win32-portable）
5. 下载 → 流式 sha256 校验 → 应用

## 平台应用桥

| 平台 | 机制 | 状态 |
|---|---|---|
| Windows 安装版 | 新 Inno 安装器 /VERYSILENT 静默重装（安装器先结束运行进程） | 脚本就绪，接线待收尾 |
| Windows 便携版 | sidecar 换血：等待进程退出 → 目录改名换血 → detached 重启；失败回滚 | ✅ 本机实测 |
| macOS | Sparkle 2（EdDSA appcast，静默下载+重启安装） | 运行时接入待办（真机项）；当前=验签检查+手动安装 |
| Linux | AppImageUpdate（zsync 增量）；deb/rpm 走仓库 | AppImage 已带 update info |

## 密钥管理

- 私钥：packaging/.update_private.key（本地，gitignored）或 CI Secret UPDATE_ED25519_PRIVATE_KEY（PEM）
- 公钥：packaging/update_public.key（随包/随仓库）
- 生成/签名/验签：uv run scripts/sign_release.py generate|sign|verify
- 私钥泄露 → 重新 generate，全部渠道换公钥并发新版

## CI（.github/workflows/release.yml）

- tag v* 或手动：三平台矩阵 → 冻结 --smoke 冒烟 → 平台打包 → SHA256SUMS → build_latest_json.py 装配 → 签名+验签 → GitHub Release

