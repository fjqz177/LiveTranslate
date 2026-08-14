"""Tests for torch_env.py variant validation."""

import pytest

from livetranslate.core.torch_env import (
    check_variant,
    read_recorded_variant,
    variant_matches,
)


class TestVariantMatches:
    @pytest.mark.parametrize(
        "recorded,cuda,expected",
        [
            ("cu126", "12.6", True),
            ("cu126", "12.8", False),  # silently reinstalled as another variant
            ("cu128", "12.8", True),
            ("cu128", "12.6", False),
            ("cpu", None, True),
            ("cpu", "12.6", False),  # GPU build installed while CPU recorded
            ("cu126", None, False),  # CPU-only torch installed while CUDA recorded
            (None, None, False),  # marker missing
            ("bogus", "12.6", False),
        ],
    )
    def test_variant_matches(self, recorded, cuda, expected):
        assert variant_matches(recorded, cuda) is expected


class TestReadRecordedVariant:
    def test_reads_marker(self, tmp_path):
        marker = tmp_path / ".torch-index"
        marker.write_text("cu128\n", encoding="ascii")
        assert read_recorded_variant(marker) == "cu128"

    def test_missing_marker_returns_none(self, tmp_path):
        assert read_recorded_variant(tmp_path / "nope") is None

    def test_empty_marker_returns_none(self, tmp_path):
        marker = tmp_path / ".torch-index"
        marker.write_text("", encoding="ascii")
        assert read_recorded_variant(marker) is None


class TestCheckVariant:
    def test_check_variant_uses_marker_and_torch(self, tmp_path, monkeypatch):
        marker = tmp_path / ".torch-index"
        marker.write_text("cu126", encoding="ascii")
        monkeypatch.setattr(
            "livetranslate.core.torch_env.installed_cuda_version", lambda: "12.6"
        )
        recorded, cuda, ok = check_variant(marker_path=marker)
        assert (recorded, cuda, ok) == ("cu126", "12.6", True)

    def test_check_variant_detects_mismatch(self, tmp_path, monkeypatch):
        marker = tmp_path / ".torch-index"
        marker.write_text("cu126", encoding="ascii")
        monkeypatch.setattr(
            "livetranslate.core.torch_env.installed_cuda_version", lambda: None
        )
        _, _, ok = check_variant(marker_path=marker)
        assert ok is False


def test_marker_default_path_lives_inside_project_venv():
    # The default marker path must stay inside the venv, mirroring the
    # install.ps1 / bootstrap.ps1 writers.
    from livetranslate.core import torch_env
    from livetranslate.core.paths import PROJECT_ROOT

    assert torch_env.DEFAULT_MARKER_PATH == PROJECT_ROOT / ".venv" / ".torch-index"
