"""Platform dispatch for audio backends and device enumeration."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from livetranslate.audio.backend import AudioBackend, DeviceInfo


def create_audio_backend() -> AudioBackend:
    """Backend for the current platform.

    Windows: WASAPI loopback (pyaudiowpatch). macOS (coreaudio, Phase 3)
    and Linux (PipeWire, Phase 4) use the null backend until their real
    backends land — the app stays fully usable, the diagnostics panel
    reports the truth.
    """
    if sys.platform == "win32":
        from livetranslate.audio.backends.wasapi import WasapiBackend

        return WasapiBackend()
    if sys.platform == "darwin":
        from livetranslate.audio.backends.coreaudio import CoreAudioBackend

        return CoreAudioBackend()
    if sys.platform.startswith("linux"):
        from livetranslate.audio.backends.pipewire import PipeWireBackend

        return PipeWireBackend()
    from livetranslate.audio.backends.null import NullAudioBackend

    return NullAudioBackend()


def list_outputs() -> list[DeviceInfo]:
    if sys.platform == "win32":
        from livetranslate.audio.backends.wasapi import list_outputs as _list

        return _list()
    return []


def list_inputs() -> list[DeviceInfo]:
    if sys.platform == "win32":
        from livetranslate.audio.backends.wasapi import list_inputs as _list

        return _list()
    return []
