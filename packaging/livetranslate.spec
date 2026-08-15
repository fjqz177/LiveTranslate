# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller onedir spec (plan §4.9, ADR-004).

onefile is forbidden: the ASR worker runs via multiprocessing, which needs
real files on disk. Engine extras (funasr / faster-whisper / torch) are NOT
bundled — they ship as engine packs per ADR-006, and the app degrades
gracefully when they are absent. The GUI never imports engine backends.

Build:  uv run pyinstaller packaging/livetranslate.spec --noconfirm
Output: dist/LiveTranslate/
"""

from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_data_files

# Spec-relative paths resolve against packaging/; anchor to the repo root.
ROOT = Path(SPECPATH).resolve().parent

datas = [
    (str(ROOT / "config.yaml"), "."),
    (str(ROOT / "assets" / "icons"), "assets/icons"),
    (str(ROOT / "packaging" / "update_public.key"), "packaging"),
    (str(ROOT / "i18n" / "zh.yaml"), "i18n"),
    (str(ROOT / "i18n" / "en.yaml"), "i18n"),
    (str(ROOT / "i18n" / "CHANGELOG_zh.md"), "i18n"),
    (str(ROOT / "i18n" / "CHANGELOG_en.md"), "i18n"),
]
binaries = []
hiddenimports = []

# onnxruntime ships native DLLs spread around its package — collect them all.
for pkg in ("onnxruntime",):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

# pysbd bundles per-language abbreviation data.
datas += collect_data_files("pysbd")

# Model hubs are runtime-imported for downloads; make the import explicit.
hiddenimports += ["modelscope", "huggingface_hub"]

# Silero VAD ONNX (torch-free runtime): silero-vad is a dev-only package
# (it pulls torch), so bundle its model export instead of the package.
# The scorer resolves _MEIPASS/models/vad/silero_vad.onnx in frozen mode.
import importlib.util as _ilu

_sv_spec = _ilu.find_spec("silero_vad")
if _sv_spec and _sv_spec.submodule_search_locations:
    _sv_onnx = Path(_sv_spec.submodule_search_locations[0]) / "data" / "silero_vad.onnx"
    if _sv_onnx.exists():
        datas.append((str(_sv_onnx), "models/vad"))

a = Analysis(
    [str(ROOT / "src" / "livetranslate" / "__main__.py")],
    pathex=[str(ROOT / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["torch", "torchaudio", "funasr", "faster_whisper", "tkinter"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="LiveTranslate",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(ROOT / "assets" / "icons" / "app.ico"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="LiveTranslate",
)

