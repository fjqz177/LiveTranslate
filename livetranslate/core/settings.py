"""Pure settings persistence — no Qt.

SettingsStore (the Qt signal wrapper) lives in
livetranslate.ui.settings_bridge; this module only owns file I/O, the
canonical SETTINGS_FILE location and the migration-aware entry points used
by the app entry point and dialogs.
"""

import json
import logging
from pathlib import Path

from livetranslate.core.paths import PROJECT_ROOT
from livetranslate.modeling.registry import migrate_funasr_settings

log = logging.getLogger("LiveTranslate.Settings")

# Canonical location of the user settings file.
SETTINGS_FILE = PROJECT_ROOT / "user_settings.json"


def load_settings_from(path: Path) -> dict | None:
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        log.warning(f"Failed to load settings from {path}: {e}")
    return None


def save_settings_to(path: Path, settings: dict):
    try:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(settings, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        tmp.replace(path)
        log.info(f"Settings saved to {path}")
    except Exception as e:
        log.warning(f"Failed to save settings to {path}: {e}")


def load_user_settings() -> dict | None:
    """Load user_settings.json with legacy funasr settings migration applied.

    Returns None when the file is missing or unreadable. Entry points
    (main.py, dialogs.py) use this instead of reaching into control_panel's
    module-level helpers.
    """
    data = load_settings_from(SETTINGS_FILE)
    if data is not None:
        migrate_funasr_settings(data)
        log.info(f"Loaded saved settings from {SETTINGS_FILE}")
    return data


def save_user_settings(settings: dict):
    """Persist the user settings dict atomically to user_settings.json."""
    save_settings_to(SETTINGS_FILE, settings)
