"""Global hotkeys via Win32 RegisterHotKey (no pywin32 dependency).

Hotkeys are registered on the Qt main thread and delivered through a
QAbstractNativeEventFilter installed on the QApplication; HotkeyManager
emits triggered(name) for each registered combination.
"""

import ctypes
import logging

from PyQt6.QtCore import QAbstractNativeEventFilter, QObject, pyqtSignal

log = logging.getLogger("LiveTranslate.Hotkeys")

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312


class HotkeyManager(QObject):
    """Registry of global hotkeys; dispatch happens via handle_native_message."""

    triggered = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._hotkeys = {}  # id -> name
        self._next_id = 1

    def register(self, name: str, mods: int, vk: int) -> bool:
        """Register a hotkey on the calling thread (must be the Qt thread).

        vk is a Win32 virtual-key code (e.g. ord('P')).
        """
        hk_id = self._next_id
        self._next_id += 1
        try:
            ok = bool(
                ctypes.windll.user32.RegisterHotKey(
                    None, hk_id, mods | MOD_NOREPEAT, vk
                )
            )
        except (AttributeError, OSError):
            log.warning("RegisterHotKey unavailable on this platform")
            return False
        if ok:
            self._hotkeys[hk_id] = name
            log.info(f"Hotkey registered: {name}")
        else:
            log.warning(
                f"Hotkey registration failed (already in use?): "
                f"{name} mods={mods} vk={vk}"
            )
        return ok

    def unregister_all(self):
        for hk_id in list(self._hotkeys):
            try:
                ctypes.windll.user32.UnregisterHotKey(None, hk_id)
            except (AttributeError, OSError):
                pass
        self._hotkeys.clear()

    def handle_native_message(self, msg) -> bool:
        """Return True when msg was a hotkey we own (and was dispatched)."""
        if msg.message == WM_HOTKEY:
            name = self._hotkeys.get(msg.wParam)
            if name is not None:
                self.triggered.emit(name)
                return True
        return False


class HotkeyEventFilter(QAbstractNativeEventFilter):
    """Bridges the Windows message queue to HotkeyManager."""

    def __init__(self, manager: HotkeyManager):
        super().__init__()
        self._manager = manager

    def nativeEventFilter(self, event_type, message):
        try:
            if event_type in (b"windows_generic_MSG", "windows_generic_MSG"):
                msg = ctypes.wintypes.MSG.from_address(int(message))
                if self._manager.handle_native_message(msg):
                    return True, 0
        except Exception:
            log.debug("Native event filter error", exc_info=True)
        return False, 0
