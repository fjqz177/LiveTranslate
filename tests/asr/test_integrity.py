"""Integrity gate tests (SelfServe P1-B6): fast check logic only.

The variant probe and model-missing callbacks are injected, so no venvs or
model files are needed here.
"""

from __future__ import annotations

import livetranslate.asr.integrity as integrity
import livetranslate.core.engine_runtime as er
import livetranslate.core.paths as paths


def test_venv_backed_engine_with_variant_passes(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "DATA_ROOT", tmp_path / "data")
    report = integrity.check("whisper", missing_models_fn=lambda: (), variant_probe=lambda: "cu126")
    assert report.ok is True
    assert report.problems == []


def test_venv_backed_engine_without_variant_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "DATA_ROOT", tmp_path / "data")
    report = integrity.check("funasr", missing_models_fn=lambda: (), variant_probe=lambda: None)
    assert report.ok is False
    assert report.missing_variant is True
    assert "funasr" in report.detail


def test_base_native_engine_skips_variant_check(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "DATA_ROOT", tmp_path / "data")
    report = integrity.check(
        "sensevoice-onnx",
        missing_models_fn=lambda: (),
        variant_probe=lambda: None,
    )
    assert report.ok is True


def test_missing_models_fail(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "DATA_ROOT", tmp_path / "data")
    report = integrity.check(
        "whisper",
        missing_models_fn=lambda: ("SenseVoiceSmall (1.0 GB)",),
        variant_probe=lambda: "cpu",
    )
    assert report.ok is False
    assert report.missing_models == ("SenseVoiceSmall (1.0 GB)",)
    assert report.problems == ["SenseVoiceSmall (1.0 GB)"]


def test_default_probe_uses_engine_runtime(tmp_path, monkeypatch):
    """The default variant_probe reads the real engine area."""
    root = tmp_path / "data"
    monkeypatch.setattr(paths, "DATA_ROOT", root)
    root.mkdir()
    staging = er.begin_install("cpu", "0.2.0")
    (staging / ".venv").mkdir(parents=True)
    er.complete_install("cpu")
    report = integrity.check("whisper", missing_models_fn=lambda: ())
    assert report.ok is True
