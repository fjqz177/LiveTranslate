# 更新体系（§4.9）

> 自研 Ed25519 清单更新器已简化为「检查 GitHub 新版 → 引导用户下载」。本文描述**当前**形态；
> 版本对比逻辑、UI 接线、CI 发布与覆盖安装的数据保留策略都已落地，但**端到端分发链路仍待 G7 真机验收**（见文末）。

## 1. 设计概览

LiveTranslate 不再维护自托管更新清单（latest.json + Ed25519 分离签名）。「检查更新」的**版本真值直接取自 GitHub Release**——问 GitHub 的 releases API 拿最新 release，跟本地版本比一比，再把用户引到下载页。这么做天然不可能与真正发布的 tag 漂移，也消灭了清单/签名/密钥/发布维护成本。

整体契约非常简单：

1. App 首页「关于」页一个「检查更新」按钮。
2. 点击后向 GitHub 查询最新 release，若比本地新，弹窗提示有新版，附「前往下载」。
3. 用户点「前往下载」打开 `https://github.com/fjqz177/LiveTranslate/releases/latest`，手动下载 setup.exe 并**覆盖安装**。

## 2. 版本单一来源（core/version.py）

当前运行版本 `app_version()` 来自 `core/version.py`（`[project]` 读取自 `pyproject.toml`），是**唯一**版本真值。发布时 `release.yml` 的 tag `v*` 中也带同一版本号（REL-1：tag 必须是 semver），两者保持一致。

## 3. 「检查更新」校验流程（core/updater.py）

`check_latest_release(current_version, timeout=10.0)` 是唯一入口，纯 core：无 Qt，唯一副作用是一次注入的 HTTP 请求。

```python
RELEASES_API_URL = "https://api.github.com/repos/fjqz177/LiveTranslate/releases/latest"
RELEASE_PAGE_URL = "https://github.com/fjqz177/LiveTranslate/releases/latest"
```

流程：

1. `httpx.get(RELEASES_API_URL, timeout=..., follow_redirects=True)`。
2. `404` → `kind="none"`（尚无正式 release）；非 2xx → `kind="error"`。
3. 解析 payload 的 `tag_name` → `_normalize_tag` 用 `_VERSION_RE` 剥掉前导 `v`/`V`（容忍无前导 v）→ 得到可比较的版本串。
4. `packaging.version.Version` 对比 `app_version()`：
   - `upstream > current` → `kind="new"`，带 `new_version`、`notes`（= release `body`）、`url`（= `RELEASE_PAGE_URL`）。
   - `upstream <= current` → `kind="uptodate"`。
   - 无合法 release / 非法 tag / 非法 json → `kind="error"`（带 `detail`）。

`UpdateCheckResult`（frozen dataclass）字段：`kind`（`"new" | "uptodate" | "none" | "error"`）、`new_version`、`notes`、`url`、`detail`。函数**永不抛异常**，任何失败都折叠进 `kind="error"` 返回。

## 4. UI 接线（ui/panel/tabs/about_tab.py）

- 「关于」页更新组只有一个「检查更新」按钮（`btn_check_update`），**无 stable/beta 通道下拉**（`collect()` 不再持久化任何设置）。
- 点击后在后台线程（`threading.Thread(..., daemon=True)`）跑 `check_latest_release`，避免阻塞 UI；结果经 `update_result` Qt 信号回主线程 `_on_update_result`。
- 结果处理：
  - `new` → 弹窗显示新版本号 + 「前往下载」按钮（`update_open_download`），点击 → `QDesktopServices.openUrl(RELEASE_PAGE_URL)`（即 `https://github.com/fjqz177/LiveTranslate/releases/latest`）。
  - `uptodate` / `none` → 提示已是最新/暂无正式发布。
  - `error` → warning，显示 `detail`。

## 5. 覆盖安装是无损的（Inno）

新版本以**覆盖安装**方式落地。Inno 安装器（`installer.iss`）设置 `CloseApplications=yes`，先结束运行中的进程再重装。关键点：

- 安装器只刷新 `{app}\app`（onedir 主程序）+ `{app}\tools`（uv.exe / python）。
- `{app}\data`（settings / models / engines / transcripts / logs）**从不被安装器碰触**，升级后数据原样保留。

因此更新对用户是**无损覆盖**：升级前积累的配置、已下载的模型、引擎区、转录与日志都不会丢。

## 6. CI 发布（.github/workflows/release.yml）

- **`update-manifest` job 已删除**：不再装配/签名 latest.json。
- `build` job：Windows 打包（`scripts/package_windows.ps1`，单入口）→ 冻结 `--smoke` 冒烟（失败即整个 job 失败）→ 产物 sha256 → 上传 artifacts。
- job 末尾用 `softprops/action-gh-release@v2` 把 `setup.exe` + `setup.exe.sha256` 发到对应 tag 的 **GitHub Release**。这个 Release 就是 App「检查更新」所查询的下载源——发布 setup.exe 即整个契约。

## 7. 已知约束与 roadmap

- **引擎依赖版本漂移不做自动检测**：`core/engine_runtime.py` 只判引擎区 `complete`（存在与否），不比较版本号。已记录为 roadmap——目前引擎版本由用户自行按需重装，升级 App 不会自动强迫刷新引擎区。
- **端到端更新链路待真机验收**：上述「检查新版 → 弹窗 → 前往下载 → 覆盖安装且数据保留」的完整流程依赖真实打包产物（setup.exe）。按 `docs/checklists/g7-release.md`，G7 分发全链路冒烟完成前，本体系视为**待真机验收**，未按已支持口径描述。
