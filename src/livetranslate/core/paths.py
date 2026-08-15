"""Repository-root path anchor.

All runtime paths (models/, logs/, transcripts/, user_settings.json,
i18n/ data, .venv/) resolve from PROJECT_ROOT instead of scattering
``Path(__file__).parent`` assumptions across modules. This keeps those
paths stable when modules move between packages.
"""

from pathlib import Path

# src/livetranslate/core/paths.py -> repository root
PROJECT_ROOT = Path(__file__).resolve().parents[3]
