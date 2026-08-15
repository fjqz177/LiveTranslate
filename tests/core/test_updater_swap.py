"""Portable sidecar swap tests (plan §4.9 便携版 bridge)."""

from pathlib import Path

import pytest

from livetranslate.updater.swap import swap_dirs, wait_for_pid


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

    import livetranslate.updater.swap as swap_mod

    real_replace = swap_mod.os.replace

    def broken(src, dst):
        if Path(src).name == "B":  # the second move fails
            raise OSError("boom")
        return real_replace(src, dst)

    monkeypatch.setattr(swap_mod.os, "replace", broken)
    with pytest.raises(OSError):
        swap_dirs(a, b)
    assert (a / "old.txt").exists()  # rolled back
    assert b.exists()


def test_wait_for_pid_none_returns_immediately():
    wait_for_pid(None)


def test_wait_for_pid_times_out(monkeypatch):
    monkeypatch.setattr("livetranslate.updater.swap._pid_alive", lambda pid: True)
    with pytest.raises(TimeoutError):
        wait_for_pid(1234, timeout=0.3)
