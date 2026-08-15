"""Windows SystemIntegration: open/autostart/single-instance/accelerator."""

from __future__ import annotations

import contextlib
import ctypes
import os
import sys
from typing import TYPE_CHECKING

from livetranslate.core.systeminfo import detect_accelerator

if TYPE_CHECKING:
    from pathlib import Path

    from livetranslate.platform.system import AcceleratorInfo

_AUTOSTART_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_AUTOSTART_NAME = "LiveTranslate"

_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def _pid_alive(pid: int) -> bool:
    """Best-effort liveness check without pywin32."""
    try:
        handle = ctypes.windll.kernel32.OpenProcess(
            _PROCESS_QUERY_LIMITED_INFORMATION, False, pid
        )
    except OSError:
        return False
    if not handle:
        return False
    ctypes.windll.kernel32.CloseHandle(handle)
    return True


def _launch_command() -> str:
    """Command registered for login autostart."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    exe = sys.executable
    return f'"{exe}" -m livetranslate'


class Win32SystemIntegration:
    """Windows implementation of the SystemIntegration protocol."""

    name = "win32"

    def __init__(self, lock_path: Path) -> None:
        self._lock_path = lock_path

    # -- files ---------------------------------------------------------------

    def open_path(self, path: Path) -> None:
        os.startfile(str(path))  # Windows-only; args fixed

    # -- autostart -----------------------------------------------------------

    def set_autostart(self, enabled: bool) -> None:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, _AUTOSTART_KEY, 0, winreg.KEY_SET_VALUE
        ) as key:
            if enabled:
                winreg.SetValueEx(
                    key, _AUTOSTART_NAME, 0, winreg.REG_SZ, _launch_command()
                )
            else:
                with contextlib.suppress(FileNotFoundError):
                    winreg.DeleteValue(key, _AUTOSTART_NAME)

    def autostart_enabled(self) -> bool:
        import winreg

        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, _AUTOSTART_KEY, 0, winreg.KEY_QUERY_VALUE
            ) as key:
                winreg.QueryValueEx(key, _AUTOSTART_NAME)
                return True
        except FileNotFoundError:
            return False

    # -- single instance ------------------------------------------------------

    def try_acquire_single_instance(self, key: str) -> bool:
        """Claim the lock file; stale locks (dead pid) are taken over."""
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
            # Stale lock: take over.
            with contextlib.suppress(FileNotFoundError):
                self._lock_path.unlink()
            return self.try_acquire_single_instance(key)

    def release_single_instance(self) -> None:
        with contextlib.suppress(FileNotFoundError):
            self._lock_path.unlink()

    # -- accelerator -----------------------------------------------------------

    def accelerator(self) -> AcceleratorInfo:
        return detect_accelerator()
