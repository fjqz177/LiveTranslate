"""Linux audio backend: PipeWire/PulseAudio via pactl + parec (Phase 4).

No third-party binding required: device enumeration parses
pactl list short sinks/sources and capture streams the default sink's
monitor source through parec (float32le mono 16 kHz). Both tools ship
with PipeWire (pipewire-pulse) and PulseAudio alike, which is exactly why
the one backend covers both sessions. G4-verified on real hardware.

Pure parsing lives in module functions (unit-tested against fixture
output); the subprocess plumbing is isolated in _ParecCapture.
"""

from __future__ import annotations

import contextlib
import logging
import queue
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from livetranslate.audio.backend import DeviceInfo

if TYPE_CHECKING:
    from collections.abc import Callable

log = logging.getLogger("LiveTranslate.Audio")

_RUNNING_MARK = "RUNNING"


@dataclass(frozen=True)
class PulseDevice:
    """One pactl list entry (name, state, sample spec)."""

    name: str
    running: bool
    is_monitor: bool


def parse_pactl_short_lines(output: str) -> list[PulseDevice]:
    """Parse "pactl list short <sinks|sources>" text."""
    devices: list[PulseDevice] = []
    for line in output.splitlines():
        parts = line.split(chr(9))
        if len(parts) < 3 or not parts[1].strip():
            continue
        name = parts[1].strip()
        # pactl short format: index, name, driver, sample-spec, state
        state = parts[4].strip() if len(parts) > 4 else ""
        devices.append(
            PulseDevice(
                name=name,
                running=state == _RUNNING_MARK,
                is_monitor=name.endswith(".monitor"),
            )
        )
    return devices


def default_monitor_source(sinks: list[PulseDevice], sources: list[PulseDevice]) -> str | None:
    """The monitor source of the current default sink.

    The default sink is the RUNNING one (fallback: first non-monitor sink);
    its monitor is the source named <sink>.monitor, or the explicit
    @DEFAULT_SINK@.monitor alias when present.
    """
    alias = next((s.name for s in sources if s.name == "@DEFAULT_SINK@.monitor"), None)
    if alias:
        return alias
    default_sink = next((s for s in sinks if s.running), None)
    if default_sink is None:
        default_sink = next((s for s in sinks if not s.is_monitor), None)
    if default_sink is None:
        return None
    wanted = f"{default_sink.name}.monitor"
    match = next((s.name for s in sources if s.name == wanted), None)
    if match:
        return match
    # Fallback: any monitor source.
    return next((s.name for s in sources if s.is_monitor), None)


def _pactl(*args: str) -> str:
    proc = subprocess.run(
        ["pactl", *args],
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=5,
        check=False,
    )
    return proc.stdout or ""


class PipeWireBackend:
    """AudioBackend over PipeWire/PulseAudio (parec subprocess capture)."""

    name = "pipewire"

    # AUD-3: parec died -> restart with backoff; after this many attempts the
    # capture is declared dead and the fatal callback fires (no silent death).
    _RESTART_ATTEMPTS = 5
    _RESTART_BACKOFF = (1.0, 2.0, 4.0, 4.0, 4.0)

    def __init__(self, on_fatal_error: Callable[[str], None] | None = None) -> None:
        self._sample_rate = 16000
        self._chunk_ms = 32
        self._running = False
        self._device_id: str | None = None
        self._mic_id: str | None = None
        self._queue: queue.Queue[tuple[np.ndarray, float | None]] = queue.Queue(maxsize=100)
        self._proc: subprocess.Popen | None = None
        self._read_thread: threading.Thread | None = None
        self._last_error: str | None = None
        self._lock = threading.Lock()
        self._on_fatal_error: Callable[[str], None] | None = on_fatal_error

    def set_fatal_error_cb(self, callback: Callable[[str], None] | None) -> None:
        """Wire a user-facing escalation channel (AUD-3): called from the
        read thread after the restart budget is exhausted."""
        self._on_fatal_error = callback

    @property
    def device_id(self) -> str | None:
        return self._device_id

    def _available(self) -> bool:
        return shutil.which("pactl") is not None and shutil.which("parec") is not None

    def list_outputs(self) -> list[DeviceInfo]:
        if not self._available():
            return []
        sinks = parse_pactl_short_lines(_pactl("list", "short", "sinks"))
        return [
            DeviceInfo(
                id=s.name,
                name=s.name,
                kind="loopback",
                channels=2,
                default_rate=48000,
                is_default=s.running,
            )
            for s in sinks
        ]

    def list_inputs(self) -> list[DeviceInfo]:
        if not self._available():
            return []
        sources = parse_pactl_short_lines(_pactl("list", "short", "sources"))
        return [
            DeviceInfo(
                id=s.name,
                name=s.name,
                kind="input",
                channels=1,
                default_rate=48000,
                is_default=s.running,
            )
            for s in sources
        ]

    def start(
        self,
        device_id: str | None = None,
        mic_id: str | None = None,
        sample_rate: int = 16000,
        chunk_ms: int = 32,
    ) -> None:
        self._sample_rate = sample_rate
        self._chunk_ms = chunk_ms
        self._mic_id = mic_id
        if not self._available():
            self._last_error = "pactl/parec not found (PipeWire/PulseAudio required)"
            log.error(self._last_error)
            return
        if device_id is None:
            sinks = parse_pactl_short_lines(_pactl("list", "short", "sinks"))
            sources = parse_pactl_short_lines(_pactl("list", "short", "sources"))
            device_id = default_monitor_source(sinks, sources)
            if device_id is None:
                self._last_error = "no PulseAudio/PipeWire monitor source found"
                log.error(self._last_error)
                return
        self._device_id = device_id
        self._spawn_parec()
        self._running = True
        log.info(f"PipeWire capture started: {device_id}")

    def _start_proc(self) -> None:
        n_samples = int(self._sample_rate * self._chunk_ms / 1000)
        chunk_bytes = n_samples * 4  # float32le mono
        cmd = [
            "parec",
            "--device",
            self._device_id or "@DEFAULT_SINK@.monitor",
            "--format",
            "float32le",
            "--rate",
            str(self._sample_rate),
            "--channels",
            "1",
        ]
        self._proc = subprocess.Popen(  # fixed argv, no shell
            cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
        )
        self._chunk_bytes = chunk_bytes

    def _spawn_parec(self) -> None:
        self._start_proc()
        self._read_thread = threading.Thread(target=self._read_loop, daemon=True)
        self._read_thread.start()

    def _enqueue_chunk(self, chunk: np.ndarray) -> None:
        """NEW-3: drop-oldest discipline, shared with the WASAPI/coreaudio
        backends — the freshest audio always wins, capture never stalls."""
        if self._queue.full():
            with contextlib.suppress(queue.Empty):
                self._queue.get_nowait()
        with contextlib.suppress(queue.Full):
            self._queue.put_nowait((chunk, None))

    def _read_loop(self) -> None:
        # AUD-3: parec exiting used to end the capture forever (read_chunk
        # returned None silently). Now the loop restarts the process with
        # backoff and escalates via the fatal callback when the budget is
        # exhausted — detect → degrade → guide, never silent death.
        attempts = 0
        while self._running and self._proc is not None:
            data = self._proc.stdout.read(self._chunk_bytes)
            if data:
                attempts = 0  # healthy read resets the restart budget
                self._enqueue_chunk(np.frombuffer(data, dtype=np.float32).copy())
                continue
            rc = self._proc.poll() if self._proc is not None else None
            if attempts >= self._RESTART_ATTEMPTS:
                self._last_error = (
                    f"parec exited ({rc}) after {attempts} restart attempts; "
                    "capture disabled — restart the app or switch the audio "
                    "device to recover"
                )
                log.error(self._last_error)
                if self._on_fatal_error:
                    try:
                        self._on_fatal_error(self._last_error)
                    except Exception:
                        log.exception("fatal-error callback failed")
                return
            attempts += 1
            delay = self._RESTART_BACKOFF[min(attempts, len(self._RESTART_BACKOFF)) - 1]
            log.warning(
                f"parec exited ({rc}); restarting in {delay:.0f}s (attempt {attempts}/"
                f"{self._RESTART_ATTEMPTS})"
            )
            time.sleep(delay)
            if not self._running:
                return
            with self._lock:
                self._kill_proc()
                self._start_proc()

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
            self._kill_proc()
            self._spawn_parec()

    def _kill_proc(self) -> None:
        if self._proc is not None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self._proc.kill()
            self._proc = None

    def stop(self) -> None:
        self._running = False
        with self._lock:
            self._kill_proc()
        if self._read_thread is not None:
            self._read_thread.join(timeout=2)
            self._read_thread = None

    def diagnostics(self) -> dict[str, object]:
        return {
            "backend": self.name,
            "device": self._device_id,
            "rate": self._sample_rate,
            "status": "running" if self._running else "stopped",
            "last_error": self._last_error,
        }

    def downgrade_hint(self) -> str | None:
        if self._last_error:
            return self._last_error
        return None
