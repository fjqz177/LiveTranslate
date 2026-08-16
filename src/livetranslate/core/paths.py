"""Runtime path resolution (SelfServe P0-A4: data never leaves the app).

Frozen builds keep ALL runtime data inside the install directory:

    <install root>\app\\     onedir bundle (LiveTranslate.exe + _internal)
    <install root>\\data\\    settings.json / engines / models / transcripts / logs

Nothing is written to %APPDATA% or any other external location. The sidecar
updater swaps only <install root>\app, so data survives updates.

Dev runs keep the pre-SelfServe layout: LIVETRANSLATE_PORTABLE=1 or a
portable.ini at the repository root puts data in the repo; otherwise the
platformdirs user directories apply, with the legacy repo-root models/
fallback so an old checkout never forces a multi-GB model move.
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


def _explicit_data_root() -> Path | None:
    """Where ALL runtime data lives; None means "platform dirs" (dev only).

    Priority:
    1. LIVETRANSLATE_PORTABLE_DIR — explicit override (CI smoke runs).
    2. Frozen: <install root>\\data — data always lives with the app.
    3. Dev: LIVETRANSLATE_PORTABLE=1 or portable.ini at the repo root.
    """
    env_dir = os.environ.get("LIVETRANSLATE_PORTABLE_DIR", "").strip()
    if env_dir:
        return Path(env_dir)
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent.parent / "data"
    env = os.environ.get("LIVETRANSLATE_PORTABLE", "").strip().lower()
    if env in ("1", "true", "yes", "on"):
        return PROJECT_ROOT
    if (PROJECT_ROOT / "portable.ini").exists():
        return PROJECT_ROOT
    return None


DATA_ROOT = _explicit_data_root()

if DATA_ROOT is not None:
    CONFIG_DIR = DATA_ROOT
    DATA_DIR = DATA_ROOT
    LOG_DIR = DATA_ROOT / "logs"
else:
    CONFIG_DIR = Path(platformdirs.user_config_dir(APP_NAME, appauthor=False))
    DATA_DIR = Path(platformdirs.user_data_dir(APP_NAME, appauthor=False))
    LOG_DIR = Path(platformdirs.user_log_dir(APP_NAME, appauthor=False))

SETTINGS_FILE = CONFIG_DIR / "settings.json"


def models_dir() -> Path:
    """Model cache root: install-tree data/ in frozen mode, the legacy repo
    models/ dir in dev checkouts that have one, platform data dir otherwise."""
    if DATA_ROOT is not None:
        return DATA_ROOT / "models"
    legacy = PROJECT_ROOT / "models"
    if legacy.exists():
        return legacy
    return DATA_DIR / "models"


def transcripts_dir() -> Path:
    return DATA_DIR / "transcripts"


def is_portable() -> bool:
    """True when all data lives alongside the app (always for frozen builds)."""
    return DATA_ROOT is not None
