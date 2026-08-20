"""Diagnostics collection and redacted report packaging (pure, no Qt).

The diagnostics panel renders collect_summary(); the log window offers
write_redacted_zip() which enforces the privacy rules from the plan
(API keys/paths masked, transcript content excluded by default).
"""

from __future__ import annotations

import json
import re
import zipfile
from datetime import datetime
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pathlib import Path

from livetranslate.core.paths import LOG_DIR

_SECRET_KEYS = ("api_key", "apikey", "key", "token", "password", "authorization")
_SECRET_VALUE_RE = re.compile(r"sk-[A-Za-z0-9_-]{6,}|Bearer\s+[A-Za-z0-9._-]{6,}")
_WIN_PATH_RE = re.compile(r'[A-Za-z]:\\(?:Users|Documents and Settings)\\[^"\'\s]*')
_MAC_PATH_RE = re.compile(r"/Users/[^/\"'\s]*")
# SEC-1 defense in depth: strip transcript content from log lines, both the
# legacy full-content INFO format and the opt-in "… content:" lines. The
# privacy promise ("transcript content excluded by default") is enforced at
# the pipeline call site; this regex guarantees old/edge logs never leak
# speech or translation text into a diagnostics bundle.
_TRANSCRIPT_LINE_RE = re.compile(
    r"(ASR \[[^\]]*\] \([^)]*(?:, interim)?\):|Translate \(\d+ms\):|"
    r"Extra translate \[[^\]]*\]:|ASR content:|ASR interim content:|"
    r"Translate content:|Extra translate content:) .*"
)


def redact_text(text: str) -> str:
    """Mask secrets and collapse user paths to placeholders."""
    masked = _SECRET_VALUE_RE.sub("***", text)
    masked = _WIN_PATH_RE.sub("<user>/...", masked)
    masked = _MAC_PATH_RE.sub("<user>/...", masked)
    return _TRANSCRIPT_LINE_RE.sub(lambda m: m.group(1) + " ***", masked)


def redact_dict(data: dict[str, Any]) -> dict[str, Any]:
    """Mask values whose keys look like secrets (recursive)."""
    out: dict[str, Any] = {}
    for key, value in data.items():
        if any(secret in key.lower() for secret in _SECRET_KEYS) and isinstance(value, str):
            out[key] = value[:4] + "***" if value else value
        elif isinstance(value, dict):
            out[key] = redact_dict(value)
        elif isinstance(value, list):
            out[key] = [redact_dict(item) if isinstance(item, dict) else item for item in value]
        else:
            out[key] = value
    return out


def collect_summary(
    *,
    platform: str,
    accelerator: Any,
    audio_diag: dict[str, object] | None,
    hotkey_status: dict[str, str] | None,
    permission: Any | None = None,
    engine_id: str = "",
    settings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Assemble the diagnostics summary (rendered by the panel, copied
    into issues). All values are display-ready strings.
    """
    summary: dict[str, Any] = {
        "app": "LiveTranslate",
        "version": "dev",
        "platform": platform,
        "accelerator": accelerator.display if accelerator is not None else "unknown",
        "engine": engine_id or "unset",
        "audio": audio_diag or "unavailable",
        "hotkeys": hotkey_status or {},
    }
    if permission is not None:
        summary["permissions"] = {
            "microphone": permission.microphone(),
            "screen_recording": permission.screen_recording(),
            "accessibility": permission.accessibility(),
        }
    if settings is not None:
        summary["settings"] = redact_dict(settings)
    return summary


def write_redacted_zip(
    out_path: Path,
    *,
    include_recent_subtitle: bool = False,
    recent_subtitle: str | None = None,
) -> dict[str, int]:
    """Package logs (redacted) + summary into out_path.

    Transcript content is excluded unless the user opts in with a single
    recent subtitle line (include_recent_subtitle=True). Returns the file
    count inside the archive.
    """
    summary = collect_summary(
        platform="",
        accelerator=None,
        audio_diag=None,
        hotkey_status=None,
    )
    files = 0
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "summary.json",
            json.dumps(summary, ensure_ascii=False, indent=2),
        )
        files += 1
        log_files = sorted(LOG_DIR.glob("*.log"))[-3:] if LOG_DIR.is_dir() else []
        for log_file in log_files:
            raw = log_file.read_text(encoding="utf-8", errors="replace")
            zf.writestr(f"logs/{log_file.name}", redact_text(raw))
            files += 1
        if include_recent_subtitle and recent_subtitle:
            zf.writestr("recent-subtitle.txt", redact_text(recent_subtitle))
            files += 1
    return {"files": files, "size_bytes": out_path.stat().st_size}


def session_id() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")
