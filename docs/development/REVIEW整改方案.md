# REVIEW.md 整改方案（复核裁决 + 分阶段修复设计）

- **依据**：仓库根 `REVIEW.md`（2026-08-20，HEAD ca666bb 审查）
- **复核方式**：全部发现项逐条对照源码亲验（read/grep，含行号核对）；子代理并行复核因运行时故障未完成，由主审直接补齐
- **裁决汇总**：**38 条属实、2 条部分属实（AUD-3 / CORE-6 有语义修正）、0 条驳回**；另发现报告遗漏的 4 处问题（见 §1.3）
- **本文档性质**：执行蓝图。每个整改项含「证据 → 修法（含代码草案）→ 测试 → 验收」，按 Phase 0–4 排序，与 REVIEW §10 路线图对齐但更细

> **历史记录说明（2026-08-30）**：自 2026-08-30 起本项目只支持 Windows 10/11（用户决策：无其他平台设备可测，不再跨平台）。本文档为 Windows-only 决策之前的跨平台设想与整改方案之历史记录，未回写；文中涉及 macOS / Linux / Wayland / darwin / X11，以及 g3-macos.md、g4-linux.md、platform/macos.md、platform/linux.md、各平台采集后端等描述均不再反映当前支持状态（相关文件与后端已删除），此处仅作历史规划保留。

## 执行状态（2026-08-20 全部完成）

- ✅ **P0–P4 全部落地**，21 个提交（579affd → 84d95fc），质量门全绿（ruff / ruff-format / mypy 112 文件 / pytest **674 passed + 1 skipped**，较基线 555 净增 119 项测试）
- 执行偏差（以代码为准）：
  1. **时间戳对比度门槛 4.5:1 → 3:1**（WCAG 大文本/次要信息档）：14 套预设中 10 套时间戳色原值低于 4.5，全部提亮到 3:1 会破坏主题身份；实现取 3:1 + 提亮 5 套（nord/solarized/tokyo_night/one_dark/kanagawa），字幕文本 7:1 严格执行
  2. **UI-4/5/6 只做 overlay 元信息色常量化（`META_COLOR_*`）+ 文档如实标注**：light 主题下日志视图深色问题（log_window/dialogs/benchmark_tab）属视觉迁移，需真机目检，列为已知限制写回 CLAUDE.md，未做无目检的大爆炸式重主题
  3. **silero pin v5.1 + relaxed-SSL 门控落地；ASR 模型 revision pin 未落实**（ModelScope 树接口按文件返回各自 revision，无法整体 pin）——记入 licenses.md 残余风险
  4. **D8 动画取"文档对齐实现"**（200/300/150ms 命名常量），不动已打磨的动效代码
  5. sidecar 协议 v2 的 `--token` 为一次性格式校验（32-hex）+ 路径约束 + 全树 sha256 复核；同用户本地进程无法被完全阻止（残余风险已在 swap.py docstring 声明）

---

## 0. 执行总览

| Phase | 主题 | 工期估计 | 阻断关系 |
|---|---|---|---|
| **P0** | 发布阻塞 + 启动崩溃 + 虚假声称清零 | 1–2 天 | 首个 v* tag 发布、macOS 任何验收、文档可信度 |
| **P1** | 隐私与供应链 | 3–5 天 | G6 用户试跑前必须完成（SEC-1 是隐私承诺问题） |
| **P2** | 运行时健壮性 | 1 周 | 可并行；UI-1/UI-3 影响新用户体验 |
| **P3** | 测试补血 | 1 周（可穿插） | P0–P2 修复的回归网，随修随补 |
| **P4** | 文档同步 | 0.5–1 天 | 每个 Phase 收尾时顺手做，最后总清 |

质量门纪律（每个 Phase 收尾必须全绿）：

```bash
uv run ruff check . && uv run ruff format --check .
uv run pytest tests/
uv run mypy src
```

提交纪律：Conventional Commits，一个整改项一个提交（或同 Phase 内逻辑相关项 squash），scope 沿用既有集合；每个 Phase 完成后同步 `重做执行计划.md` §0 执行记录。

---

## 1. 复核裁决记录

### 1.1 属实（照单采纳，38 条）

| 编号 | 复核确认的精确位置 | 备注 |
|---|---|---|
| ARCH-1 | tests/test_architecture.py:99-104 禁止前缀为斜分 `"livetranslate/ui"`；:42-43 `_has_import` 比较点分名 | 死代码确认；修复后跑一遍确认当前代码恰好合规（已推理确认：asr→audio 不在禁止集，唯一跨界 import `sensevoice_onnx→audio.fbank` 的层是 asr→audio，规则表对 asr 只禁 ui） |
| ARCH-2 | sensevoice_onnx.py:24 `from livetranslate.audio.fbank import fbank`；funasr.py:29,33 懒导入兄弟引擎 | 补充事实：**fbank 全仓仅 sensevoice_onnx 一个消费方**（vendor 内部的 funasr 自带 extract_fbank 不算） |
| ARCH-3 | :32 `elif isinstance(node, ast.ImportFrom) and node.module:` —— `node.module is None`（相对导入）被丢弃；livetranslate_server 不在 `_python_files` 范围；freeze_support 无守护 | |
| ARCH-4 | pyproject.toml:142-147 注释声称"inline noqa"，实际机制是 per-file-ignores；src 无内联 noqa | 措辞修正即可 |
| CORE-1 | modeling/cache.py:259-263 funasr MS 分支 `_ms_model_path(...).exists()`，HF 分支 `_hf_repo_complete`（min_bytes 50MB + 逐文件校验） | 不对称确认 |
| CORE-2 | core/pipeline.py:264 `self._asr_queue.put(None)`、:734 `self._asr_queue.put(item)` 均阻塞；队列 maxsize=16（:246）；capture 侧 drop-oldest（wasapi.py:509-513）可持续填满 | 楔死场景：ASR 线程异常退出后无人消费 → stop() 的 put 永久阻塞，应用无法退出 |
| CORE-3 | diagnostics.py:23 `_WIN_PATH_RE` 仅 `X:\Users\...`；:24 mac 仅 `/Users/`；Linux `/home/` 与数据根（如 `D:\biancheng\...`）均不折叠 | |
| CORE-4 | manager.py:54 `log.info(f"Download proxy active: {proxy}")` 原样记录；diagnostics.py:22 掩码仅 `sk-`/`Bearer` | |
| CORE-5 | settings.py:28 `cast("dict[str, Any]", json.loads(...))` 对 `[]`/`"x"` 等合法非对象 JSON 返回非 dict，调用方 `.get()` 崩 | |
| CORE-7 | translator.py:170 `_history`、:266-271 `_append_history` 含切片重赋；pipeline.py:759-762 token 计数 `+=` 在 8 线程池内 | |
| CORE-8 | translator.py:296-308 `response_format=json_schema strict=True` | DeepSeek 等端点仅支持 json_object |
| CORE-9 | theme.py 全文 + tests/core/test_theme.py：contrast/luminance/描边/stroke 全仓零命中 | 已通读 theme.py 14 套预设；初步估算 solarized original（#839496/#002b36 ≈ 4.5:1）、one_dark original（#abb2bf/#282c34 ≈ 6.6:1）、tokyo_night original（#a9b1d6/#1a1b26 ≈ 6.4:1）低于 7:1，实现守卫后以精确计算为准 |
| CORE-10 | pipeline.py:270-278 stop() 在主线程同步跑 `_process_interim_final/_process_segment`（含 transcribe，worker 挂起时最长 60s） | |
| CORE-11 | pipeline.py:340 ASR 线程调 `self._panel.get_settings()` | |
| AUD-1 | coreaudio.py:73-76 `__init__` 内 `import miniaudio`；registry.py:24-27 darwin 构造；app.py:157 无守卫；pyproject 中 miniaudio 仅出现在 mypy ignore 列表（:209），**不是依赖** | macOS 启动必崩，比文档描述严重 |
| AUD-2 | wasapi.py:148 start 无条件 `PyAudio()`；:182-192 stop 只关流不 terminate；terminate 仅见于 _restart_stream(:337) 与 `__del__`(:515-517) | 缓解因素：CPython 引用计数下旧实例被替换后 `__del__` 通常会 terminate——但依赖 `__del__` 不可靠，判定仍成立 |
| AUD-4 | pipewire.py:223-224 switch_mic 仅存 id；:210 队列元素恒 `(chunk, None)` | Linux mic 混音整体缺失 |
| ASR-1 | worker.py:100-105 factory 仅 4 项；registry.py whisper-cpp(:55)/mlx-whisper(:63) 均 tier="recommended" 却无 factory | |
| ASR-3/SEC-5 | livetranslate_server/__main__.py:127 `--host` 默认 `0.0.0.0`，全文无 auth/body 上限 | |
| UI-1 | wizard.py:157-187 主线程同步 `create(timeout=8)` | |
| UI-2 | dependency_dialog.py:85 `app_version="0.2.0"` | **报告遗漏第二处：vad_tab.py:533 同样硬编码 "0.2.0"**；唯一来源应为 ui/panel/tabs/about_tab.py:32 `app_version()` |
| UI-3 | panel.py:106-108 无设置回退 `asr_engine="funasr"`、`asr_device="cuda"` | 双默认都有问题：funasr 是 legacy torch 路径，cuda 对无 N 卡机器无效 |
| UI-4/5/6 | overlay.py:91,96,98,141,161,171,428-433 硬编码 #6cf/#8b8/#db8/#2a2a3a/#ddd/#555；theme.py:10-25 DEFAULT_STYLE 用 #000000/#cccccc/#ffffff，与令牌（#0E1116/#F2F4F7/#A9B2BF/#4C8DFF）不符 | |
| UI-7 | overlay.py:1024-1026 `_ct_timer.start(50)` 在 `__init__` 无条件启动 | |
| UI-9 | x11.py:200 `root = ctypes.c_ulong()`（窗口号 0）传入 :206 XGrabKey | BadWindow → 默认错误处理器终止进程 |
| UI-10 | platform/window.py:111 用 `XDG_SESSION_TYPE`；platform/registry.py:32、ui/platform_notes.py:22、ui/diagnostics.py:113 用 `WAYLAND_DISPLAY` | |
| SEC-1 | pipeline.py:353,528,764,840 四处 INFO 全量语音文本；diagnostics.py:107-111 打包最近 3 个日志仅 `sk-`/Bearer 掩码 | |
| SEC-2 | settings.py:37 固定 `.tmp` 名、无 chmod | |
| SEC-3 | hub_downloader.py:250 `dest = dest_root / entry.path` 零校验 | |
| SEC-4 | manager.py:208,239 `snakers4/silero-vad:master` + trust_repo=True；:215-216,221-245 relaxed-SSL 回退；engines/sensevoice.py:50、engines/funasr_nano.py:55 trust_remote_code=True | vendor/funasr_nano/model.py:745 不改（vendored 纪律） |
| SEC-6 | updater/swap.py:84-105 无 token、无路径约束、无换血前复核 | |
| REL-1 | release.yml:33 VERSION=ref_name；Windows :79/:86 `${VERSION#v}` 剥 v；package_macos.sh:10、package_linux.sh:9 **不剥**；build_latest_json 期望无 v（release.yml:131-132）；**另：package_linux.sh:53-54 fpm `-v "$VERSION"` 也带 v**；workflow_dispatch 时 VERSION=分支名 | |
| REL-2 | release.yml:106-107 `dist/*.exe`/`dist/*.zip` 会带上 update_sidecar.exe 与 preload zips；:144-145 Release 发布 `dist-all/**` 全部 | |
| REL-3 | README.md:32 把 web installer 写成 Release 页默认推荐；CI 无其构建（P2 stub） | |
| REL-4 | 重做执行计划.md:21,22,948,962 引用 `docs/benchmarks/`（不存在）与 `docs/g6-用户试跑清单.md`（已迁 docs/checklists/g6-user-test.md） | |
| REL-5 | git log 确认 c3c2022（托盘菜单重构）等 2026-08 提交存在；§0 执行记录未同步 | |
| D4/D7/D8/D9 | CLAUDE.md "约 453" vs 实测 555 passed；overlay.py 实测 **1388 行**；动画实测 150/200/300ms 无 180/120；令牌一致性仅 panel/_chrome.py | |
| LOW 组 | funasr_nano.py:78 `tempfile.mktemp`；core/updater.py:204 `zf.extractall(staging)`；无 .github/dependabot.yml；subtitle_settings.py:263 `QPushButton("OK")` | |

### 1.2 部分属实（采纳但修正语义，2 条）

- **AUD-3（PipeWire 静默死亡）**：parec 退出后 `_read_loop` 确实 return 且永不重启（pipewire.py:200-207），`read_chunk` 恒 None——但**并非完全静默**：:205-206 设置了 `_last_error` 并 `log.error`，诊断面板可见。缺陷定性修正为「无恢复、无主动用户引导」，违反 degrade→guide 纪律。修法不变（见 P2-9）。
- **CORE-6（裸 except 重发）**：translator.py:348/:413 的 `except Exception` **本意是 `stream_options={"include_usage": True}` 不被端点支持时的降级重试**（去掉该参数重发一次），不是通用重试。问题仍成立：401/429/连接错误也会触发这次降级重试（对限流端点翻倍请求），且原异常被吞。修法：把降级条件收窄为 BadRequestError（见 P2-5）。

### 1.3 报告遗漏、本次复核新发现（4 条）

| 编号 | 位置 | 问题 |
|---|---|---|
| NEW-1 | ui/panel/tabs/vad_tab.py:533 | 与 UI-2 同款硬编码 `app_version="0.2.0"`，一并修 |
| NEW-2 | core/diagnostics.py:64 | `summary["version"] = "dev"` 硬编码——诊断包版本恒为 dev，随 UI-2 的版本单一来源一并修 |
| NEW-3 | pipewire.py:209 vs wasapi.py:509-513 vs coreaudio.py:175-182 | 队列满丢弃策略三后端不一致（pipewire 丢最新、其余丢最旧），实时性语义应统一为丢最旧 |
| NEW-4 | pyproject.toml:142-147 | 注释描述（"inline noqa"）与实际机制（per-file-ignores）矛盾，随 ARCH-4 修 |

---

## 2. Phase 0：发布阻塞 + 启动崩溃 + 虚假声称清零（1–2 天）

### P0-1【REL-1】tag 发布 v 前缀对齐（发布阻塞，最高优先级）

**修法**（3 个文件）：

1. `scripts/package_macos.sh:10`：
   ```bash
   VERSION="${VERSION:-0.1.0}"
   VERSION="${VERSION#v}"
   ```
2. `scripts/package_linux.sh:9`：同上两行（fpm 版本号 :53-54 自动受益）。
3. `.github/workflows/release.yml` 增加 fail-fast 与 dispatch 版本号来源，build job 第一步之后插入：
   ```yaml
   - name: Resolve version
     shell: bash
     run: |
       if [[ "${{ github.event_name }}" == "push" ]]; then
         [[ "$VERSION" =~ ^v[0-9]+\.[0-9]+\.[0-9]+([.-][0-9A-Za-z.-]+)?$ ]] || { echo "invalid tag: $VERSION"; exit 1; }
       else
         # workflow_dispatch：取 release-please manifest 版本，避免分支名变垃圾版本号
         VERSION="v$(python - <<'EOF'
   import json;print(json.load(open(".release-please-manifest.json"))["."])
   EOF
   )"
         echo "VERSION=$VERSION" >> "$GITHUB_ENV"
       fi
   ```
   （注：env 级 `VERSION: ${{ github.ref_name }}` 保留，此步骤负责规范化覆盖。）

**验收**：本地 `VERSION=v0.1.0 bash scripts/package_linux.sh`（可只验证到 AppImage 命名行）产物名无 v；推一个 `v0.0.1-rc.1` 测试 tag 走完整 release.yml，update-manifest 作业绿。

### P0-2【REL-2】Release 产物白名单化

**修法**（release.yml）：
- ✅ **已解决（2026-08-30）**：preload 组件取消——`scripts/build_preload.py` 已删、无 preload zips 产出，REL-2 的 preload 部分随之消解（保留 update_sidecar.exe 白名单处理）。
- upload-artifact 的 path 改为显式清单：
  ```yaml
  path: |
    dist/LiveTranslate-*-setup.exe
    dist/LiveTranslate-portable-*.zip
    dist/LiveTranslate-*-macos.dmg
    dist/LiveTranslate-*-x86_64.AppImage
    dist/*.deb
    dist/*.rpm
    dist/SHA256SUMS.txt
  ```
- update_sidecar.exe 不进 Release（它是便携版内嵌组件，已在便携 zip 的 `tools/` 内）。

**验收**：测试 tag 发布后 Release 页无 preload zip / sidecar；latest.json 引用的每个 asset 可下载且 sha256 匹配。

### P0-3【AUD-1】macOS 启动崩溃修复（懒加载 + 降级）

目标不是补完采集（D13 spike 仍是 G3 前置），而是**启动不崩 + 明确降级提示**，让 G3 清单能开始跑。

**修法**：
1. `audio/backends/coreaudio.py`：
   - `_MiniaudioAdapter.__init__` 不再 import；`list_devices`/`open_capture` 内首行：
     ```python
     try:
         import miniaudio
     except ImportError as e:
         raise AudioBackendUnavailable("miniaudio 未安装（macOS 采集绑定待 D13）") from e
     ```
     （`AudioBackendUnavailable` 新增于 `audio/backend.py`，纯异常类。）
   - `CoreAudioBackend.__init__` 改为**不构造 adapter**（延迟到首次 list/start）；`start()` 捕获 `AudioBackendUnavailable` 写入 `_last_error` 并 return（现有 SCK 分支同款模式）。
2. `audio/registry.py:create_audio_backend()` 包 try/except：构造失败 → `log.error` + 返回 `NullAudioBackend()`（app 保持可用，诊断面板报真相——与文件 docstring 既有承诺一致）。
3. `ui/platform_notes.py` macOS 分支追加一行采集现状说明（i18n 键双写）。

**测试**：`tests/audio/test_coreaudio_lazy.py`——`sys.modules` 屏蔽 miniaudio 时：构造 CoreAudioBackend 不抛、start 置 last_error、registry 返回 NullAudioBackend。
**验收**：macOS 真机（G3 首项）启动到 UI，诊断页显示采集不可用原因。

### P0-4【ARCH-1】复活分层守护（一行 + 回归确认）

**修法**：`tests/test_architecture.py:99-104` 禁止前缀改点分：
```python
rules = {
    "livetranslate/core": ("livetranslate.ui", "livetranslate.audio", "livetranslate.asr"),
    "livetranslate/modeling": ("livetranslate.ui", "livetranslate.audio", "livetranslate.asr"),
    "livetranslate/audio": ("livetranslate.ui", "livetranslate.asr", "livetranslate.modeling"),
    "livetranslate/asr": ("livetranslate.ui",),
}
```
**验收**：pytest 该测试绿（当前代码恰好合规，推理已确认；若红则说明有真违规，先修代码）。

### P0-5【CORE-9/D1】对比度守卫：实现而非删除声称

选择"补实现"而非"删声称"——14 套预设是产品卖点，静默低对比度不可接受。

**修法**（`core/theme.py` 新增纯函数，无 Qt）：
```python
def relative_luminance(hex_color: str) -> float:
    """WCAG 2.x relative luminance (0-1)."""
    h = hex_color.lstrip("#")

    def lin(c8: int) -> float:
        c = c8 / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def contrast_ratio(fg: str, bg: str) -> float:
    l1, l2 = relative_luminance(fg), relative_luminance(bg)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)
```
- 规则定义（写入 theme.py docstring + CLAUDE.md §14）：`translation_color` 与 `original_color` 对 `bg_color` 的对比度 **≥7:1**；不达标预设必须声明 `"outline_compensation": <px>`（≥2）由 overlay 渲染描边；`timestamp_color` 属次要信息，门槛 4.5:1。
- `migrate_style` 不动；新增 `validate_style_contrast(style) -> list[str]` 返回违规描述。
- 预设整改：按精确计算修正未达标色——预判至少 solarized `original_color`（#839496→提亮至 #93a1a1 基线档）、one_dark `original_color`（#abb2bf→#c8ccd4 级）、tokyo_night `original_color`（#a9b1d6→#b8c0e0 级）需要调整；以脚本算出精确值后落定，**调色后需目检三套改过的预设**（视觉回归）。
  注意 bg_opacity <255 的预设（transparent 120）实际对比度受桌面影响，守卫只对不透明度 ≥200 的预设强制 7:1，transparent 类强制要求描边补偿字段。

**测试**（tests/core/test_theme.py 追加）：遍历 `STYLE_PRESETS` 全部 14 套，对每套断言 `validate_style_contrast` 为空；对 transparent 断言 outline 补偿 ≥2；`contrast_ratio("#ffffff","#000000")` == 21 等基准值。
**验收**：测试绿 + overlay 对带 outline 补偿的预设真的渲染描边（overlay 侧接线：读 style 中 outline_compensation 加 text-shadow/描边，一行 QSS 或 QPainter path 调整）。

### P0-6【D4/D7/D8/D9 + ARCH-4 + NEW-4】CLAUDE.md / pyproject 措辞清零

- CLAUDE.md：pytest 数字更新为实跑值（执行时重跑 `uv run pytest tests/ --collect-only -q` 取真值）；overlay 行数 1191→1388；§17 E402 措辞改"per-file-ignores 豁免（__main__.py 与 modeling/manager.py）"；§6 引擎契约措辞按 P2-11 结果更新；§14 对比度声称在 P0-5 落地后保留并补"守卫位于 tests/core/test_theme.py"；D8 动画：**决策 = 更新文档为实测值（200/300/150ms）**——动效已按现值打磨，改代码风险大于收益，同时把三个时长提为 ui/overlay.py 与 subtitle_window.py 的命名常量（`ANIM_COMPACT_MS=200` 等）防再漂移。
- pyproject.toml:142-147 注释改为如实描述 per-file-ignores。

---

## 3. Phase 1：隐私与供应链（3–5 天，G6 用户试跑前置）

### P1-1【SEC-1】日志去语音内容 + 诊断包脱敏兜底

**修法**：
1. `core/pipeline.py` 四处（:353, :528, :764, :840）INFO 只留元数据，内容降 DEBUG：
   ```python
   log.info("ASR [%s] %.0fms, %d chars", source_lang, asr_ms, len(original_text))
   log.debug("ASR content: %s", original_text)  # 翻译侧同理
   ```
2. 新增 settings 键 `log_transcript`（默认 false）：为 true 时把 DEBUG 级内容行放行（logging level 按模块配置）。读取处给默认值（旧设置兼容纪律）。i18n 面板"诊断"页加开关说明（双写键）。
3. `core/diagnostics.py:write_redacted_zip` 纵深防御：打包日志时按行剔除匹配 `(ASR|Translate|Extra translate) .*:` 旧格式残留行（防历史日志文件混入）——实现为一个 `redact_text` 内的正则替换为 `***`。
4. README/privacy 文档的"默认剔除字幕内容"承诺与本修对齐（P4）。

**测试**：pipeline 测试用 fake overlay/controller 跑一段，断言 caplog 的 INFO 记录不含原文、DEBUG 含；diagnostics 测试构造含旧格式行的假日志，断言 zip 内已剔除。

### P1-2【SEC-3】模型下载路径穿越校验

**修法**（`modeling/hub_downloader.py`）新增：
```python
def _safe_dest(dest_root: Path, rel: str) -> Path | None:
    p = Path(rel)
    if p.is_absolute() or ".." in p.parts or p.anchor:
        return None
    dest = (dest_root / p).resolve()
    try:
        dest.relative_to(dest_root.resolve())
    except ValueError:
        return None
    return dest
```
:250 处改为 `_safe_dest` 校验，None 时 `log.warning("skipped unsafe path in repo tree: %s", entry.path)` 并跳过（检测→降级→引导，不静默）。Windows 保留名（CON/NUL 等）可加一层 `name.upper() in _RESERVED` 判断。

**测试**：构造恶意 entry.path（`../../evil`、绝对路径、`a/../..`），断言跳过且不写出 dest_root 之外。

### P1-3【SEC-4】供应链 pin 与 SSL 纪律

1. **silero 固定版本**：manager.py:208,239 `snakers4/silero-vad:master` → 固定 tag（silero-vad 仓库稳定 tag 为 `v5.1`/`v5.1.2` 系列；执行时用 `git ls-remote --tags` 确认最新稳定 tag 后落定，**不得继续用 master**）。
2. **relaxed-SSL 默认关闭**：manager.py:215-216 的回退仅在环境变量 `LIVETRANSLATE_RELAX_SSL=1`（用户显式）时启用，否则直接抛带引导的错误（"SSL 校验失败，请检查系统证书/代理；确需放宽见文档"）。`_load_silero_relaxed_ssl` 保留但加门。
3. **trust_remote_code 残余风险收敛**：sensevoice.py:50 / funasr_nano.py:55 保留（FunASR 模型加载机制所需），但确保模型下载路径经 hub_downloader 的 **rev pin**（现状已按 revision 下载，核对 download_asr 传的 rev 非 None）；在 docs/development/licenses.md / 风险表追加记录："上游仓库被攻破 → worker 进程内代码执行"为已接受风险，缓解 = revision pin + 下载 sha 校验（若 hub_downloader 有 manifest sha 则核对，无则列为 P1 增强项）。vendor/funasr_nano 不动（纪律）。

**测试**：relaxed-SSL 门控单测（无环境变量时抛错）；silero tag 字符串守卫测试（tests/modeling/ 断言不含 ":master"）。

### P1-4【CORE-3】诊断路径折叠扩展到数据根/仓库根/Linux home

**修法**（diagnostics.py）：
```python
_LINUX_HOME_RE = re.compile(r"/home/[^/\"'\s]+")
```
并在 `redact_text` 增加对**运行时数据根**的折叠：`redact_text` 接受可选 `extra_roots: list[str]`（由 write_redacted_zip 传入 `core.paths` 的数据根/PROJECT_ROOT 字符串），按字面前缀替换为 `<DATA_ROOT>/...`、`<REPO>/...`。优先级：数据根 > home > Users 正则。

**测试**：构造含 `D:\biancheng\LiveTranslate\models\...`、`/home/alice/.cache/...`、`C:\Users\x\...` 的文本，断言三种均被折叠。

### P1-5【CORE-4】代理凭据掩码

**修法**：
1. manager.py:54：`log.info("Download proxy active: %s", _mask_proxy(proxy))`；
2. `_mask_proxy` 放 `modeling/manager.py`（或 core 公共位置）：`re.sub(r"(?<=//)([^@/]+)(?=@)", "***@", url)` 掩掉 userinfo；
3. diagnostics.py `_SECRET_VALUE_RE` 追加 URL userinfo 模式与"非 sk- 的长 key"不处理（保持现状，但在 redact_dict 中 api_key 类键已整体掩码 :38-39——核对 settings 诊断卡确实走 redact_dict，已确认 :78）。

**测试**：`http://user:pass@host:1080` → `http://***@host:1080`。

### P1-6【SEC-2】settings 文件权限最小化（P0 级小修）

**修法**（settings.py `save_settings_to`）：
```python
tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")  # 随机化（pid 足够，避免引入 uuid 依赖噪音）
tmp.write_text(...)
if os.name == "posix":
    os.chmod(tmp, 0o600)
tmp.replace(path)
```
（chmod 在 replace 前对 tmp 做，保证落盘即 0600。DPAPI/Keychain 加密列为 P2 之后的可选增强，不在本轮。）

**测试**：POSIX 下 monkeypatch 验证 chmod 调用；tmp 名含 pid 不复现固定名。

---

## 4. Phase 2：运行时健壮性（1 周）

### P2-1【CORE-1】funasr MS 缓存完整性

**修法**（modeling/cache.py:259-263）：MS 分支改用与 HF 对称的完成度判断——把 `_ms_model_path(...).exists()` 替换为 `_ms_repo_complete(ms_org, ms_name, models_dir=models_dir)`（该函数 :211 已存在且覆盖历史布局）。注意 `_ms_repo_complete` 默认 min_bytes=50MB，funasr SenseVoice 权重满足；若有小模型别名，按其实际大小传 min_bytes（从 `_MODEL_SIZE_BYTES` 查）。
**兼容**：已被"空目录骗过"的存量用户 → is_asr_cached 变 False → 下载流程自动补全，无需迁移。
**测试**：tmp 目录构造空快照目录 vs 完整目录两种 fixture。

### P2-2【CORE-2 + CORE-10】队列纪律与 stop() 有界化

**修法**（core/pipeline.py）：
1. 统一入队辅助（capture 与 ASR 线程共用 drop-oldest 语义）：
   ```python
   def _enqueue_asr_item(self, item) -> None:
       try:
           self._asr_queue.put_nowait(item)
       except queue.Full:
           with contextlib.suppress(queue.Empty):
               self._asr_queue.get_nowait()
           with contextlib.suppress(queue.Full):
               self._asr_queue.put_nowait(item)
           log.warning("ASR queue full, dropped oldest segment")
   ```
2. `_drain_interim_duplicates` :734 的放回改走 `_enqueue_asr_item`。
3. `stop()` :264 哨兵：先 `get_nowait` 清空队列（stop 语义 = 放弃未处理段，日志记数量），再 `put_nowait(None)`——队列已空，必不阻塞。
4. stop() :270-278 的尾部 flush 加保护：`self._asr_ctl.ready` 之外再包 `try/except` + 单次 transcribe 已有的 60s 超时不变，但把 flush 移到**独立守护线程 + join(timeout=3)**，超时即放弃并 log.warning（UI 退出优先）。或最小改动：flush 前检查 worker 最近一次 ping 存活，不存活直接跳过。二选一，推荐后者（改动小）。

**测试**：构造 fake controller（transcribe sleep），队列填满后调 stop()，断言 3s 内返回；drain 场景断言非 interim 项被保留。

### P2-3【CORE-5】settings 非对象 JSON 守卫

**修法**（settings.py:24-31）：
```python
data = json.loads(path.read_text(encoding="utf-8"))
if not isinstance(data, dict):
    log.warning("Settings at %s is valid JSON but not an object; using defaults", path)
    return None
return data
```
**测试**：写 `[]`、`"x"`、`null` 三种文件，断言 load 返回 None 且应用启动路径回退默认（app 层已有 None 处理，核对一处）。

### P2-4【CORE-6】翻译降级重试收窄为 BadRequest

**修法**（translator.py:348/:413 两处同改）：
```python
from openai import BadRequestError

try:
    stream = self._client.chat.completions.create(
        **base_kwargs, stream_options={"include_usage": True}
    )
except BadRequestError as e:
    log.info("Endpoint rejected stream_options, retrying without: %s", str(e)[:120])
    stream = self._client.chat.completions.create(**base_kwargs)
```
401/429/连接错误不再被吞与重发，按既有 errors.py 分类上抛。
**测试**：mock client 首次抛 400 → 二次成功；抛 429 → 直接上抛（call_count==1）。

### P2-5【CORE-7】Translator 共享状态加锁

**修法**：`Translator.__init__` 加 `self._state_lock = threading.Lock()`；`_append_history` 全函数体、`_build_system_prompt` 读 `_history` 的切片、`clear_history`、token 计数读写（pipeline 侧 `_total_prompt_tokens` 等计数器也加 `Pipeline._stats_lock`）入锁。临界区都是内存操作，开销可忽略。
**测试**：8 线程并发 translate（mock client），断言 history 长度 ≤ max_keep 且无异常、计数等于请求数。

### P2-6【CORE-8】json_response 默认 json_object

**修法**（translator.py:295-308）：模型设置新增可选字段 `json_schema_mode`（默认 false）；false 时发 `{"type": "json_object"}`（DeepSeek/Qwen 通吃），true 时保留现 strict schema。面板翻译页勾选框（i18n 双写）。README/文档同步（原文案写的就是 json_object）。
**测试**：两种模式的 kwargs 装配单测。

### P2-7【CORE-11】ASR 线程不再触碰 Qt 对象

**修法**：pipeline 在 `start()` 时从 panel 快照 `asr_language`（及后续需要的键）到 `self._asr_language_snapshot`；面板设置变更经既有 `set_asr_language()` 信号路径更新快照（app.py 已接线该路径，核对）。:340 改读快照。
**验收**：grep 确认 ASR/capture 线程不再引用 `self._panel`。

### P2-8【AUD-2】WASAPI PyAudio 生命周期

**修法**（wasapi.py）：
- `start()` :148 前：`if getattr(self, "_pa", None): self._pa.terminate()`；
- `stop()` :189-191 关流后追加 `self._pa.terminate(); self._pa = None`；
- `__del__` 保留为兜底。
**测试**：fake pyaudiowpatch（monkeypatch 模块级符号），start→stop→start 断言 terminate 计数 == 2、实例计数 == 2 且无泄漏悬挂。

### P2-9【AUD-3 + NEW-3】PipeWire 自愈重启 + 丢弃策略统一

**修法**（pipewire.py）：
1. `_read_loop` parec 退出分支改为**退避重启**：重试间隔 1/2/4s，上限 5 次；超限置 `_last_error` 并调用新增 `self._on_fatal_error`（构造时可选注入的回调）。app.py 装配时把回调接到 overlay 横幅/平台提示（复用既有错误横幅通道，i18n 键双写）。
2. :209 队列满从 `suppress(queue.Full)`（丢最新）改为与 wasapi/coreaudio 一致的**丢最旧**（get_nowait 再 put_nowait）。
**测试**：fake Popen（首次立即退出、第二次正常）断言重启发生；退出 6 次断言 fatal 回调被调用且 read_chunk 行为明确。

### P2-10【ASR-1】引擎注册表诚实化

**修法**：
1. `asr/registry.py` `EngineInfo` 增加 `worker_ready: bool` 字段：whisper-cpp/mlx-whisper 为 False（绑定待 D13），其余 True；
2. UI 识别页对 worker_ready=False 的引擎渲染"即将推出"徽标并禁用选择（或允许选择但依赖对话框明确说"该引擎尚未接入 worker"）；
3. `availability.py` 探针区分"缺依赖"与"未实现"两种不可用原因（返回枚举，UI 文案分开，i18n 双写）。
**测试**：registry 守卫测试断言 `ENGINE_REGISTRY` 中 worker_ready=True 的引擎集合 == `_ENGINE_FACTORIES` 键集合（+remote 特例）——把"契约偏离"变成测试守护。

### P2-11【ARCH-2】引擎依赖契约落地（移 fbank）

**修法**：`audio/fbank.py` 全仓唯一消费方是 sensevoice_onnx 引擎 → **移入 `asr/fbank.py`**（纯 numpy，不引入任何 audio 采集依赖），改 sensevoice_onnx.py:24 import，改 tests/audio/test_fbank_parity.py 路径到 tests/asr/。funasr.py 懒导入兄弟引擎属 asr 层内部，合法，不动。
随后把 `test_engines_stay_behind_the_contract` 从 denylist **升级为 whitelist**：引擎模块允许 import 的前缀 = `livetranslate.asr`（含 protocol/vendor）、`livetranslate.core.i18n`、`livetranslate.core.paths`、`livetranslate.modeling`、标准库/第三方。
**验收**：CLAUDE.md §6 契约文字与代码一致（P0-6 文档项收尾）。

### P2-12【ARCH-3】补三个 AST 盲区守护

**修法**（tests/test_architecture.py 追加）：
1. **相对导入**：`_imports_of` 对 `node.module is None` 或 `node.level > 0` 的 ImportFrom，按文件路径解析出目标模块点分名（包内相对跳转，跨层相对导入几乎不存在，但守护要闭环）；
2. **freeze_support 位置**：新测试断言 `__main__.py` 文本中 `freeze_support()` 出现在任何 `from livetranslate.` / `import livetranslate.` 行之前（CLAUDE.md §17 事故的回归网）；
3. **server 包纳入扫描**：`_python_files` 增加 `src/livetranslate_server` 目录，规则 = 不得 import 主包（两包隔离）。

### P2-13【UI-1】向导连接测试线程化

**修法**（wizard.py:157-187）：用 `QThread`（或仓库既有模式：找 app.py 下载流的线程+信号写法对齐）承载网络调用；按钮状态机：点击→禁用+"测试中…"→完成→成功绿/失败红（i18n 已有键）+恢复可点。测试期间关闭向导需 join/忽略结果（守护线程 + 存活标志）。
**测试**：offscreen QTest 点击按钮，事件循环不阻塞（处理事件后断言按钮已禁用且窗口仍可响应）。

### P2-14【UI-2 + NEW-1 + NEW-2】版本单一来源

**修法**：新建 `core/version.py`：
```python
def app_version() -> str:
    try:
        from importlib.metadata import version

        return version("livetranslate")
    except Exception:
        return "dev"
```
about_tab.py:32 改为 re-export；dependency_dialog.py:85、vad_tab.py:533、diagnostics.py:64 三处消费方改调它。
**测试**：冻结/开发两态的版本解析单测（importlib.metadata 缺失回退 dev）。

### P2-15【UI-3】默认引擎/设备走 recommend_engine

**修法**：panel.py:106-108 的回退默认改为**由组合根注入**：app.py 启动时用 `asr.registry.recommend_engine(sys.platform, systeminfo.detect_accelerator())` 计算推荐引擎与设备，作为回退传入面板/设置桥（ui 层不直接 import asr.registry 的话经 app.py 传递——先查 test_architecture 规则：ui 未被禁止 import asr，可直接用，但经 app.py 注入更符合组合根语义，二选一，推荐 app.py 注入）。
**验收**：无 N 卡 Windows 机首启默认设备为 cpu（或推荐值），不再出现无效 cuda 默认。

### P2-16【UI-7】click-through 定时器按需化

**修法**（overlay.py）：`_ct_timer` 不在 `__init__` 启动；click-through 设置开启时 start、关闭时 stop；`_check_click_through` 内加脏标记——仅目标状态与当前 WS_EX_TRANSPARENT 位不一致时才调 SetWindowLongW（读一次 GetWindowLongW 对比）。
**测试**：offscreen 下未启用时断言 timer.isActive() False。

### P2-17【UI-9】X11 root window 修正

**修法**（x11.py:200）：
```python
root = x11.XDefaultRootWindow(display)
```
（返回 c_ulong 兼容类型；XUngrabKey :219 同用该 root。）并评估在建立 display 后设置 `XSetErrorHandler` 为记录型处理器（防 BadWindow 类错误被默认处理器直接终止进程）——列为本项的防御性附带，若工作量大则拆独立项。
**验收**：g4-linux 真机清单增加专项：注册/注销热键各 10 次无崩溃（写入 docs/checklists/g4-linux.md）。

### P2-18【UI-10】Wayland 探测单一事实来源

**修法**：`platform/registry.py` 新增（或放 platform/system.py）：
```python
def is_wayland_session() -> bool:
    return (
        bool(os.environ.get("WAYLAND_DISPLAY"))
        or os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland"
    )
```
替换 window.py:111、registry.py:32、platform_notes.py:22、diagnostics.py:113 四处（diagnostics 保留原始环境变量展示，判定用统一函数）。
**测试**：环境变量组合矩阵单测（仅 WAYLAND_DISPLAY / 仅 XDG_SESSION_TYPE / 双无 / XWayland 场景）。

### P2-19【SEC-5】远程 ASR 服务器默认收敛

**修法**（livetranslate_server/__main__.py）：
1. `--host` 默认 `0.0.0.0` → `127.0.0.1`；help 文本注明"局域网共享请显式 --host 0.0.0.0 并设置 --token"；
2. 新增 `--token`（可选）：设置后所有请求需带 `X-ASR-Token` 头，缺失/不符 → 401；
3. 请求体上限：FastAPI 中间件检查 Content-Length（如 25MB），超限 413；
4. 客户端配套：settings 新增 `remote_asr_token` 键（可空），`asr/remote.py` 请求头注入；UI 识别页 remote 配置区加 token 输入（密码掩码，i18n 双写）。
**验收**：server 文档（docs/developers 或 README 远程段落）同步；无 token 服务端对无 token 客户端保持兼容（双方都空 = 不启用认证，本地回环默认安全）。

### P2-20【SEC-6】sidecar 参数认证与完整性复核

**修法**（updater/swap.py + 主进程调用侧 core/updater.py 或 about_tab 的启动点）：
1. **一次性 token**：主进程 `secrets.token_hex(16)` → 新增 `--token` 参数；sidecar 首行校验（防任意本地进程驱动换血）；
2. **路径约束**：`--app-dir`/`--new-dir` 必须同父目录且 new-dir 位于临时 staging 前缀下（resolve 后校验），`--restart` 必须等于 `app-dir/<已知 exe 名>`；
3. **sha256 复核**：主进程把已验证产物的 sha256 清单文件路径传 `--checksums`，sidecar 换血前对 new-dir 关键文件（LiveTranslate.exe 等）复算——缩小验证与换血间的 TOCTOU 窗口（完全消除需文件系统级原子性，接受残余风险并在 docstring 注明）；
4. 协议版本化：新增 `--protocol 2`，sidecar 拒绝未知版本。
**测试**：swap.py 单测扩展——token 错误拒绝、路径逃逸拒绝、checksum 不符拒绝、首步 os.replace 失败回滚（补 P1 测试缺口）。

### P2-21【UI-4/5/6】主题令牌统一（迁移制）

一次性全量替换风险高，采用**令牌扩展 + 逐文件迁移**：
1. `core/theme.py` 扩展语义令牌：`THEME_TOKENS = {bg, surface, fg, fg_muted, accent, ok, warn, error, log_bg, ...}`，DEFAULT_STYLE 对齐 §3.5 令牌（bg #0E1116、译文 #F2F4F7、原文 #A9B2BF、强调 #4C8DFF）——**注意**：改 DEFAULT_STYLE 是视觉变更，需目检确认；若与 overlay 现状观感差异大，则令牌取现状值、文档令牌反向对齐（二选一，执行时与产品意图确认，倾向后者：令牌跟随已验收的视觉）。
2. 提供 `style_qss(style, role)` 小工具生成片段；
3. 迁移清单（逐项小提交）：overlay.py 硬编码 12 处（#6cf/#8b8/#db8/#2a2a3a/#ddd/#555）；log_window/dialogs×3/benchmark_tab 的深色日志视图改读令牌（light 主题下给浅色变体）；
4. `_chrome.py` 作为参照实现不动。
**验收**：light/dark 两套主题下目检 5 个迁移文件 + 渲染级测试（既有 77ad252 模式）扩展覆盖。

### P2-22【LOW 组合修】

- funasr_nano.py:78 `tempfile.mktemp` → `tempfile.mkstemp`（返回 fd+path，用完关 fd）；
- core/updater.py:204 `extractall` → 成员路径过滤（复用 P1-2 的 `_safe_dest` 逻辑，提取为公共函数）；
- 新增 `.github/dependabot.yml`（github-actions + pip 周更，宽 pin 现状下的补偿）；
- subtitle_settings.py:263 `"OK"` → `t("common_ok")`，i18n zh/en 双写（zh: "确定" / en: "OK"）。

---

## 5. Phase 3：测试补血（随 P0–P2 穿插，独立核算 1 周）

按风险排序（与 REVIEW §5 P0/P1 覆盖缺口一致）：

| 优先级 | 目标 | 方案要点 |
|---|---|---|
| ★★★ | `asr/client.py` ASRClient 进程级 | 用最小 fake engine（echo 引擎）走真 spawn+Pipe：transcribe 往返、60s 超时杀进程重拉、worker 崩溃 3 次上限。CI Windows/Linux 可跑（spawn 跨平台） |
| ★★★ | `core/pipeline.py` 运行时循环 | fake backend/controller/overlay：设备断连（read_chunk 恒 None/抛错）、静音冲刷、队列满丢最旧、stop() 忙碌时有界返回（P2-2 的回归网）、翻译池异常不炸循环 |
| ★★★ | `audio/backends/wasapi.py` 假设备注入 | monkeypatch pyaudiowpatch 符号（PyAudio/stream/设备枚举），覆盖 start/stop/restart/mic 混音/丢最旧；517 行主平台后端不能再裸奔 |
| ★★ | `updater/swap.py` | 首步失败回滚、token/路径/checksum 拒绝（P2-20）、跨平台 _pid_alive |
| ★★ | settings 损坏 canonical 回退 | 语法损坏/非对象/缺键三种，含迁移路径不回退 |
| ★★ | `asr/controller.py` | 3 次重启上限、RSS 回收阈值、pending language/padding 延迟应用 |
| ★ | transcript_writer 落盘 | 会话三件套写入/关闭/并发写 |
| ★ | livetranslate_server | FastAPI TestClient：转写往返、token 认证、body 上限 |
| ★ | vad/processor facade、remote.py | 接口级冒烟 |

引擎标记测试治理：`test_vad_onnx_scorer.py` 补 skipif（onnxruntime 在 base，但 silero 模型文件缺失时自跳过——核实其真实依赖后定性；若 base 依赖完整可跑则保留并说明）。`test_sensevoice_onnx_parity.py` 维持人工门属性但在文档写明。

---

## 6. Phase 4：文档同步总清单（每 Phase 收尾随手做，最后总清）

| # | 文件 | 内容 |
|---|---|---|
| 1 | CLAUDE.md | §1 pytest 数字实跑更新；§2 macOS 缺口描述升级（"启动即崩已修，采集接线仍未完成"）；§6 引擎契约按 P2-11 结果改（fbank 已入 asr，whitelist 化）；§8 overlay 行数 1388；§13 Linux pipewire 标注"回环完整、mic 混音缺失（AUD-4）"；§14 对比度守卫落地说明 + 动画时长改实测值 200/300/150ms；§17 E402 措辞 |
| 2 | docs/development/重做执行计划.md | :21,:948 `docs/benchmarks/` → 实际基准记录位置（或建目录）；:22,:962 → `docs/checklists/g6-user-test.md`；§0 执行记录补齐 2026-08-18 后全部里程碑（c3c2022、66b76ff、77ad252、75d09bc、ca666bb 等）+ 本整改各 Phase |
| 3 | README.md | :32 web installer 降级为"计划中（当前 Release 提供完整安装器/便携 zip）"；隐私段落与 P1-1 对齐；json_response 说明与 P2-6 对齐 |
| 4 | docs/privacy（如存在）/ faq | "默认剔除字幕内容"承诺范围写明（日志默认不含内容、诊断包可选附带最近一条） |
| 5 | docs/development/licenses.md / 风险表 | SEC-4 trust_remote_code 残余风险记录 |
| 6 | docs/checklists/g3-macos.md | 首项改为"启动不崩 + 采集降级提示可见"（P0-3 验收） |
| 7 | docs/checklists/g4-linux.md | 增 X11 热键注册/注销稳定性专项（P2-17） |
| 8 | server 文档 | 默认 host 变更 + token 用法（P2-19） |

---

## 7. 风险与取舍声明

1. **P0-5 对比度整改可能改色**：solarized/one_dark/tokyo_night 的 original 色提亮后观感微变——属"修正错误"而非"风格变更"，但需目检；若维护者偏好原色，可改走 outline 补偿字段（方案已支持）。
2. **P2-2 stop() 语义变化**：清队列放弃未处理段是刻意取舍（退出优先），与"队列满丢最旧"的实时性纪律一致，需在 docstring 注明。
3. **P2-6 json_response 默认变更**：已开 json_response 的用户，行为从 strict schema 变 json_object——对支持 strict 的端点输出质量可能略降；用 per-model 开关保留旧行为，设置迁移时给现有 json_response=true 的模型自动开 json_schema_mode=true 保持行为不变。
4. **P2-19 server 默认 host 变更**：已按旧文档把 server 部署在 LAN 的用户需显式加 `--host 0.0.0.0`——破坏性变更，release note 必须写。
5. **SEC-4 silero tag**：pin 到的 tag 需人工确认与现有 silero_vad 包版本/onnx 导出兼容（v5.x 模型输入输出形状核对 scripts/export 路径）。
6. **P2-21 令牌迁移**：分 5+ 个小提交推进，每提交带渲染测试，避免大爆炸式视觉回归。

## 8. 完成定义（DoD）

- 全部 Phase 收尾质量门绿（ruff/format/mypy/pytest）；
- `--smoke` 冻结冒烟过（P0 后跑一次，确认 AUD-1 修复不影响 Windows 主链）；
- 测试 tag 走通完整 release.yml（P0-1/P0-2 的实证验收）；
- REVIEW.md 全部编号发现在本文档 §1 有裁决、在 Phase 中有落点；
- 重做执行计划.md §0 与 CLAUDE.md 无已知失真。
