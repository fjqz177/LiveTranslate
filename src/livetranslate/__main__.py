"""LiveTranslate entry point (the only import-order owner).

apply_cache_env() must run before torch (TORCH_HOME resolution), and on
Windows torch must be imported before PyQt6 to avoid the c10.dll conflict
(pytorch#166628). The torch-before-Qt constraint is Windows-only; keep it
platform-gated so non-Windows starts clean.
"""

import sys

from livetranslate.modeling.manager import apply_cache_env

# Set cache env BEFORE importing torch so TORCH_HOME is respected.
apply_cache_env()

if sys.platform == "win32":
    import torch  # noqa: E402, F401  # must precede PyQt6 on Windows

from livetranslate.app import main  # noqa: E402

if __name__ == "__main__":
    main()
