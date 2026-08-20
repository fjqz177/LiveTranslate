"""Pure parsing/decision logic for the PipeWire/PulseAudio backend.
(pactl/parec fixture text; the live capture path is G4-verified).
"""

import queue
import threading
import time

import numpy as np

from livetranslate.audio.backends.pipewire import (
    PipeWireBackend,
    default_monitor_source,
    parse_pactl_short_lines,
)

SINKS = (
    "0\talsa_output.pci-0000_00_1f.3.analog-stereo\tmodule-alsa-card.c\ts16le 2ch 44100Hz\tSUSPENDED",
    "1\talsa_output.usb-0b0e_Jabra.analog-stereo\tmodule-alsa-card.c\ts16le 2ch 48000Hz\tRUNNING",
)
SOURCES = (
    "0\talsa_output.pci-0000_00_1f.3.analog-stereo.monitor\tmodule-alsa-card.c\ts16le 2ch 44100Hz\tIDLE",
    "1\talsa_output.usb-0b0e_Jabra.analog-stereo.monitor\tmodule-alsa-card.c\ts16le 2ch 48000Hz\tRUNNING",
    "2\talsa_input.usb-0b0e_Jabra.analog-stereo\tmodule-alsa-card.c\ts16le 2ch 48000Hz\tRUNNING",
)


class TestParse:
    def test_sinks(self):
        devices = parse_pactl_short_lines("\n".join(SINKS))
        assert [d.name for d in devices] == [
            "alsa_output.pci-0000_00_1f.3.analog-stereo",
            "alsa_output.usb-0b0e_Jabra.analog-stereo",
        ]
        assert devices[0].running is False
        assert devices[1].running is True

    def test_monitor_detection(self):
        sources = parse_pactl_short_lines("\n".join(SOURCES))
        assert [s.is_monitor for s in sources] == [True, True, False]

    def test_blank_lines_are_skipped(self):
        assert parse_pactl_short_lines("\n\n" + "\n".join(SINKS)) == parse_pactl_short_lines(
            "\n".join(SINKS)
        )


class TestDefaultMonitor:
    def test_running_sink_wins(self):
        sinks = parse_pactl_short_lines("\n".join(SINKS))
        sources = parse_pactl_short_lines("\n".join(SOURCES))
        assert (
            default_monitor_source(sinks, sources)
            == "alsa_output.usb-0b0e_Jabra.analog-stereo.monitor"
        )

    def test_first_sink_fallback_when_none_running(self):
        sinks = parse_pactl_short_lines("\n".join(SINKS).replace("RUNNING", "SUSPENDED"))
        sources = parse_pactl_short_lines("\n".join(SOURCES))
        assert (
            default_monitor_source(sinks, sources)
            == "alsa_output.pci-0000_00_1f.3.analog-stereo.monitor"
        )

    def test_alias_wins_when_present(self):
        alias = "9\t@DEFAULT_SINK@.monitor\tmodule.c\ts16le 2ch 48000Hz\tRUNNING"
        sources = parse_pactl_short_lines("\n".join(SOURCES) + "\n" + alias)
        assert (
            default_monitor_source(parse_pactl_short_lines("\n".join(SINKS)), sources)
            == "@DEFAULT_SINK@.monitor"
        )

    def test_no_monitor_returns_none(self):
        assert default_monitor_source([], []) is None


class _FakeStream:
    """stdout-like object: items are data bytes or None (= EOF)."""

    def __init__(self, items):
        self._items = list(items)

    def read(self, _n):
        if not self._items:
            return b""
        item = self._items.pop(0)
        return item if item is not None else b""


class _FakeProc:
    def __init__(self, stream, rc=1):
        self.stdout = stream
        self._rc = rc

    def poll(self):
        return self._rc

    def terminate(self):
        pass

    def wait(self, timeout=None):
        return self._rc

    def kill(self):
        pass


def _backend_with_fake_procs(procs, attempts=3, backoff=(0.01, 0.01, 0.01)):
    """Backend whose _start_proc installs the next fake proc; the read loop
    runs on a real thread."""
    backend = PipeWireBackend()
    backend._running = True  # the read loop only runs while capturing
    backend._RESTART_ATTEMPTS = attempts
    backend._RESTART_BACKOFF = backoff
    backend._device_id = "@DEFAULT_SINK@.monitor"
    backend._sample_rate = 16000
    backend._chunk_ms = 32
    backend._chunk_bytes = 640  # 32ms @ 16k mono float32

    def _install():
        proc = procs.pop(0)
        backend._proc = proc
        return proc

    backend._start_proc = _install
    backend._start_proc()  # install the first proc, exactly like start() does
    return backend


class _InfiniteSilence:
    """stdout that keeps delivering silence — a healthy capture stream."""

    def __init__(self, size=640):
        self._data = b"\x00" * size

    def read(self, _n):
        return self._data


class TestPipeWireRestart:
    """AUD-3: parec death must not end capture silently — the read loop
    restarts the process with backoff, then escalates via the fatal hook."""

    def test_read_loop_restarts_after_exit(self):
        audio = b"\x00" * 640
        procs = [
            _FakeProc(_FakeStream([None]), rc=1),  # dies immediately
            _FakeProc(_FakeStream([audio]), rc=1),  # delivers one chunk...
            _FakeProc(_InfiniteSilence(), rc=1),  # ...then stays healthy
        ]
        backend = _backend_with_fake_procs(procs, attempts=2, backoff=(0.01, 0.01))
        fatal = []
        backend.set_fatal_error_cb(fatal.append)

        thread = threading.Thread(target=backend._read_loop, daemon=True)
        thread.start()
        deadline = time.monotonic() + 5
        while backend._queue.empty() and time.monotonic() < deadline:
            time.sleep(0.01)
        backend._running = False
        thread.join(timeout=2)

        assert not fatal, "restart succeeded, fatal must not fire"
        chunk, _ = backend._queue.get_nowait()
        assert len(chunk) == 160

    def test_read_loop_escalates_after_budget(self):
        procs = [_FakeProc(_FakeStream([None]), rc=1) for _ in range(3)]
        backend = _backend_with_fake_procs(procs, attempts=2, backoff=(0.01, 0.01))
        fatal = []
        backend.set_fatal_error_cb(fatal.append)

        thread = threading.Thread(target=backend._read_loop, daemon=True)
        thread.start()
        deadline = time.monotonic() + 5
        while not fatal and time.monotonic() < deadline:
            time.sleep(0.01)
        thread.join(timeout=2)

        assert fatal, "fatal callback must fire after the restart budget"
        assert "capture disabled" in backend._last_error
        assert "restart" in fatal[0]

    def test_queue_full_drops_oldest(self):
        """NEW-3: same drop-oldest discipline as the other backends."""
        backend = PipeWireBackend()
        backend._queue = queue.Queue(maxsize=2)
        backend._queue.put_nowait((np.zeros(10, dtype=np.float32), None))
        backend._queue.put_nowait((np.zeros(20, dtype=np.float32), None))

        backend._enqueue_chunk(np.zeros(160, dtype=np.float32))

        items = [backend._queue.get_nowait() for _ in range(2)]
        # Oldest (len 10) was dropped; the fresh 160-sample chunk survived.
        assert items[0][0].shape == (20,)
        assert items[1][0].shape == (160,)
