"""Portable sidecar swap tests (plan §4.9 便携版 bridge) + SEC-6 argument
contract (protocol/token/layout/checksum)."""

import argparse
import hashlib
import json
from pathlib import Path

import pytest

from livetranslate.updater import swap as swap_module
from livetranslate.updater.swap import (
    SidecarError,
    swap_dirs,
    verify_checksums,
    wait_for_pid,
    write_checksums,
)


def test_swap_replaces_and_cleans(tmp_path):
    a = tmp_path / "A"
    b = tmp_path / "B"
    a.mkdir()
    b.mkdir()
    (a / "old.txt").write_text("old")
    (b / "new.txt").write_text("new")
    swap_dirs(a, b)
    assert (a / "new.txt").read_text() == "new"
    assert not b.exists()
    assert not (tmp_path / "A.old").exists()


def test_swap_rolls_back_on_failure(tmp_path, monkeypatch):
    a = tmp_path / "A"
    b = tmp_path / "B"
    a.mkdir()
    b.mkdir()
    (a / "old.txt").write_text("old")

    real_replace = swap_module.os.replace

    def broken(src, dst):
        if Path(src).name == "B":  # the second move fails
            raise OSError("boom")
        return real_replace(src, dst)

    monkeypatch.setattr(swap_module.os, "replace", broken)
    with pytest.raises(OSError):
        swap_dirs(a, b)
    assert (a / "old.txt").exists()  # rolled back
    assert b.exists()


def test_swap_rolls_back_on_first_step_failure(tmp_path, monkeypatch):
    """The review flagged only the second os.replace failure as tested —
    the first move failing must also leave the layout intact."""
    a = tmp_path / "A"
    b = tmp_path / "B"
    a.mkdir()
    b.mkdir()
    (a / "old.txt").write_text("old")

    real_replace = swap_module.os.replace

    def broken(src, dst):
        if Path(src).name == "A":  # the first move fails
            raise OSError("boom")
        return real_replace(src, dst)

    monkeypatch.setattr(swap_module.os, "replace", broken)
    with pytest.raises(OSError):
        swap_dirs(a, b)
    assert (a / "old.txt").exists()  # untouched
    assert b.exists()  # staging untouched
    assert not (tmp_path / "A.old").exists()


def test_wait_for_pid_none_returns_immediately():
    wait_for_pid(None)


def test_wait_for_pid_times_out(monkeypatch):
    monkeypatch.setattr("livetranslate.updater.swap._pid_alive", lambda pid: True)
    with pytest.raises(TimeoutError):
        wait_for_pid(1234, timeout=0.3)


# --- SEC-6: invocation contract --------------------------------------------


def _make_args(**overrides):
    base = {
        "protocol": "2",
        "token": "a" * 32,
        "app_dir": str(Path("C:/lt/app")),
        "new_dir": str(Path("C:/lt/.update-1.2.0/app")),
        "wait_pid": None,
        "restart": None,
        "checksums": None,
    }
    base.update(overrides)
    return argparse.Namespace(**base)


def _patch_layout(monkeypatch, tmp_path):
    """Simulate the sidecar living at <root>/tools/update_sidecar.exe."""
    root = tmp_path / "lt"
    tools = root / "tools"
    tools.mkdir(parents=True)
    app = root / "app"
    app.mkdir()
    (app / "LiveTranslate.exe").write_text("MZ")
    staging = root / ".update-1.2.0" / "app"
    staging.mkdir(parents=True)
    (staging / "LiveTranslate.exe").write_text("MZ-NEW")
    monkeypatch.setattr(swap_module.sys, "executable", str(tools / "update_sidecar.exe"))
    return root, app, staging


def _validate(args):
    return swap_module._validate_invocation(args)


def test_invocation_rejects_unknown_protocol(monkeypatch, tmp_path):
    _root, _app, _staging = _patch_layout(monkeypatch, tmp_path)
    with pytest.raises(SidecarError, match="protocol"):
        _validate(_make_args(protocol="1"))


def test_invocation_rejects_missing_or_malformed_token(monkeypatch, tmp_path):
    _root, _app, _staging = _patch_layout(monkeypatch, tmp_path)
    for bad in (None, "", "x" * 31, "Z" * 32, "a" * 33):
        with pytest.raises(SidecarError, match="token"):
            _validate(_make_args(token=bad))


def test_invocation_rejects_foreign_app_dir(monkeypatch, tmp_path):
    root, _app, staging = _patch_layout(monkeypatch, tmp_path)
    with pytest.raises(SidecarError, match="app-dir"):
        _validate(_make_args(app_dir=str(root / "elsewhere"), new_dir=str(staging)))


def test_invocation_rejects_non_staging_new_dir(monkeypatch, tmp_path):
    root, app, _staging = _patch_layout(monkeypatch, tmp_path)
    with pytest.raises(SidecarError, match="staging"):
        _validate(_make_args(app_dir=str(app), new_dir=str(root / "not-staging" / "app")))


def test_invocation_rejects_foreign_restart(monkeypatch, tmp_path):
    _root, app, staging = _patch_layout(monkeypatch, tmp_path)
    with pytest.raises(SidecarError, match="restart"):
        _validate(_make_args(app_dir=str(app), new_dir=str(staging), restart=str(app / "evil.exe")))


def test_invocation_accepts_legit_layout(monkeypatch, tmp_path):
    _root, app, staging = _patch_layout(monkeypatch, tmp_path)
    resolved_app, resolved_new = _validate(
        _make_args(
            app_dir=str(app),
            new_dir=str(staging),
            restart=str(app / "LiveTranslate.exe"),
        )
    )
    assert resolved_app == app.resolve()
    assert resolved_new == staging.resolve()


# --- SEC-6: checksum verification ------------------------------------------


def test_write_and_verify_checksums_roundtrip(tmp_path):
    stage = tmp_path / "payload"
    (stage / "sub").mkdir(parents=True)
    (stage / "LiveTranslate.exe").write_bytes(b"MZ-NEW")
    (stage / "sub" / "x.dll").write_bytes(b"dll")
    manifest = tmp_path / "checksums.json"
    write_checksums(stage, manifest)
    verify_checksums(stage, json.loads(manifest.read_text(encoding="utf-8")))


def test_verify_checksums_detects_tampering(tmp_path):
    stage = tmp_path / "payload"
    stage.mkdir()
    (stage / "LiveTranslate.exe").write_bytes(b"MZ-NEW")
    manifest = tmp_path / "checksums.json"
    write_checksums(stage, manifest)
    (stage / "LiveTranslate.exe").write_bytes(b"MZ-TAMPERED")
    with pytest.raises(SidecarError, match="mismatch"):
        verify_checksums(stage, json.loads(manifest.read_text(encoding="utf-8")))


def test_verify_checksums_rejects_missing_file(tmp_path):
    stage = tmp_path / "payload"
    stage.mkdir()
    (stage / "a.bin").write_bytes(b"x")
    manifest = {
        "a.bin": hashlib.sha256(b"x").hexdigest(),
        "gone.bin": hashlib.sha256(b"y").hexdigest(),
    }
    with pytest.raises(SidecarError, match="missing"):
        verify_checksums(stage, manifest)


def test_verify_checksums_rejects_escaping_entry(tmp_path):
    stage = tmp_path / "payload"
    stage.mkdir()
    (stage / "a.bin").write_bytes(b"x")
    manifest = {"../escape.bin": hashlib.sha256(b"y").hexdigest()}
    with pytest.raises(SidecarError, match="escapes"):
        verify_checksums(stage, manifest)
