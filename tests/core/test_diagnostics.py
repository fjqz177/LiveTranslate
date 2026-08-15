"""Tests for diagnostics collection and redaction."""

from pathlib import Path

from livetranslate.core.diagnostics import (
    collect_summary,
    redact_dict,
    redact_text,
    write_redacted_zip,
)


class TestRedactText:
    def test_api_keys_masked(self):
        out = redact_text("key sk-abcdef123456 sent to https://api.example.com")
        assert "sk-abcdef123456" not in out
        assert "***" in out

    def test_windows_user_paths_collapsed(self):
        out = redact_text(r"loaded from C:\Users\zhangsan\models\x")
        assert "zhangsan" not in out
        assert "<user>/..." in out

    def test_mac_user_paths_collapsed(self):
        out = redact_text(r"loaded from /Users/lisi/models/x")
        assert "lisi" not in out
        assert "<user>/..." in out

    def test_plain_text_untouched(self):
        assert redact_text("pipeline started") == "pipeline started"


class TestRedactDict:
    def test_secret_keys_masked(self):
        out = redact_dict({"api_key": "sk-1234567890", "name": "deepseek"})
        assert out["api_key"].endswith("***")
        assert out["name"] == "deepseek"

    def test_nested(self):
        out = redact_dict({"models": [{"api_key": "secret", "name": "m"}]})
        assert out["models"][0]["api_key"].endswith("***")

    def test_non_string_values_untouched(self):
        out = redact_dict({"api_key": 42, "n": 1})
        assert out == {"api_key": 42, "n": 1}


class TestSummary:
    def test_minimal_summary(self, monkeypatch):
        monkeypatch.setattr("livetranslate.core.diagnostics.LOG_DIR", Path("/nonexistent"))
        summary = collect_summary(
            platform="win32", accelerator=None, audio_diag=None, hotkey_status=None
        )
        assert summary["app"] == "LiveTranslate"
        assert summary["platform"] == "win32"
        assert summary["engine"] == "unset"


class TestRedactedZip:
    def test_zip_contains_summary(self, tmp_path, monkeypatch):
        monkeypatch.setattr("livetranslate.core.diagnostics.LOG_DIR", Path("/nonexistent"))
        out = tmp_path / "diag.zip"
        report = write_redacted_zip(out)
        assert out.exists()
        assert report["files"] == 1  # summary.json only
        assert report["size_bytes"] > 0

    def test_subtitle_included_only_on_opt_in(self, tmp_path, monkeypatch):
        monkeypatch.setattr("livetranslate.core.diagnostics.LOG_DIR", Path("/nonexistent"))
        out = tmp_path / "diag.zip"
        report = write_redacted_zip(out, include_recent_subtitle=True, recent_subtitle="hello")
        assert report["files"] == 2
