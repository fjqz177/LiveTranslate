# -*- mode: python ; coding: utf-8 -*-
"""Standalone sidecar exe (plan §4.9 便携版 sidecar 更新器).

Onefile is fine here: the sidecar never spawns multiprocessing children.
It imports only livetranslate.updater.swap + httpx/cryptography, so the
exe stays small (no Qt, no engines).

Build:  uv run pyinstaller packaging/sidecar.spec --noconfirm
Output: dist/update_sidecar/update_sidecar.exe
"""

from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent

a = Analysis(
    [str(ROOT / "src" / "livetranslate" / "updater" / "__main__.py")],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=[],
    hiddenimports=[],
    hookspath=[],
    runtime_hooks=[],
    excludes=["PyQt6", "numpy", "onnxruntime", "modelscope", "huggingface_hub", "pysbd", "openai"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="update_sidecar",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
)

