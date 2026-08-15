"""Tests for theme.py: the single source of truth for overlay styles."""

from livetranslate.core.theme import (
    DEFAULT_STYLE,
    PRESET_NAMES,
    STYLE_PRESETS,
    hex_to_rgba,
    migrate_style,
)


class TestHexToRgba:
    def test_basic(self):
        assert hex_to_rgba("#010203", 255) == "rgba(1,2,3,255)"

    def test_no_hash(self):
        assert hex_to_rgba("ff0000", 128) == "rgba(255,0,0,128)"

    def test_zero_opacity(self):
        assert hex_to_rgba("#000000", 0) == "rgba(0,0,0,0)"


class TestMigrateStyle:
    def test_defaults_merged(self):
        s = migrate_style({"preset": "dracula"})
        assert s["bg_color"] == DEFAULT_STYLE["bg_color"]
        assert s["preset"] == "dracula"

    def test_legacy_font_family_split(self):
        s = migrate_style({"font_family": "Consolas"})
        assert s["original_font_family"] == "Consolas"
        assert s["translation_font_family"] == "Consolas"

    def test_split_fields_not_overwritten_by_legacy_key(self):
        s = migrate_style(
            {
                "font_family": "Legacy",
                "original_font_family": "Arial",
                "translation_font_family": "Arial",
            }
        )
        assert s["original_font_family"] == "Arial"
        assert s["translation_font_family"] == "Arial"

    def test_none_input(self):
        assert migrate_style(None)["preset"] == "default"


class TestPresets:
    def test_preset_names_match_registry(self):
        assert list(STYLE_PRESETS) == PRESET_NAMES
        assert len(PRESET_NAMES) == 14  # default + transparent + compact + 11 themes

    def test_every_preset_carries_preset_key(self):
        for key, style in STYLE_PRESETS.items():
            assert style["preset"] == key, key

    def test_every_preset_has_full_field_set(self):
        for key, style in STYLE_PRESETS.items():
            assert set(DEFAULT_STYLE) <= set(style), key
