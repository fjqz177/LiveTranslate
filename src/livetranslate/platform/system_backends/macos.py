"""macOS SystemIntegration: open/autostart/single-instance/accelerator.

Autostart via a LaunchAgent plist (works without pyobjc; SMAppService is
the Phase 3 polish upgrade). G3-verified on real hardware.
"""

from __future__ import annotations

import contextlib
import os
import plistlib
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from livetranslate.core.systeminfo import detect_accelerator

if TYPE_CHECKING:
    from livetranslate.platform.system import AcceleratorInfo

_LAUNCH_AGENTS = Path.home() / 'Library' / 'LaunchAgents'
_PLIST = _LAUNCH_AGENTS / 'com.livetranslate.app.plist'
_LABEL = 'com.livetranslate.app'


def _launch_command() -> str:
    if getattr(sys, "frozen", False):
        return f"{sys.executable}"
    return f"{sys.executable} -m livetranslate"


class MacSystemIntegration:
    """macOS implementation of the SystemIntegration protocol."""

    name = "macos"

    def __init__(self, lock_path: Path) -> None:
        self._lock_path = lock_path

    def open_path(self, path: Path) -> None:
        subprocess.Popen(  # fixed argv, no shell
            ["open", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )

    def set_autostart(self, enabled: bool) -> None:
        if enabled:
            _LAUNCH_AGENTS.mkdir(parents=True, exist_ok=True)
            _PLIST.write_bytes(
                plistlib.dumps(
                    {
                        "Label": _LABEL,
                        "ProgramArguments": _launch_command().split(" "),
                        "RunAtLoad": True,
                    }
                )
            )
            subprocess.Popen(  # fixed argv, no shell
                ["launchctl", "load", str(_PLIST)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        else:
            subprocess.Popen(  # fixed argv, no shell
                ["launchctl", "unload", str(_PLIST)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            with contextlib.suppress(FileNotFoundError):
                _PLIST.unlink()

    def autostart_enabled(self) -> bool:
        return _PLIST.exists()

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
            if stale_pid:
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.kill(stale_pid, 0)
                    return False  # a live process owns the lock
            with contextlib.suppress(FileNotFoundError):
                self._lock_path.unlink()
            return self.try_acquire_single_instance(key)

    def release_single_instance(self) -> None:
        with contextlib.suppress(FileNotFoundError):
            self._lock_path.unlink()

    def accelerator(self) -> AcceleratorInfo:
        return detect_accelerator()
