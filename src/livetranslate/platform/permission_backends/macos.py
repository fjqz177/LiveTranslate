"""macOS TCC permission queries (Phase 3, G3-verified on real hardware).

ctypes-only where public C APIs exist:
- Screen recording: CGPreflightScreenCaptureAccess / CGRequestScreenCaptureAccess
  (CoreGraphics, macOS 10.15+); preflight never prompts.
- Accessibility: AXIsProcessTrusted (ApplicationServices).
- Microphone: AVFoundation has no C API — the optional pyobjc path is used
  when the AVFoundation binding is installed (permissions-macos extra),
  otherwise the state degrades to "unknown" instead of guessing.

open_system_settings() jumps straight to the relevant pane via the
x-apple.systempreferences URL scheme.
"""

from __future__ import annotations

import ctypes
import subprocess
import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from livetranslate.platform.permissions import PermissionState

_PANES = {
    "microphone": "com.apple.preference.security?Privacy_Microphone",
    "screen-recording": "com.apple.preference.security?Privacy_ScreenCapture",
    "accessibility": "com.apple.preference.security?Privacy_Accessibility",
}


class MacPermissionStatus:
    name = "macos"

    def __init__(self) -> None:
        self._core_graphics: ctypes.CDLL | None = None
        self._app_services: ctypes.CDLL | None = None

    # -- screen recording ----------------------------------------------------

    def _cg(self) -> ctypes.CDLL | None:
        if self._core_graphics is None:
            try:
                cg = ctypes.CDLL(
                    "/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics"
                )
                cg.CGPreflightScreenCaptureAccess.restype = ctypes.c_bool
                cg.CGRequestScreenCaptureAccess.restype = ctypes.c_bool
                self._core_graphics = cg
            except OSError:
                return None
        return self._core_graphics

    def screen_recording(self) -> PermissionState:
        cg = self._cg()
        if cg is None:
            return "unknown"
        try:
            return "granted" if cg.CGPreflightScreenCaptureAccess() else "denied"
        except Exception:
            return "unknown"

    def request_screen_recording(self) -> PermissionState:
        """Prompt (once) and return the resulting state."""
        cg = self._cg()
        if cg is None:
            return "unknown"
        try:
            return "granted" if cg.CGRequestScreenCaptureAccess() else "denied"
        except Exception:
            return "unknown"

    # -- accessibility -------------------------------------------------------

    def _as(self) -> ctypes.CDLL | None:
        if self._app_services is None:
            try:
                asf = ctypes.CDLL(
                    "/System/Library/Frameworks/ApplicationServices.framework/"
                    "ApplicationServices"
                )
                asf.AXIsProcessTrusted.restype = ctypes.c_bool
                self._app_services = asf
            except OSError:
                return None
        return self._app_services

    def accessibility(self) -> PermissionState:
        asf = self._as()
        if asf is None:
            return "unknown"
        try:
            return "granted" if asf.AXIsProcessTrusted() else "denied"
        except Exception:
            return "unknown"

    # -- microphone ----------------------------------------------------------

    def microphone(self) -> PermissionState:
        # AVFoundation exposes this only through Objective-C; use the optional
        # pyobjc binding, else report unknown (the diagnostics card explains).
        try:
            from AVFoundation import (
                AVCaptureDevice,
                AVMediaTypeAudio,
            )
        except ImportError:
            return "unknown"
        status = AVCaptureDevice.authorizationStatusForMediaType_(AVMediaTypeAudio)
        # 3 = authorized, 2 = denied, 0 = not determined, 1 = restricted
        if status == 3:
            return "granted"
        if status == 2:
            return "denied"
        return "unknown"

    # -- navigation ----------------------------------------------------------

    def open_system_settings(self, pane: str) -> None:
        anchor = _PANES.get(pane)
        if anchor is None:
            return
        subprocess.Popen(  # fixed URL scheme, no shell
            ["open", f"x-apple.systempreferences:{anchor}"]
        )


def create_permission_status() -> MacPermissionStatus | None:
    """Factory used by the registry; None on non-macOS."""
    if sys.platform == "darwin":
        return MacPermissionStatus()
    return None
