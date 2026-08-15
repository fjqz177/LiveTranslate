"""Runtime path resolution: platform user directories with an opt-in
portable mode and automatic legacy-layout fallback.

Layered rules (highest priority first):

1. Portable mode: LIVETRANSLATE_PORTABLE=1 or a portable.ini next to the
   executable (frozen) / at the repository root (dev). All data lives next
   to the application, exactly like the pre-rewrite green layout.
2. Platform directories (platformdirs): settings.json in the user config
   dir, models/transcripts in the user data dir, logs in the user log dir.
3. Legacy fallback (models only): a pre-rewrite install that kept its
   models/ directory at the repository root keeps using it, so the rewrite
   never forces a multi-GB model move.
"""

import os
import sys
from pathlib import Path

import platformdirs

APP_NAME = "LiveTranslate"


def _project_root() -> Path:
    """Shipped-resource anchor: bundle dir in frozen builds (the spec
    collects i18n/, config.yaml and assets/icons into _MEIPASS), the
    repository root in source runs."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    # src/livetranslate/core/paths.py -> repository root
    return Path(__file__).resolve().parents[3]


PROJECT_ROOT = _project_root()


def _exe_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return PROJECT_ROOT


def _portable_anchor() -> Path | None:
    # Explicit data-root override (CI smoke runs); highest priority.
    env_dir = os.environ.get("LIVETRANSLATE_PORTABLE_DIR", "").strip()
    if env_dir:
        return Path(env_dir)
    env = os.environ.get("LIVETRANSLATE_PORTABLE", "").strip().lower()
    if env in ("1", "true", "yes", "on"):
        return _exe_dir()
    if (_exe_dir() / "portable.ini").exists():
        return _exe_dir()
    return None


_PORTABLE = _portable_anchor()

CONFIG_DIR = _PORTABLE or Path(platformdirs.user_config_dir(APP_NAME, appauthor=False))
DATA_DIR = _PORTABLE or Path(platformdirs.user_data_dir(APP_NAME, appauthor=False))
LOG_DIR = _PORTABLE or Path(platformdirs.user_log_dir(APP_NAME, appauthor=False))

SETTINGS_FILE = CONFIG_DIR / "settings.json"


def models_dir() -> Path:
    """Model cache root.

    Legacy installs (models/ at the repository root, pre-rewrite layout)
    keep their cache in place; fresh installs get the platform data dir.
    """
    if _PORTABLE is not None:
        return _PORTABLE / "models"
    # The legacy repo-root models/ fallback is a dev-migration rule; frozen
    # installs must never write models into the bundle (_MEIPASS).
    if not getattr(sys, "frozen", False):
        legacy = PROJECT_ROOT / "models"
        if legacy.exists():
            return legacy
    return DATA_DIR / "models"


def transcripts_dir() -> Path:
    return DATA_DIR / "transcripts"


def is_portable() -> bool:
    return _PORTABLE is not None
