"""Release manifest builder tests (plan §4.9), including a CLI end-to-end
sign/verify roundtrip with the committed release keypair."""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load_module():
    spec = importlib.util.spec_from_file_location(
        "build_latest_json", ROOT / "scripts" / "build_latest_json.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_build_manifest_fills_assets(tmp_path):
    module = _load_module()
    exe = tmp_path / "a.exe"
    exe.write_bytes(b"MZ")
    zipfile = tmp_path / "b.zip"
    zipfile.write_bytes(b"PK")
    manifest = module.build_manifest(
        "1.2.0",
        "stable",
        "https://example.com/dl",
        [(exe, "win32"), (zipfile, "win32-portable")],
        notes="n",
        min_version="0.9.0",
    )
    assert manifest["assets"]["win32"]["url"] == "https://example.com/dl/a.exe"
    assert manifest["assets"]["win32"]["size"] == 2
    assert len(manifest["assets"]["win32"]["sha256"]) == 64
    assert manifest["assets"]["win32-portable"]["url"].endswith("b.zip")
    assert manifest["min_version"] == "0.9.0"


def test_cli_end_to_end_sign_verify(tmp_path):
    """build_latest_json -> sign_release -> verify (committed public key)."""
    exe = tmp_path / "LiveTranslate-9.9.9-setup.exe"
    exe.write_bytes(b"MZ" * 100)
    out = tmp_path / "latest.json"
    subprocess.run(
        [
            "uv",
            "run",
            "python",
            str(ROOT / "scripts" / "build_latest_json.py"),
            "--version",
            "9.9.9",
            "--channel",
            "stable",
            "--base-url",
            "https://example.com/releases/download/v9.9.9",
            "--artifact",
            f"{exe}:win32",
            "--out",
            str(out),
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    manifest = json.loads(out.read_text(encoding="utf-8"))
    assert manifest["version"] == "9.9.9"
    assert manifest["assets"]["win32"]["url"].endswith("LiveTranslate-9.9.9-setup.exe")

    subprocess.run(
        ["uv", "run", "python", str(ROOT / "scripts" / "sign_release.py"), "sign", str(out)],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    verified = subprocess.run(
        [
            "uv",
            "run",
            "python",
            str(ROOT / "scripts" / "sign_release.py"),
            "verify",
            str(out),
            f"{out}.sig",
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    assert "signature OK" in verified.stdout
