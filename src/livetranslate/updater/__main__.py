"""Standalone sidecar entry (frozen as update_sidecar.exe)."""

from livetranslate.updater.swap import main

if __name__ == "__main__":
    raise SystemExit(main())
