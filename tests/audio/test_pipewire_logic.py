"""Pure parsing/decision logic for the PipeWire/PulseAudio backend.
(pactl/parec fixture text; the live capture path is G4-verified).
"""

from livetranslate.audio.backends.pipewire import (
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
