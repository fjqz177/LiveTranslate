"""Pure tier-selection logic for the macOS audio backend (platform-
independent; the miniaudio stream wiring itself is G3-verified)."""

from livetranslate.audio.backend import DeviceInfo
from livetranslate.audio.backends.coreaudio import (
    is_blackhole_device,
    parse_macos_version,
    select_capture_tier,
)


def _dev(name, kind="input"):
    return DeviceInfo(id=name, name=name, kind=kind, channels=2, default_rate=48000)


class TestMacOSVersion:
    def test_parse_valid(self):
        assert parse_macos_version("15.3.1") == (15, 3)
        assert parse_macos_version("14.0") == (14, 0)

    def test_parse_invalid(self):
        assert parse_macos_version("") == (0, 0)
        assert parse_macos_version("nonsense") == (0, 0)


class TestBlackHoleDetection:
    def test_names(self):
        assert is_blackhole_device("BlackHole 2ch")
        assert is_blackhole_device("BlackHole 16ch")
        assert not is_blackhole_device("MacBook Pro Microphone")


class TestTierSelection:
    def test_tap_wins_on_macos15(self):
        tier = select_capture_tier((15, 0), tap_available=True, devices=[])
        assert tier.name == "tap"

    def test_tap_requires_macos15(self):
        tier = select_capture_tier((14, 6), tap_available=True, devices=[])
        assert tier.name != "tap"

    def test_blackhole_fallback(self):
        tier = select_capture_tier(
            (13, 0), tap_available=False, devices=[_dev("BlackHole 2ch")]
        )
        assert tier.name == "blackhole"

    def test_blackhole_only_counts_inputs(self):
        # A playback device named BlackHole must not trigger the capture tier.
        tier = select_capture_tier(
            (13, 0), tap_available=False, devices=[_dev("BlackHole 2ch", kind="loopback")]
        )
        assert tier.name == "sck"

    def test_sck_last_resort(self):
        tier = select_capture_tier((13, 0), tap_available=False, devices=[])
        assert tier.name == "sck"

    def test_explanation_is_user_facing(self):
        for tier in (
            select_capture_tier((15, 0), True, []),
            select_capture_tier((13, 0), False, [_dev("BlackHole 2ch")]),
            select_capture_tier((13, 0), False, []),
        ):
            assert tier.explanation
