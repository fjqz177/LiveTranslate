"""Runtime-gate decision tests (SelfServe P1-B6): variant requirement logic.

No Qt widgets involved — only the pure gate function from the composition
root (app imports Qt at module level, which pytest-qt's environment
already provides).
"""

from __future__ import annotations

import sys

import livetranslate.app as app


def test_gate_passes_in_dev(monkeypatch):
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    assert app._runtime_gate_variant({"asr_engine": "funasr"}) is None


def test_gate_skips_base_native_engines(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    for engine in ("sensevoice-onnx", "remote-whisper", ""):
        assert app._runtime_gate_variant({"asr_engine": engine}) is None


def test_gate_requires_variant_when_missing(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr("livetranslate.core.engine_runtime.active_variant", lambda: None)
    monkeypatch.setattr("livetranslate.core.systeminfo.detect_variant", lambda: "cu126")
    assert app._runtime_gate_variant({"asr_engine": "whisper"}) == "cu126"


def test_gate_passes_when_variant_installed(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr("livetranslate.core.engine_runtime.active_variant", lambda: "cpu")
    assert app._runtime_gate_variant({"asr_engine": "funasr"}) is None


def test_gate_respects_user_variant_preference(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr("livetranslate.core.engine_runtime.active_variant", lambda: None)
    assert (
        app._runtime_gate_variant({"asr_engine": "funasr", "engine_runtime": {"variant": "cpu"}})
        == "cpu"
    )
