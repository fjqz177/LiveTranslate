"""macOS audio backend: three-tier system-audio capture (Phase 3).

Tier selection is a pure, unit-tested decision (select_capture_tier); the
miniaudio binding specifics are isolated in _MiniaudioAdapter so the D13
binding decision only ever touches that class. G3-verified on real macOS
hardware before release — the tier decision table is the contract.

Tier 1 "tap":      miniaudio CoreAudio Process Tap loopback (macOS 15+,
                   miniaudio 0.11.10+); zero user cost.
Tier 2 "blackhole": BlackHole virtual driver input capture (user installs
                   the free driver; microphone permission required).
Tier 3 "sck":      ScreenCaptureKit audio stream (screen-recording
                   permission; requires the pyobjc ScreenCaptureKit path —
                   Phase 3 spike deliverable, see _open_sck_stream).
"""

from __future__ import annotations

import contextlib
import logging
import platform
import queue
import threading
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from livetranslate.audio.backend import AudioBackendUnavailable, DeviceInfo

if TYPE_CHECKING:
    import numpy as np

log = logging.getLogger("LiveTranslate.Audio")

TierName = Literal["tap", "blackhole", "sck"]


@dataclass(frozen=True)
class CaptureTier:
    name: TierName
    explanation: str


def parse_macos_version(version_string: str) -> tuple[int, int]:
    """'14.6.1' -> (14, 6); unparseable -> (0, 0)."""
    try:
        parts = version_string.split(".")
        return (int(parts[0]), int(parts[1]))
    except (ValueError, IndexError):
        return (0, 0)


def is_blackhole_device(name: str) -> bool:
    return "blackhole" in name.lower()


def select_capture_tier(
    macos_version: tuple[int, int],
    tap_available: bool,
    devices: list[DeviceInfo],
) -> CaptureTier:
    """Pure tier decision — the acceptance contract for G3."""
    if tap_available and macos_version >= (15, 0):
        return CaptureTier("tap", "system loopback (CoreAudio Process Tap)")
    if any(is_blackhole_device(d.name) for d in devices if d.kind == "input"):
        return CaptureTier("blackhole", "BlackHole virtual driver")
    return CaptureTier("sck", "ScreenCaptureKit (screen-recording permission)")


class _MiniaudioAdapter:
    """Thin, isolated wrapper over python-miniaudio (D13: binding choice
    locked here). All OS-specific stream handling lives in this class."""

    def __init__(self) -> None:
        # AUD-1: miniaudio is imported lazily on first use, not here. It is
        # not a project dependency yet (capture wiring is D13); importing it
        # eagerly crashed every macOS startup before any UI appeared.
        self._ma: object | None = None

    def _module(self) -> object:
        if self._ma is None:
            try:
                import miniaudio
            except ImportError as e:
                raise AudioBackendUnavailable(
                    "miniaudio is not installed; macOS capture wiring is pending (D13)"
                ) from e
            self._ma = miniaudio
        return self._ma

    def list_devices(self) -> tuple[list[DeviceInfo], list[DeviceInfo]]:
        ma = self._module()
        outputs: list[DeviceInfo] = []
        inputs: list[DeviceInfo] = []
        for dev in ma.Devices():
            is_input = dev.max_input_channels > 0
            info = DeviceInfo(
                id=dev.name,
                name=dev.name,
                kind="input" if is_input else "loopback",
                channels=dev.max_input_channels or dev.max_output_channels,
                default_rate=int(dev.native_sample_rate or 48000),
                is_default=bool(dev.is_default),
            )
            (inputs if is_input else outputs).append(info)
        return outputs, inputs

    def open_capture(
        self,
        device_name: str | None,
        sample_rate: int,
        chunk_ms: int,
        on_chunk,
    ):
        """Open a capture stream; chunks arrive as float32 frames via
        on_chunk. Returns a closeable stream object.

        Device=None selects the default input; loopback uses the device
        name of the output pair (Tier 1) — the D13 spike pins the exact
        binding call shapes here.
        """
        self._module()  # fail as AudioBackendUnavailable before the stub
        raise NotImplementedError("miniaudio stream wiring lands with D13")


class CoreAudioBackend:
    """Three-tier macOS capture (AudioBackend)."""

    name = "coreaudio"

    def __init__(self) -> None:
        self._ma = _MiniaudioAdapter()
        self._sample_rate = 16000
        self._chunk_ms = 32
        self._running = False
        self._tier: CaptureTier | None = None
        self._device_id: str | None = None
        self._mic_id: str | None = None
        self._queue: queue.Queue[tuple[np.ndarray, float | None]] = queue.Queue(maxsize=100)
        self._stream: object | None = None
        self._last_error: str | None = None
        self._lock = threading.Lock()

    @property
    def device_id(self) -> str | None:
        return self._device_id

    def list_outputs(self) -> list[DeviceInfo]:
        outputs, _ = self._ma.list_devices()
        return outputs

    def list_inputs(self) -> list[DeviceInfo]:
        _, inputs = self._ma.list_devices()
        return inputs

    def start(
        self,
        device_id: str | None = None,
        mic_id: str | None = None,
        sample_rate: int = 16000,
        chunk_ms: int = 32,
    ) -> None:
        self._sample_rate = sample_rate
        self._chunk_ms = chunk_ms
        self._device_id = device_id
        self._mic_id = mic_id
        # mac_ver() -> (release, versioninfo, machine); release is the
        # "14.6.1"-style string (versioninfo is a tuple — do not unpack it).
        version_string, _, _ = platform.mac_ver()
        try:
            tier = select_capture_tier(
                parse_macos_version(version_string),
                tap_available=False,  # D13 spike decides (macOS 15+ tap API)
                devices=self.list_inputs() + self.list_outputs(),
            )
        except AudioBackendUnavailable as e:
            self._last_error = str(e)
            log.error(f"macOS capture unavailable: {e}")
            return
        self._tier = tier
        log.info(f"macOS capture tier selected: {tier.name} ({tier.explanation})")
        if tier.name == "sck":
            self._last_error = (
                "ScreenCaptureKit tier requires the Phase 3 spike (pyobjc ScreenCaptureKit path)"
            )
            log.error(self._last_error)
            return
        try:
            self._stream = self._ma.open_capture(
                device_name=device_id,
                sample_rate=sample_rate,
                chunk_ms=chunk_ms,
                on_chunk=self._on_chunk,
            )
        except (AudioBackendUnavailable, NotImplementedError) as e:
            self._last_error = str(e)
            log.error(f"macOS capture start failed: {e}")
            return
        self._running = True

    def _on_chunk(self, chunk: np.ndarray) -> None:
        if self._queue.qsize() < self._queue.maxsize:
            self._queue.put_nowait((chunk, None))
            return
        # Queue full: drop the oldest chunk so capture never stalls.
        with contextlib.suppress(queue.Empty):
            self._queue.get_nowait()
        with contextlib.suppress(queue.Full):
            self._queue.put_nowait((chunk, None))

    def read_chunk(self) -> tuple[np.ndarray, float | None] | None:
        try:
            return self._queue.get(timeout=1.0)
        except queue.Empty:
            return None

    def switch_device(self, device_id: str | None) -> None:
        self._device_id = device_id
        if self._running:
            self._restart()

    def switch_mic(self, mic_id: str | None) -> None:
        self._mic_id = mic_id

    def _restart(self) -> None:
        with self._lock:
            self._close_stream()
            try:
                self._stream = self._ma.open_capture(
                    device_name=self._device_id,
                    sample_rate=self._sample_rate,
                    chunk_ms=self._chunk_ms,
                    on_chunk=self._on_chunk,
                )
            except Exception as e:
                self._last_error = str(e)
                log.error(f"capture restart failed: {e}")

    def _close_stream(self) -> None:
        if self._stream is not None:
            close = getattr(self._stream, "close", None)
            if callable(close):
                with contextlib.suppress(Exception):
                    close()
            self._stream = None

    def stop(self) -> None:
        self._running = False
        with self._lock:
            self._close_stream()

    def diagnostics(self) -> dict[str, object]:
        return {
            "backend": self.name,
            "device": self._device_id,
            "rate": self._sample_rate,
            "status": "running" if self._running else "stopped",
            "tier": self._tier.name if self._tier else None,
            "last_error": self._last_error,
        }

    def downgrade_hint(self) -> str | None:
        if self._tier is None:
            return None
        if self._tier.name == "sck":
            return (
                "Capturing system audio needs the Screen Recording permission "
                "(or install the free BlackHole driver for a simpler path)."
            )
        if self._tier.name == "blackhole":
            return "Capturing through the BlackHole virtual driver."
        return None
