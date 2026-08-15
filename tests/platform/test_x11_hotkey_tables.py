"""Tests for the X11 keysym/modifier tables (platform-independent; the
X event loop is exercised by the Phase 4 Linux acceptance checklist)."""

import pytest

from livetranslate.platform.hotkey_backends import x11 as x
from livetranslate.platform.hotkeys import HotkeyCombo


class TestX11KeysymTable:
    @pytest.mark.parametrize(
        "key", ["A", "Z", "0", "9", "P", "SPACE", "ENTER", "ESC", "F1", "F24"]
    )
    def test_default_hotkey_keys_are_mapped(self, key):
        assert key in x._XK_KEYS

    def test_keysyms_are_unique(self):
        assert len(set(x._XK_KEYS.values())) == len(x._XK_KEYS)


class TestX11ModTable:
    def test_all_canonical_mods_mapped(self):
        for mod in ("ctrl", "alt", "shift", "super"):
            assert mod in x._X_MODS

    def test_masks_are_distinct_bits(self):
        values = list(x._X_MODS.values())
        for i, v in enumerate(values):
            for w in values[i + 1:]:
                assert not (v & w)


def test_combo_to_x11_mask():
    combo = HotkeyCombo.parse("Ctrl+Alt+P")
    assert x.X11HotkeyBackend._combo_to_mask(combo) == 0x4 | 0x8


def test_lock_variants_cover_none_and_both():
    assert x._LOCK_VARIANTS[0] == 0
    assert len(set(x._LOCK_VARIANTS)) == 4
    both = x._LOCK_MASK | x._MOD2_MASK
    assert both in x._LOCK_VARIANTS
