"""Linux SystemIntegration: open/autostart/single-instance/accelerator.

XDG autostart via ~/.config/autostart (freedesktop spec); single instance
via an O_EXCL lock file with dead-pid takeover (no Qt dependency).
"""

from __future__ import annotations

import contextlib
import os
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from livetranslate.core.systeminfo import detect_accelerator

if TYPE_CHECKING:
    from livetranslate.platform.system import AcceleratorInfo

_AUTOSTART_DIR = Path.home() / '.config' / 'autostart'
_AUTOSTART_FILE = _AUTOSTART_DIR / 'livetranslate.desktop'


def _launch_command() -> str:
    if getattr(sys, "frozen", False):
        return f"{sys.executable}"
    return f"{sys.executable} -m livetranslate"


def _pid_alive(pid: int) -> bool:
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.kill(pid, 0)
        return True
    return False


class LinuxSystemIntegration:
    """Linux implementation of the SystemIntegration protocol."""

    name = "linux"

    def __init__(self, lock_path: Path) -> None:
        self._lock_path = lock_path

    # -- files ---------------------------------------------------------------

    def open_path(self, path: Path) -> None:
        subprocess.Popen(  # fixed argv, no shell
            ["xdg-open", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )

    # -- autostart -----------------------------------------------------------

    def set_autostart(self, enabled: bool) -> None:
        if enabled:
            _AUTOSTART_DIR.mkdir(parents=True, exist_ok=True)
            content = "[Desktop Entry]\n" "Type=Application\n"
            content += "Name=LiveTranslate\n"
            content += f"Exec={_launch_command()}\n"
            content += "X-GNOME-Autostart-enabled=true\n"
            _AUTOSTART_FILE.write_text(content, encoding='utf-8')
        else:
            with contextlib.suppress(FileNotFoundError):
                _AUTOSTART_FILE.unlink()

    def autostart_enabled(self) -> bool:
        return _AUTOSTART_FILE.exists()

    # -- single instance ------------------------------------------------------

    def try_acquire_single_instance(self, key: str) -> bool:
        self._lock_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(self._lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            return True
        except FileExistsError:
            try:
                stale_pid = int(self._lock_path.read_text().strip() or "0")
            except (OSError, ValueError):
                stale_pid = 0
            if stale_pid and _pid_alive(stale_pid):
                return False
            with contextlib.suppress(FileNotFoundError):
                self._lock_path.unlink()
            return self.try_acquire_single_instance(key)

    def release_single_instance(self) -> None:
        with contextlib.suppress(FileNotFoundError):
            self._lock_path.unlink()

    # -- accelerator -----------------------------------------------------------

    def accelerator(self) -> AcceleratorInfo:
        return detect_accelerator()
