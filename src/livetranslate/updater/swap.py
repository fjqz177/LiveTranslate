"""Portable-channel directory swap (plan §4.9, Windows 便携版 bridge).

Flow: the frozen app downloads + verifies the new onedir into a staging
folder, spawns this module (frozen standalone as update_sidecar.exe), then
exits. The sidecar waits for the app to die, swaps folders and restarts.
Any swap failure rolls back before the restart is attempted.

No Qt, no app imports — it is frozen as a tiny standalone console exe.
"""

from __future__ import annotations

import argparse
import logging
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

log = logging.getLogger("LiveTranslate.Sidecar")

_QUERY_LIMITED_INFORMATION = 0x1000
_DETACHED_PROCESS = 0x00000008


def _pid_alive(pid: int) -> bool:
    if sys.platform == "win32":
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return False
        kernel32.CloseHandle(handle)
        return True
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def wait_for_pid(pid: int | None, timeout: float = 15.0) -> None:
    """Block until the app process exits (files are locked until then)."""
    if pid is None:
        return
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not _pid_alive(pid):
            return
        time.sleep(0.2)
    raise TimeoutError(f"process {pid} did not exit within {timeout:.0f}s")


def swap_dirs(app_dir: Path, new_dir: Path) -> None:
    """Atomically-ish replace app_dir with new_dir; roll back on failure.

    Sequence: app_dir -> app_dir.old, new_dir -> app_dir, delete the backup.
    Any OSError restores the original layout before propagating.
    """
    backup = app_dir.with_name(app_dir.name + ".old")
    if backup.exists():
        shutil.rmtree(backup, ignore_errors=True)
    try:
        os.replace(app_dir, backup)
        os.replace(new_dir, app_dir)
    except OSError:
        if not app_dir.exists() and backup.exists():
            os.replace(backup, app_dir)  # rollback
        raise
    shutil.rmtree(backup, ignore_errors=True)


def _restart(exe: str) -> None:
    cwd = str(Path(exe).resolve().parent)
    if sys.platform == "win32":
        subprocess.Popen([exe], cwd=cwd, close_fds=True, creationflags=_DETACHED_PROCESS)
    else:
        subprocess.Popen([exe], cwd=cwd, close_fds=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="portable update sidecar")
    parser.add_argument("--app-dir", required=True, help="current install folder")
    parser.add_argument("--new-dir", required=True, help="staged replacement folder")
    parser.add_argument("--wait-pid", type=int, default=None)
    parser.add_argument("--restart", default=None, help="exe to launch after the swap")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    try:
        wait_for_pid(args.wait_pid)
        swap_dirs(Path(args.app_dir), Path(args.new_dir))
        log.info("swap complete: %s -> %s", args.new_dir, args.app_dir)
    except Exception as e:
        log.error("swap failed: %s", e)
        return 1
    if args.restart:
        _restart(args.restart)
    return 0
