"""Tests for the Carbon mapping tables (platform-independent; the Carbon
event-loop itself is exercised by the Phase 3 macOS acceptance checklist)."""

import pytest

from livetranslate.platform.hotkey_backends import macos as m
from livetranslate.platform.hotkeys import HotkeyCombo


class TestCarbonKeyTable:
    @pytest.mark.parametrize(
        "key", ["A", "Z", "0", "9", "P", "SPACE", "ENTER", "ESC", "F1", "F24"]
    )
    def test_default_hotkey_keys_are_mapped(self, key):
        assert key in m._CARBON_KEYS

    def test_codes_are_unique(self):
        assert len(set(m._CARBON_KEYS.values())) == len(m._CARBON_KEYS)


class TestCarbonModTable:
    def test_all_canonical_mods_mapped(self):
        for mod in ("ctrl", "alt", "shift", "super"):
            assert mod in m._CARBON_MODS

    def test_flags_are_distinct_bits(self):
        values = list(m._CARBON_MODS.values())
        for i, v in enumerate(values):
            for w in values[i + 1:]:
                assert not (v & w)


def test_combo_to_carbon_flags():
    combo = HotkeyCombo.parse("Cmd+Shift+S")
    flags = sum(m._CARBON_MODS[mod] for mod in combo.mods)
    assert flags == m._CARBON_MODS["super"] | m._CARBON_MODS["shift"]
