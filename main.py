"""
LiveTranslate - Phase 0 Prototype (entry shim).

The import-order constraints live here, at the only entry point:
apply_cache_env() must run before torch (TORCH_HOME resolution), and
torch must be imported before PyQt6 (DLL conflicts on Windows). Every
launcher (`uv run main.py`, start.bat, release templates) goes through
this file; the application itself lives in livetranslate.app.
"""

from livetranslate.modeling.manager import apply_cache_env

# Set cache env BEFORE importing torch so TORCH_HOME is respected
apply_cache_env()

# torch must be imported before PyQt6 to avoid DLL conflicts on Windows
import torch  # noqa: E402, F401

from livetranslate.app import main  # noqa: E402  # must follow the torch import

if __name__ == "__main__":
    main()
