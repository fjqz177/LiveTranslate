# LiveTranslate 全仓深度 Review 报告

- **审查日期**：2026-08-20
- **审查对象**：`D:\biancheng\LiveTranslate`，分支 `rewrite`（工作区干净，HEAD `ca666bb`）
- **规模**：115 个源码 .py + 62 个测试文件，约 2.4 万行
- **方法**：7 路并行子系统审查（架构 / core+modeling / audio+asr / ui+platform / 测试质量 / 打包·CI·文档 / 安全）+ 质量门实跑（ruff / mypy / pytest）+ 最高严重度发现人工亲验交叉确认。全部只读，未修改任何文件。
- **证据**：每条发现附 `文件:行`；多处声称经字节级/命令级实测（BOM 字节、Ed25519 验签、产物体积、grep 全仓检索）。

---

## 0. 执行摘要与评分卡

| 维度 | 评级 | 一句话结论 |
|---|---|---|
| 架构设计 | **A−** | 分层清晰、依赖方向正确、守护测试机制优秀；但 1 条核心守护是**死代码**，2 处引擎契约偏离 |
| 代码质量 | **B+** | core/ 严格类型、错误分类完整、线程模型设计良好；存在 2 处队列/线程竞态与若干被吞异常 |
| 测试 | **B** | 483 个测试函数 + 扎实的守卫测试（架构/依赖/i18n）；但**最危险的运行时路径零覆盖** |
| 安全 | **B−** | 更新链（Ed25519）实现正确、无远程可利用高危；但隐私脱敏承诺失效 + 供应链信任缺口 |
| 发布就绪 | **B−** | 打包链设计闭环、本地产物实测达标；但 **v 前缀 bug 会使首个 tag 发布失败** |
| 文档一致性 | **B−** | 大量声称经核实为真；但若干关键声称与代码不符（对比度守卫、macOS 影响、Linux 完整度） |

**质量门实证（2026-08-20 实跑）**：`ruff check` ✅ 全过；`ruff format --check` ✅ 215 文件；`mypy src` ✅ 110 文件 0 issue；`pytest tests/` ✅ **555 passed**（CLAUDE.md 声称"约 453"——文档基线过时）+ 1 个已知弃用警告（`i18n.py:17` `locale.getdefaultlocale`，Python 3.15 移除）。

**Top 修复优先级（详见 §11）**：① release.yml v 前缀 bug（发布阻塞）② macOS 启动崩溃（文档低估）③ 对比度守卫缺失（虚假声称）④ 日志含语音内容 + 诊断包脱敏失效 ⑤ 引擎契约与死代码守护。

---

## 1. 架构与分层

### 1.1 验证结果（tests/test_architecture.py，11 条规则，全绿）

| 规则 | 状态 |
|---|---|
| 仓库根无 .py 模块；`__init__.py` 全空（18 个均 0 字节） | ✅ 有效 |
| `__main__.py` 独占导入序（apply_cache_env 先于 torch；shim 不 import Qt） | ✅ 有效 |
| core/modeling/audio/asr 零 PyQt6 | ✅ 有效（亲验：PyQt6 仅 ui/ 29 处 + platform/window.py + app.py） |
| 仅 platform/window.py 可 import Qt；platform 不得 import ui / asr.engines | ✅ 有效 |
| 仅 asr/ 内部可 import asr.engines（GUI 永不加载引擎） | ✅ 有效（`asr.engines` 仅 worker.py + 引擎内部导入） |
| `livetranslate.app` 组合根仅 `__main__.py` 导入 | ✅ 有效 |
| **分层不得向上（core/modeling/audio/asr）** | ❌ **死代码**（见 1.2） |

### 1.2 重大发现

- **[ARCH-1 · 高] `test_layers_do_not_reach_up` 是死代码**（`tests/test_architecture.py:99-104`）：规则字典的值（禁止前缀）写成**斜杠分隔**（`"livetranslate/ui"`），而 `_has_import`（:42-43）比较的是**点分隔** import 名（`"livetranslate.ui"`）——点分名永远不会等于或 startswith 斜分前缀，**该规则永不触发**。已实证复现（0 hits）。当前代码恰好合规，但任何未来向上的 import（如 core 误引 ui）都会静默通过 CI。修复：把值改为点分即可（一行）。
- **[ARCH-2 · 中] 引擎契约偏离**：`asr/engines/sensevoice_onnx.py:24` 导入 `livetranslate.audio.fbank`；`asr/engines/funasr.py:29,33` 懒导入兄弟引擎。CLAUDE.md 声称引擎"只能依赖 protocol/i18n/paths/modeling/vendor"——代码已超出该集合。测试对引擎只做 4 项 denylist（PyQt6/ui/translator/pipeline），非声称的 whitelist。fbank 为纯 numpy，实际良性，但声称与代码不符。
- **[ARCH-3 · 中] AST 扫描盲区**：相对导入（`from . import x` → `node.module is None`）与动态导入（importlib）完全不可见；`freeze_support()` 位置无守护（CLAUDE.md §17 记录的冻结版 worker 重跑事故无回归测试）；第二包 `livetranslate_server` 不在扫描范围。
- **[ARCH-4 · 信息] E402 声称机制不实**：CLAUDE.md §17 说"两处带 noqa"——src 中**没有**任何内联 `# noqa: E402`；豁免实为 `pyproject.toml:145-147` 的 `per-file-ignores`（文件集合恰好吻合），且非"测试守护"而是 ruff 配置守护。

### 1.3 结论
分层设计优秀、Qt 纪律执行彻底；但"依赖方向不能静默腐烂"的承诺目前只对绝对导入成立，且 1 条核心规则实际是摆设。

---

## 2. core/ + modeling/ 质量（26 项发现）

### HIGH
- **[CORE-1] ModelScope 缓存完整性缺口**（`modeling/cache.py:259-263`）：`is_asr_cached` 的 funasr 分支只做 `.exists()` 判断，无完整性校验（HF/whisper 分支都有 ≥50MB/`_dir_complete`）；一次中断下载的**空目录会被判定为已缓存** → 跳过下载 → worker 运行期加载失败。
- **[CORE-2] 队列楔死**（`core/pipeline.py:734,264`）：`_drain_interim_duplicates` 与 `stop()` 用**阻塞式 `put`**，而 `_enqueue_asr` 的 drop-oldest 使队列可**持续保持满**；捕获线程在放回/哨兵写入间隙填满队列时，ASR 线程（进而主线程 stop）可永久阻塞、无可恢复路径。
- **[CORE-3] 诊断包路径脱敏失效**（`core/diagnostics.py:23`）：`_WIN_PATH_RE` 只匹配 `X:\Users\...`；开发默认数据根（仓库根 `D:\biancheng\...`）路径**不折叠**，与"路径折叠"承诺不符。
- **[CORE-4] 代理凭据可进日志与诊断包**（`modeling/manager.py:54` 原文记录代理 URL + `diagnostics.py:22` 掩码只认 `sk-`/`Bearer`）：内嵌 `user:pass@` 的代理 URL 会原样出现在日志与 zip。
- **[CORE-9] 对比度质量门不存在**（`core/theme.py` 全文 + `tests/core/test_theme.py`）：CLAUDE.md §14 声称"对比度校验 ≥7:1，不达标 ≥2px 描边补偿"——**src 与 tests 全仓 grep 零命中**（contrast/luminance/描边/stroke），三方独立确认 + 人工亲验。14 套预设可静默出现低对比度配色。

### MEDIUM（节选）
- **[CORE-5]** `settings.py:28` `cast` 对**合法但非对象**的 JSON（`[]`/`"x"`）不设防 → `.get()` AttributeError → 启动崩溃；"损坏回退默认"只覆盖语法损坏。
- **[CORE-6]** `translator.py:348,413` 裸 `except Exception` 对**任何**失败（含 401/429）重发请求 → 失败请求翻倍、对限流端点火上浇油、原异常被吞无日志。
- **[CORE-7]** `Translator._history`/`_total_prompt_tokens` 被 8 线程池无锁 `+=`/切片 → 丢上下文条目与计数。
- **[CORE-8]** `translator.py:296` `json_response` 发 `json_schema strict`，DeepSeek 等只支持 `json_object` → 开启即 400；README 文案写 json_object，代码/文档不一致。
- **[CORE-10]** `pipeline.py:272` `stop()` 主线程阻塞 transcribe（worker 挂起时 UI 冻结最长 60s）。
- **[CORE-11]** ASR 线程调用 `panel.get_settings()`（Qt 对象，当前只读 dict 良性，触碰控件即成真 bug）。

### 验证通过
Ed25519 验签→结构校验→semver→流式下载→sha256 链路完整；`errors.py` 分类（401/429/Proxy/Timeout/ConnRefused）正确；core/ 全严格类型标注；overlay 跨线程全走信号；`getdefaultlocale` 弃用债确认仍在（如实标注）。

---

## 3. audio/ + asr/（17 项声称验证 + 18 项发现）

### 声称验证（全量）
CLAUDE.md 关于 macOS 缺口的所有技术细节**均为真**（`coreaudio.py:108` open_capture NotImplementedError、`:155` tap_available=False、miniaudio 未入 pyproject、`:160-165` SCK "Phase 3 spike" 消息）；worker 唯一加载引擎、3 次重启上限、60s 超时、5s ping、2048MB 回收、8 引擎注册表、vendor 排除——**全部与代码吻合**。

### 重大发现
- **[AUD-1 · 高·文档低估] macOS 应用无法启动，不只是"采集未接线"**：`coreaudio.py:74` `_MiniaudioAdapter.__init__` **无条件 `import miniaudio`**（非依赖）→ `audio/registry.py:24-27` darwin 构造 `CoreAudioBackend()` → `app.py:157` **无 try/except**。任何 macOS 启动都在 UI 出现前抛 `ModuleNotFoundError`。已亲验链路。G3 清单连"采集骨架验收"都无法开展——先让 import 变懒加载/守卫。
- **[AUD-2 · 中] WASAPI PyAudio 实例泄漏**（`wasapi.py:148` start 无条件新建、`stop()` :182-192 不 terminate；仅 `_restart_stream` terminate）——每次"重新开始采集"泄漏一个原生 PortAudio 上下文。
- **[AUD-3 · 中] PipeWire 采集静默永久死亡**（`pipewire.py:200-207`）：parec 退出后 `_read_loop` 直接 return，无重启（对比 wasapi 有 read-error 重启）；`read_chunk` 永远返回 None——违反"禁止静默失败"。
- **[AUD-4 · 中] PipeWire"代码完整"夸大**（`pipewire.py:223-224`）：`switch_mic` 只存 id，`read_chunk` 恒 `mic_rms=None`，**Linux 上 mic 混音/自动静音整体缺失**且无降级提示。
- **[ASR-1 · 中] 3/8 引擎无 worker factory**（`registry.py:54-77` vs `worker.py:100-105`）：whisper-cpp 标 tier "recommended" 却无 factory，选中即 ConfigError；availability 探针掩盖为"缺 extras"。
- **[ASR-3 · 中] 远程 ASR 服务器无认证无上限绑 0.0.0.0**（`livetranslate_server/__main__.py:127`，详见安全 §6-5）。

### 低危（节选）
队列满丢策略后端间不一致（WASAPI/coreaudio 丢最旧、pipewire 丢最新）；`resample.py` 线性插值无抗混叠（44.1/48k→16k 折叠 8-24kHz）；`scorer.py:126` 截断 >512 样本块；`test_vad_onnx_scorer.py` 无 skipif 守卫（声称的 engine 自跳过不成立）。

---

## 4. ui/ + platform/（20 项发现 + 6 项声称验证）

### 声称验证
| 声称 | 结果 |
|---|---|
| Wayland 热键后端返回 Unavailable + 降级 UI | ✅（registry.py:32-39 → unavailable 后端 → platform_notes → 常规页提示） |
| reduce_motion 双向应用 | ✅（general_tab 读 OS 偏好 → collect → app.py → overlay/subwin；各动画点均检查标志） |
| 跨线程 UI 更新全走 Qt 信号 | ✅（ui/hotkeys.py:72-79 invokeMethod QueuedConnection；overlay/subtitle 公共 API 全信号封装） |
| 默认热键 Ctrl+Alt+P/H/S/C + 冲突回退 | ✅（ui/hotkeys.py:22-27 + app_shell 回退 last-good + 回写面板） |
| 主题 token 三处一致 | ❌ **不成立**：仅 panel `_chrome.py` 一致；overlay 混合 token + VS Code 调色板；DEFAULT_STYLE 用 #000/#ccc/#fff |
| 180ms 进场/120ms 退场动画 | ⚠️ 部分：动画均尊重 reduce_motion ✅，但**无任何 180/120ms**——实际为紧凑 200ms / 空态淡出 300ms / 字幕高度 150ms / 文字动画默认 300ms |

### 高/中危发现
- **[UI-1] wizard.py:157-187**：连接测试在主线程同步网络调用（timeout=8s）→ 点"测试连接"UI 冻结 8 秒（仓库其余下载/更新均已是线程模式）。
- **[UI-2] dependency_dialog.py:85**：`app_version="0.2.0"` 硬编码 → 版本漂移（与 about_tab/发布版本脱钩）。
- **[UI-3] panel.py:106,108**：无设置回退默认 `asr_device="cuda"`——无 N 卡机器默认设备无效（recommend_engine 未被用于回退）。
- **[UI-4/5/6] 主题一致性**：overlay 硬编码 #6cf/#8b8/#db8/#2a2a3a 等 + 5 处硬编码深色日志视图（log_window/dialogs×3/benchmark_tab）在 light 主题下保持深色；DEFAULT_STYLE 与 token 不符。
- **[UI-7] overlay.py:1024-1026**：`_ct_timer` 50ms 轮询 click-through（含 Win32 SetWindowLongW 每 tick），未启用也常驻。
- **[UI-9] x11.py:200-206**：XGrabKey `grab_window` 传 `c_ulong()=0` 而非 `XDefaultRootWindow`——可能 BadWindow（默认错误处理器终止进程），**g4 真机验收须专项验证**。
- **[UI-10] Wayland 检测双标准**：热键用 `WAYLAND_DISPLAY`、位置持久化用 `XDG_SESSION_TYPE` → XWayland 会话行为不一致。

### 记功
内存管理良好（overlay 50 消息上限、LogWindow 2000 块上限）；i18n 纪律优秀（全 UI 仅 1 处字面量按钮 `subtitle_settings.py:263`；抽查 19 键 zh/en 双文件齐全）；线程模型干净。

---

## 5. 测试质量

### 结构（实测）
62 文件 / 483 测试函数（core 154 / ui 95 / asr 67 / audio 58 / modeling 65 / platform 17 / 根 27）；pytest 收集 **555 passed**。

### 守卫测试审计
- **test_architecture.py**（11 条）：绝对导入场景覆盖面完整有效；盲区 = 相对/动态导入、freeze_support、server 包（§1.2）。
- **test_requirements.py**（11 条）：全部关键 pin 有守卫（torch-free base、torch/torchaudio 2.11.0 成对、pyaudiowpatch win32 标记、openai/PyQt6/pysbd/numpy、server workspace）；弱点 = 文本子串匹配，折行即可绕过。
- **test_i18n.py**：扁平键集奇偶 + 28 条 §3.6 文案（yaml 确为扁平，校验完整）；不查占位符/空值。
- **test_theme.py**：**无对比度校验**（§2-CORE-9，虚假声称）。

### P0 零/弱覆盖（最危险）
| 模块 | 风险 |
|---|---|
| `audio/backends/wasapi.py`（517 行，零测试） | 主平台唯一采集后端，仅"本机实测"兜底 |
| `asr/client.py` ASRClient（240 行，**从未被实例化**） | spawn/Pipe/60s 超时/杀进程重启——liveness 骨架无进程级验证 |
| `core/pipeline.py` 运行时循环 | 设备断连、静音冲刷、翻译池异常、worker 崩溃入队中——实时性关键路径无测试 |
| `updater/swap.py` `_restart`/`main`/首次移动失败回滚 | 便携版更新换血关键路径只测了第二次 os.replace 失败 |
| 主题对比度守卫 | 缺失（§2） |

### P1
transcript_writer（转录落盘零测试）、vad/processor facade、overlay 主体（1388 行仅 2 路径）、settings 损坏 canonical 回退、controller 3 次重启上限/RSS 回收、remote.py、app.py（1003 行仅 1 函数）、**livetranslate_server 全包零测试**。

### 引擎标记测试
仅 2 个文件：`test_fbank_parity.py`（importorskip torch，base 环境静默跳过，仅 Windows CI 跑）与 `test_sensevoice_onnx_parity.py`（需本地导出模型，**永不进 CI**，纯人工门）。

---

## 6. 安全审查（PASS WITH FINDINGS，14 项）

**总体**：更新链与 worker IPC 实现正确，无远程可利用高危。发现集中在隐私/供应链/本地原语。

### MEDIUM（6 项）
- **[SEC-1] 日志含全部语音内容 + 诊断包脱敏失效**：`pipeline.py:353,528,764,840` 把每次 ASR/翻译文本写 INFO 日志；`diagnostics.py:107-111` 打包最近 3 个日志仅做 `sk-`/Bearer 掩码——**README"默认剔除字幕内容"的隐私承诺对日志不成立**。
- **[SEC-2] API key 明文存储**：`settings.py:34-42` 无加密（未用 DPAPI/Keychain）、POSIX 默认 0644、固定 `.tmp` 名。
- **[SEC-3] 模型下载路径穿越**：`hub_downloader.py:250` `dest = dest_root / entry.path`，远程树路径**零验证** → 恶意/被攻破的模型仓库可任意文件写。
- **[SEC-4] 模型代码远程执行信任链**：`trust_remote_code=True`（funasr_nano.py:55 / sensevoice.py:50 / vendor:745）+ silero `trust_repo=True` 于**可变 master**（manager.py:210）+ relaxed-SSL 回退（:221-245）→ 上游仓库被攻破 = worker 内 RCE。
- **[SEC-5] 远程 ASR 服务器**：默认 `0.0.0.0` + 无认证 + 无 body 上限 → LAN 任意音频注入 / GPU DoS / 明文语音。
- **[SEC-6] sidecar 更新器信任所有参数**：`swap.py:84-105` 无 token、无路径约束、swap 时无完整性复核 + 验证与换血间 TOCTOU → 任意本地进程可换目录并自动重启任意 exe。

### LOW / INFO（节选）
ZIP-slip `extractall`（有签名缓解，纵深防御）；设置导出明文 key + 导入可注入 remote_asr_url（钓鱼面）；单实例互斥体可预测 → 本地 DoS 阻断启动；脱敏缺口（proxy `user:pass@`、非 sk- key 不掩、保留前 4 字符）；`funasr_nano.py:78` `tempfile.mktemp`（CWE-377）；remote 客户端默认明文 http；依赖宽松 pin 无 dependabot；gitleaks 无 `.gitleaks.toml` 自定义规则。

### 验证通过（无需动作）
Ed25519 更新链正确（公钥随包 pin、先验签后解析、流式 sha256、https 强制、Ed25519 天然恒定时间）；worker IPC 无 pickle-untrusted、类型校验、msg-id 检查；uv_runner 白名单无 shell；spec 只含公钥、私钥 gitignored、git 历史无密钥泄露；API key 输入密码掩码；设置写入原子。

**优先级建议**：SEC-1 → SEC-3 → SEC-4 → SEC-2 → SEC-5 → SEC-6（隐私与供应链优先，均为单函数可修）。

---

## 7. 打包 / CI / 发布（15 项声称验证 + 7 项问题）

### 声称验证（全部属实，含实测）
- **体积基线 ✅ 实测**：`dist/LiveTranslate-0.1.0-setup.exe` = **84.00 MB**、便携 zip = **127.60 MB**（CLAUDE.md 84/128 准确）。
- **installer.iss UTF-8 BOM ✅ 字节实测**（`EF BB BF`）；`[Code]` 用 `//` 注释（:88 显式说明）；两级组件显式父组件（:58-63）。
- **tools\uv.exe + tools\python 四处一致 ✅**（package_windows.ps1 / installer.iss / build_portable.py / release.yml），uv pin 双处同为 0.12.5。
- **UV_CACHE_DIR 仅冻结态注入 ✅**（uv_runner.py:163 `if not getattr(sys, "frozen", False): return None`）。
- **P2 web installer 为 stub ✅**（BITS + 修复检测存在，全仓无 CI 引用）；**C4 更新器回归未做 ✅**；**四份验收清单记录节全空 ✅**；**ci.yml macOS/Linux 只做 lockfile+lint ✅**（sync+pytest `if: windows-latest` 门控）；**release-please 驱动版本 PR ✅**。
- **Ed25519 私钥安全 ✅**：公钥 64 hex 随包、私钥 gitignored、`latest.json.sig` **live 验签通过**。

### 发布链问题
- **[REL-1 · 高] 首个 v* tag 发布必挂**（亲验）：`release.yml:33` `VERSION=github.ref_name`（如 `v0.1.0`）→ Windows 侧剥 v（:79/:86）但 `package_macos.sh:20`/`package_linux.sh:41` **不剥** → 产物 `LiveTranslate-v0.1.0-macos.dmg` vs `build_latest_json`（:132）期望无 v → 文件缺失 → update-manifest 作业失败。workflow_dispatch 时 VERSION=分支名，产物版本号变垃圾。**修复：两个 shell 脚本加 `${VERSION#v}`（与 Windows 对齐），并限制 tag 格式。**
- **[REL-2 · 中] Release 附带多 GB 无引用产物**：`release.yml:107` 上传 `dist/*.zip` 含 preload zips（各数 GB），latest.json 从不引用；`dist/*.exe` 附带 update_sidecar.exe（7.2MB）。
- **[REL-3 · 中] README.md:32 把 web installer 写成 Release 页默认推荐**，但无 CI 构建——超前承诺。
- **[REL-4 · 低] `重做执行计划.md:22,962` 陈旧路径**（`docs/g6-用户试跑清单.md` 已迁至 `docs/checklists/`）；`:21,948` 引用不存在的 `docs/benchmarks/`。
- **[REL-5 · 低] §0 执行记录未同步** 2026-08-18 的 UI 里程碑提交（c3c2022 托盘菜单重构等），违反自定纪律。
- **[REL-6 · 信息] CI choco 与本机 winget 工具链分叉**。

---

## 8. 文档一致性偏差汇总（CLAUDE.md 声称 vs 实证）

| # | 声称 | 实际 | 处置建议 |
|---|---|---|---|
| D1 | "对比度校验 ≥7:1，不达标 ≥2px 描边补偿" | **不存在**（src+tests 零命中） | 补实现+测试，或删声称 |
| D2 | "macOS 采集接线未完成" | **应用启动即崩**（更严重） | 升级描述 + 修 coreaudio import |
| D3 | "Linux pipewire 代码完整" | **mic 混音完全缺失** | 补实现或标注"仅回环完整" |
| D4 | "pytest 约 453 项" | 555 passed | 更新数字 |
| D5 | "E402 两处带 noqa" | 无内联 noqa，实为 per-file-ignores | 改措辞 |
| D6 | "asr/engines 只能依赖 protocol/i18n/paths/modeling/vendor" | sensevoice_onnx 引 audio.fbank、funasr 引兄弟引擎 | 改契约或改代码 |
| D7 | overlay.py 1191 行 / 面板 7 页 | 实际 1388 行；"识别"=VadTab+HotkeysGroup 组合 | 同步文档 |
| D8 | "动效 180ms 进场/120ms 退场" | 无 180/120，实际 200/300/150ms | 同步规格或实现 |
| D9 | "主题 token 三处一致" | 仅 panel 一致；overlay/theme.py 偏离 | 统一令牌体系 |

---

## 9. 跨层汇总：最值得优先处理的 10 项

| 序 | 级别 | 问题 | 位置 | 影响 |
|---|---|---|---|---|
| 1 | 🔴 | tag 发布 v 前缀不匹配 | release.yml:33,132 vs package_macos.sh:20 / package_linux.sh:41 | 首个 v* 发布失败 |
| 2 | 🔴 | macOS 启动即崩（miniaudio 硬导入） | coreaudio.py:74 → registry.py:27 → app.py:157 | macOS 全不可用 |
| 3 | 🔴 | 对比度守卫虚假声称 | theme.py / test_theme.py | 低对比度主题可上架 |
| 4 | 🔴 | 日志含全部语音内容，诊断包脱敏失效 | pipeline.py:353,528,764,840 + diagnostics.py | 隐私承诺失效 |
| 5 | 🟠 | 引擎契约偏离 + 分层守护是死代码 | sensevoice_onnx.py:24 / test_architecture.py:99-104 | 未来依赖腐烂不可察 |
| 6 | 🟠 | 模型下载路径穿越 + trust_remote_code 可变 master | hub_downloader.py:250 / manager.py:210 | 上游仓库被攻破 = 任意写 + RCE |
| 7 | 🟠 | 队列楔死（阻塞 put + drop-oldest 冲突） | pipeline.py:734,264 | 应用可能无法退出 |
| 8 | 🟠 | wasapi/ASRClient/pipeline 循环零测试 | wasapi.py / client.py / pipeline.py | 重构即裸奔 |
| 9 | 🟠 | sidecar 无认证参数 + TOCTOU | swap.py:84-105 | 本地任意换目录+重启 exe |
| 10 | 🟡 | 远程 ASR 服务器无认证绑 0.0.0.0 | server __main__.py:127 | LAN 音频注入/GPU DoS |

---

## 10. 整改路线图建议

**Phase 0（发布阻塞，1-2 天）**：REL-1 v 前缀修复 → 走一次 workflow_dispatch 冒烟发布；AUD-1 macOS 启动崩溃（懒加载 miniaudio + 守卫）；D1 对比度守卫二选一。

**Phase 1（隐私与供应链，1 周）**：SEC-1 诊断包剥离转写行；SEC-3 路径验证；SEC-4 pin 仓库 revision + 强制 sha256；CORE-3 路径折叠扩展；CORE-4 代理凭据掩码。

**Phase 2（运行时健壮性）**：CORE-1 缓存完整性；CORE-2 队列 put 改超时/重试；CORE-6 按错误类型重试；CORE-7 线程锁；UI-1 向导线程化；UI-2 版本注入；UI-3 默认设备走 recommend_engine。

**Phase 3（测试补血）**：wasapi 假设备注入测试、ASRClient spawn/超时进程级测试、pipeline 采集循环场景测试、sidecar 首步失败回滚、settings 损坏 canonical 回退。

**Phase 4（文档同步）**：§8 全部 D1-D9；`重做执行计划.md` 陈旧路径与 §0 执行记录。

---

## 11. 附录：审查证据记录

- **质量门**：`ruff check .` 全过 / `ruff format --check .` 215 文件 / `mypy src` 110 文件 0 issue / `pytest tests/` 555 passed + 1 弃用警告（i18n.py:17）。
- **实测**：installer.iss 首 3 字节 `EF BB BF`；`sign_release.py verify latest.json latest.json.sig` → OK；dist 产物 84.00MB / 127.60MB；grep 全仓 contrast/luminance/描边/stroke → 零命中；grep `sk-` 仅测试夹具 `sk-test`。
- **亲验**：release.yml:33→79/86/132 与 package_macos.sh:20 的 v 前缀链；coreaudio.py:74→registry.py:24-27→app.py:157 启动崩溃链；git 历史无密钥泄露、工作区干净、分支 rewrite。
- **方法说明**：6 路 explore 子系统审查 + 1 路 deep 安全审查（security-research skill 流程）+ 质量门实跑 + 最高严重度发现人工复核；全部只读，未修改任何文件；本报告为唯一交付物。
