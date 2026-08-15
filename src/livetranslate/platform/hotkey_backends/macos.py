"""macOS global-hotkey backend: Carbon RegisterEventHotKey via ctypes.

Chosen over CGEventTap because RegisterEventHotKey needs no Accessibility /
Input Monitoring TCC permission at all. Runs a dedicated thread with a
Carbon event loop; callbacks fire on that thread and the Qt adapter
marshals them onto the UI thread. Phase 3: verified on real macOS hardware
(G3 acceptance checklist).
"""

from __future__ import annotations

import ctypes
import logging
import queue
import threading
from typing import TYPE_CHECKING, Any

from livetranslate.platform.hotkeys import HotkeyCombo, HotkeyStatus

if TYPE_CHECKING:
    from collections.abc import Callable

log = logging.getLogger("LiveTranslate.Hotkeys")

# Commands flowing to the event-loop thread: (kind, ...) tuples.
_Command = tuple[Any, ...]

# Carbon event machinery (kEventClassKeyboard 'keyb' hotkey events).
_K_EVENT_CLASS_KEYBOARD = 0x6B657962
_K_EVENT_HOTKEY_PRESSED = 5
_K_EVENT_PARAM_DIRECT_OBJECT = 0x2D2D2D2D  # '----'
_K_EVENT_PARAM_HOTKEY_ID = 0x686B6964  # 'hkid'

# Carbon modifier masks.
_CARBON_MODS = {
    "super": 0x0100,  # cmdKey
    "shift": 0x0200,  # shiftKey
    "alt": 0x0800,  # optionKey
    "ctrl": 0x1000,  # controlKey
}

# Canonical key -> Carbon (ADB-style) keycode. Covers the app's needs:
# letters, digits, F1-F24, navigation and the modifiers' common companions.
_CARBON_KEYS: dict[str, int] = {
    "A": 0,
    "S": 1,
    "D": 2,
    "F": 3,
    "H": 4,
    "G": 5,
    "Z": 6,
    "X": 7,
    "C": 8,
    "V": 9,
    "B": 11,
    "Q": 12,
    "W": 13,
    "E": 14,
    "R": 15,
    "Y": 16,
    "T": 17,
    "1": 18,
    "2": 19,
    "3": 20,
    "4": 21,
    "6": 22,
    "5": 23,
    "9": 25,
    "7": 26,
    "8": 28,
    "0": 29,
    "O": 31,
    "U": 32,
    "I": 34,
    "P": 35,
    "ENTER": 36,
    "L": 37,
    "J": 38,
    "K": 40,
    "N": 45,
    "M": 46,
    "TAB": 48,
    "SPACE": 49,
    "BACKSPACE": 51,
    "ESC": 53,
    **{f"F{i}": 122 + i - 1 for i in range(1, 25)},
}


class _EventTypeSpec(ctypes.Structure):
    _fields_ = [("eventClass", ctypes.c_uint32), ("eventKind", ctypes.c_uint32)]


class _EventHotKeyID(ctypes.Structure):
    _fields_ = [("signature", ctypes.c_uint32), ("id", ctypes.c_uint32)]


# ctypes function-pointer classes are not modeled in typeshed; Any is
# deliberate here (the proto is only called by Carbon, never by us).
_EVENT_HANDLER_PROTO: Any = ctypes.CFUNCTYPE(
    ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p
)


class MacHotkeyBackend:
    """Carbon RegisterEventHotKey backend; callbacks on the backend thread."""

    name = "macos"

    def __init__(self) -> None:
        self._commands: queue.Queue[_Command] = queue.Queue()
        self._replies: queue.Queue[tuple[HotkeyStatus, None]] = queue.Queue()
        self._callbacks: dict[int, tuple[str, Callable[[], None]]] = {}
        self._refs: dict[str, int] = {}  # name -> Carbon hotkey ref
        self._ids: dict[str, int] = {}  # name -> our internal id
        self._next_id = 1
        self._thread: threading.Thread | None = None
        self._running = False
        self._handler_ref: Any | None = None

    def capability(self) -> HotkeyStatus:
        return HotkeyStatus(ok=True)

    def register(self, name: str, combo: HotkeyCombo, callback: Callable[[], None]) -> HotkeyStatus:
        if combo.key not in _CARBON_KEYS:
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
        if name in self._ids:
            self._commands.put(("unregister", name))

    def stop(self) -> None:
        self._running = False
        self._commands.put(("stop",))
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None

    # -- Carbon event loop thread -------------------------------------------

    def _start_thread(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def _load_carbon(self) -> ctypes.CDLL:
        carbon = ctypes.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")
        carbon.RegisterEventHotKey.restype = ctypes.c_int
        carbon.RegisterEventHotKey.argtypes = [
            ctypes.c_uint32,
            ctypes.c_uint32,
            _EventHotKeyID,
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_void_p),
        ]
        carbon.UnregisterEventHotKey.restype = ctypes.c_int
        carbon.UnregisterEventHotKey.argtypes = [ctypes.c_void_p]
        carbon.GetApplicationEventTarget.restype = ctypes.c_void_p
        carbon.InstallEventHandler.restype = ctypes.c_int
        carbon.InstallEventHandler.argtypes = [
            ctypes.c_void_p,
            _EVENT_HANDLER_PROTO,
            ctypes.c_uint32,
            ctypes.POINTER(_EventTypeSpec),
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_void_p),
        ]
        carbon.GetEventParameter.restype = ctypes.c_int
        carbon.GetEventParameter.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_uint32),
            ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_uint32),
            ctypes.POINTER(_EventHotKeyID),
        ]
        carbon.CFRunLoopRunInMode.restype = ctypes.c_int
        carbon.CFRunLoopRunInMode.argtypes = [
            ctypes.c_void_p,
            ctypes.c_double,
            ctypes.c_bool,
        ]
        return carbon

    def _make_handler(self, carbon: ctypes.CDLL) -> Any:
        def _handler(
            _next_handler: ctypes.c_void_p,
            event: ctypes.c_void_p,
            _user_data: ctypes.c_void_p,
        ) -> int:
            actual_type = ctypes.c_uint32()
            size = ctypes.c_uint32()
            hotkey_id = _EventHotKeyID()
            ok = carbon.GetEventParameter(
                event,
                _K_EVENT_PARAM_DIRECT_OBJECT,
                _K_EVENT_PARAM_HOTKEY_ID,
                ctypes.byref(actual_type),
                0,
                ctypes.byref(size),
                ctypes.byref(hotkey_id),
            )
            if ok == 0 and hotkey_id.id in self._callbacks:
                name, callback = self._callbacks[hotkey_id.id]
                log.debug(f"Hotkey pressed: {name}")
                try:
                    callback()
                except Exception:
                    log.exception(f"Hotkey callback failed: {name}")
            return 0

        return _EVENT_HANDLER_PROTO(_handler)

    def _run_loop(self) -> None:
        carbon = self._load_carbon()
        handler = self._make_handler(carbon)
        spec = _EventTypeSpec(_K_EVENT_CLASS_KEYBOARD, _K_EVENT_HOTKEY_PRESSED)
        carbon.InstallEventHandler(
            carbon.GetApplicationEventTarget(),
            handler,
            1,
            ctypes.byref(spec),
            None,
            None,
        )
        # kCFRunLoopDefaultMode == NULL mode argument
        while self._running:
            self._drain_commands(carbon)
            carbon.CFRunLoopRunInMode(None, 0.05, True)

    def _drain_commands(self, carbon: ctypes.CDLL) -> None:
        while True:
            try:
                cmd = self._commands.get_nowait()
            except queue.Empty:
                return
            kind = cmd[0]
            if kind == "register":
                _, name, combo, callback = cmd
                hk_id = self._next_id
                self._next_id += 1
                flags = 0
                for mod in combo.mods:
                    flags |= _CARBON_MODS[mod]
                hotkey_id = _EventHotKeyID(0x4C545256, hk_id)  # 'LTRV'
                ref = ctypes.c_void_p()
                ok = carbon.RegisterEventHotKey(
                    _CARBON_KEYS[combo.key],
                    flags,
                    hotkey_id,
                    carbon.GetApplicationEventTarget(),
                    0,
                    ctypes.byref(ref),
                )
                if ok == 0:
                    self._callbacks[hk_id] = (name, callback)
                    self._refs[name] = ref.value or 0
                    self._ids[name] = hk_id
                    log.info(f"Hotkey registered: {name} ({combo})")
                    self._replies.put((HotkeyStatus(ok=True), None))
                else:
                    self._replies.put(
                        (HotkeyStatus(ok=False, reason="already in use by another app"), None)
                    )
            elif kind == "unregister":
                hk_id = self._ids.pop(cmd[1], -1)
                if hk_id != -1:
                    saved_ref = self._refs.pop(cmd[1], 0)
                    if saved_ref:
                        carbon.UnregisterEventHotKey(ctypes.c_void_p(saved_ref))
                    self._callbacks.pop(hk_id, None)
            elif kind == "stop":
                return
