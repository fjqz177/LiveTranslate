"""Platform dispatch for audio backends and device enumeration."""

from __future__ import annotations

import logging
import sys
from typing import TYPE_CHECKING

from livetranslate.audio.backend import AudioBackendUnavailable

if TYPE_CHECKING:
    from livetranslate.audio.backend import AudioBackend, DeviceInfo

log = logging.getLogger("LiveTranslate.Audio")


def create_audio_backend() -> AudioBackend:
    """Backend for the current platform.

    Windows: WASAPI loopback (pyaudiowpatch). macOS: coreaudio three-tier
    chain. Linux: PipeWire/PulseAudio monitor source. Unknown platforms
    get the null backend — the app stays usable and the diagnostics panel
    reports the truth. Construction failures degrade to the null backend
    as well (AUD-1): a missing binding must never take the app down before
    the UI appears.
    """
    if sys.platform == "win32":
        from livetranslate.audio.backends.wasapi import WasapiBackend

        factory = WasapiBackend
    elif sys.platform == "darwin":
        from livetranslate.audio.backends.coreaudio import CoreAudioBackend

        factory = CoreAudioBackend
    elif sys.platform.startswith("linux"):
        from livetranslate.audio.backends.pipewire import PipeWireBackend

        factory = PipeWireBackend
    else:
        factory = None

    if factory is not None:
        try:
            return factory()
        except (AudioBackendUnavailable, ImportError, OSError) as e:
            log.error(f"audio backend construction failed, degrading to null: {e}")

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
