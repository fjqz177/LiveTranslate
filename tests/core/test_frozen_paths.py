"""Frozen-build path semantics (SelfServe P0-A4): data never leaves the app.

paths.py computes its constants at import time, so each test reloads the
module under the monkeypatched runtime state.
"""

from __future__ import annotations

import importlib
import sys

import livetranslate.core.paths as paths


def _reload_as_frozen(monkeypatch, exe: str) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", exe)
    monkeypatch.delenv("LIVETRANSLATE_PORTABLE_DIR", raising=False)
    monkeypatch.delenv("LIVETRANSLATE_PORTABLE", raising=False)
    importlib.reload(paths)


def test_frozen_data_root_is_install_tree_data(monkeypatch):
    _reload_as_frozen(monkeypatch, r"C:\fake\install\app\LiveTranslate.exe")

    assert str(paths.DATA_ROOT) == r"C:\fake\install\data"
    assert str(paths.SETTINGS_FILE) == r"C:\fake\install\data\settings.json"
    assert str(paths.LOG_DIR) == r"C:\fake\install\data\logs"
    assert str(paths.models_dir()) == r"C:\fake\install\data\models"
    assert str(paths.transcripts_dir()) == r"C:\fake\install\data\transcripts"
    assert paths.is_portable() is True


def test_frozen_explicit_override_wins(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", r"C:\fake\install\app\LiveTranslate.exe")
    monkeypatch.setenv("LIVETRANSLATE_PORTABLE_DIR", str(tmp_path / "smoke"))
    monkeypatch.delenv("LIVETRANSLATE_PORTABLE", raising=False)
    importlib.reload(paths)

    assert tmp_path / "smoke" == paths.DATA_ROOT
    assert tmp_path / "smoke" / "settings.json" == paths.SETTINGS_FILE


def test_dev_portable_env_keeps_repo_root(monkeypatch):
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    monkeypatch.setenv("LIVETRANSLATE_PORTABLE", "1")
    monkeypatch.delenv("LIVETRANSLATE_PORTABLE_DIR", raising=False)
    importlib.reload(paths)

    assert paths.DATA_ROOT == paths.PROJECT_ROOT
    assert paths.is_portable() is True


def test_dev_without_env_uses_platform_dirs(monkeypatch):
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    monkeypatch.delenv("LIVETRANSLATE_PORTABLE", raising=False)
    monkeypatch.delenv("LIVETRANSLATE_PORTABLE_DIR", raising=False)
    importlib.reload(paths)

    assert paths.DATA_ROOT is None
    assert paths.is_portable() is False
    assert "LiveTranslate" in str(paths.CONFIG_DIR)
