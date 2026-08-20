"""Linux X11 global-hotkey backend: XGrabKey via ctypes libX11.

Qt-free, like the Win32 backend: a dedicated thread owns the X connection
and an XPending/XNextEvent loop; callbacks fire on that thread. NumLock and
CapsLock state variants are grabbed alongside each base combo so hotkeys
keep working with those locks on. Wayland is NOT supported here — the
registry falls back to the portal/unavailable path (Phase 4).
"""

from __future__ import annotations

import ctypes
import logging
import queue
import threading
from typing import Any

from livetranslate.platform.hotkeys import HotkeyCombo, HotkeyStatus

log = logging.getLogger("LiveTranslate.Hotkeys")

# X modifier masks.
_SHIFT_MASK = 0x1
_LOCK_MASK = 0x2  # CapsLock
_CONTROL_MASK = 0x4
_MOD1_MASK = 0x8  # Alt
_MOD2_MASK = 0x10  # NumLock
_MOD4_MASK = 0x40  # Super

_X_MODS = {"shift": _SHIFT_MASK, "ctrl": _CONTROL_MASK, "alt": _MOD1_MASK, "super": _MOD4_MASK}

# Canonical key -> X11 keysym. Letters use the lowercase keysym so
# XKeysymToKeycode resolves the physical key regardless of Shift state
# (shift is carried by the grabbed modifier mask instead).
_XK_KEYS: dict[str, int] = {
    **{chr(c): ord(chr(c).lower()) for c in range(ord("A"), ord("Z") + 1)},
    **{str(d): ord(str(d)) for d in range(10)},
    **{f"F{i}": 0xFFBE + i - 1 for i in range(1, 13)},
    **{f"F{i}": 0xFFCA + i - 13 for i in range(13, 25)},
    "SPACE": 0x20,
    "ENTER": 0xFF0D,
    "TAB": 0xFF09,
    "ESC": 0xFF1B,
    "BACKSPACE": 0xFF08,
}

# Grab keycode/modifier combinations that include lock-state variants.
_LOCK_VARIANTS = (0, _LOCK_MASK, _MOD2_MASK, _LOCK_MASK | _MOD2_MASK)


class _XKeyEvent(ctypes.Structure):
    # XKeyEvent layout (subset we read): serial, send_event, display,
    # window, root, subwindow, time, x, y, x_root, y_root, state, keycode.
    _fields_ = [
        ("type", ctypes.c_int),
        ("serial", ctypes.c_ulong),
        ("send_event", ctypes.c_int),
        ("display", ctypes.c_void_p),
        ("window", ctypes.c_ulong),
        ("root", ctypes.c_ulong),
        ("subwindow", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("x", ctypes.c_int),
        ("y", ctypes.c_int),
        ("x_root", ctypes.c_int),
        ("y_root", ctypes.c_int),
        ("state", ctypes.c_uint),
        ("keycode", ctypes.c_uint),
        ("same_screen", ctypes.c_int),
    ]


class X11HotkeyBackend:
    """XGrabKey backend; callbacks on the backend thread."""

    name = "x11"

    def __init__(self) -> None:
        self._commands: queue.Queue[tuple[Any, ...]] = queue.Queue()
        self._replies: queue.Queue[tuple[HotkeyStatus, None]] = queue.Queue()
        self._callbacks: dict[tuple[int, int], tuple[str, Any]] = {}
        self._names: dict[str, tuple[int, int]] = {}
        self._thread: threading.Thread | None = None
        self._running = False

    def capability(self) -> HotkeyStatus:
        try:
            x11 = ctypes.CDLL("libX11.so.6")
            display = x11.XOpenDisplay(None)
            if not display:
                return HotkeyStatus(ok=False, reason="cannot open X display")
            x11.XCloseDisplay(display)
            return HotkeyStatus(ok=True)
        except OSError:
            return HotkeyStatus(ok=False, reason="libX11 not available")

    def register(self, name: str, combo: HotkeyCombo, callback: Any) -> HotkeyStatus:
        if combo.key not in _XK_KEYS:
            return HotkeyStatus(ok=False, reason=f"unsupported key: {combo.key}")
        self.unregister(name)
        self._start_thread()
        self._commands.put(("register", name, combo, callback))
        try:
            status = self._replies.get(timeout=5)[0]
        except queue.Empty:
            return HotkeyStatus(ok=False, reason="hotkey backend not responding")
        return status

    def unregister(self, name: str) -> None:
        if name in self._names:
            self._commands.put(("unregister", name))

    def stop(self) -> None:
        self._running = False
        self._commands.put(("stop",))
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None

    # -- X event loop thread -------------------------------------------------

    def _start_thread(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    @staticmethod
    def _combo_to_mask(combo: HotkeyCombo) -> int:
        mask = 0
        for mod in combo.mods:
            mask |= _X_MODS[mod]
        return mask

    def _run_loop(self) -> None:
        x11 = ctypes.CDLL("libX11.so.6")
        x11.XOpenDisplay.restype = ctypes.c_void_p
        x11.XKeysymToKeycode.restype = ctypes.c_uint
        x11.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        x11.XGrabKey.restype = ctypes.c_int
        x11.XGrabKey.argtypes = [
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.c_uint,
            ctypes.c_ulong,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
        ]
        x11.XUngrabKey.restype = ctypes.c_int
        x11.XUngrabKey.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint, ctypes.c_ulong]
        x11.XPending.restype = ctypes.c_int
        x11.XPending.argtypes = [ctypes.c_void_p]
        x11.XNextEvent.restype = ctypes.c_int
        x11.XNextEvent.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        x11.XCloseDisplay.argtypes = [ctypes.c_void_p]

        display = x11.XOpenDisplay(None)
        if not display:
            return
        try:
            while self._running:
                self._drain_commands(x11, display)
                while x11.XPending(display) > 0:
                    event = _XKeyEvent()
                    if x11.XNextEvent(display, ctypes.byref(event)) != 0:
                        break
                    if event.type != 2:  # KeyPress
                        continue
                    entry = self._callbacks.get((event.state & 0x1B, event.keycode))
                    if entry is None and event.state & _MOD2_MASK:
                        # NumLock handled via extra grabs, but keep the lookup
                        # robust against modifier reporting differences.
                        entry = self._callbacks.get(
                            ((event.state & 0x1B) | _MOD2_MASK, event.keycode)
                        )
                    if entry is not None:
                        name, callback = entry
                        log.debug(f"Hotkey pressed: {name}")
                        try:
                            callback()
                        except Exception:
                            log.exception(f"Hotkey callback failed: {name}")
                self._commands_wait(0.02)
        finally:
            x11.XCloseDisplay(display)

    def _drain_commands(self, x11: Any, display: Any) -> None:
        while True:
            try:
                cmd = self._commands.get_nowait()
            except queue.Empty:
                return
            kind = cmd[0]
            if kind == "register":
                _, name, combo, callback = cmd
                keycode = int(x11.XKeysymToKeycode(display, _XK_KEYS[combo.key]))
                base = self._combo_to_mask(combo)
                # UI-9: grab the actual root window — window 0 (c_ulong())
                # is not a valid X window and XGrabKey can raise BadWindow,
                # which the default X error handler turns into a process
                # termination.
                root = x11.XDefaultRootWindow(display)
                # Grab base combo + CapsLock/NumLock variants.
                grabbed = []
                ok_all = True
                for variant in _LOCK_VARIANTS:
                    mask = base | variant
                    rc = x11.XGrabKey(display, keycode, mask, root, 1, 1, 1)
                    if rc != 0:
                        ok_all = False
                        break
                    grabbed.append(mask)
                if ok_all:
                    for mask in grabbed:
                        self._callbacks[(mask, keycode)] = (name, callback)
                    self._names[name] = (keycode, base)
                    log.info(f"Hotkey registered: {name} ({combo})")
                    self._replies.put((HotkeyStatus(ok=True), None))
                else:
                    for mask in grabbed:
                        x11.XUngrabKey(display, keycode, mask, root)
                    self._replies.put(
                        (
                            HotkeyStatus(ok=False, reason="already in use by another app"),
                            None,
                        )
                    )
            elif kind == "unregister":
                keycode, base = self._names.pop(cmd[1], (-1, -1))
                if keycode != -1:
                    root = ctypes.c_ulong()
                    for variant in _LOCK_VARIANTS:
                        x11.XUngrabKey(display, keycode, base | variant, root)
                        self._callbacks.pop((base | variant, keycode), None)
            elif kind == "stop":
                return

    @staticmethod
    def _commands_wait(seconds: float) -> None:
        import time

        time.sleep(seconds)
