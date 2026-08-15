"""Assemble the portable zip (plan §4.9 Windows 便携版).

Layout inside the zip:
    start.cmd                 portable launcher (only surviving launcher)
    portable.ini              marker: keeps all data next to the app
    tools/update_sidecar.exe  in-place updater (stop -> swap -> restart)
    LiveTranslate/…           the onedir build (dist/LiveTranslate)

Usage:  uv run scripts/build_portable.py [--version 0.1.0]
Output: dist/LiveTranslate-portable-<version>.zip  (+ sha256 next to it)
"""

from __future__ import annotations

import argparse
import hashlib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"


def _zip_dir(zf: zipfile.ZipFile, src: Path, arc_prefix: str) -> None:
    for path in sorted(src.rglob("*")):
        if path.is_file():
            zf.write(path, f"{arc_prefix}/{path.relative_to(src).as_posix()}")


def build(version: str) -> Path:
    app_dir = DIST / "LiveTranslate"
    sidecar = DIST / "update_sidecar.exe"  # onefile build lands in dist/
    if not (app_dir / "LiveTranslate.exe").exists():
        raise SystemExit(f"missing {app_dir}/LiveTranslate.exe — build the app spec first")
    if not sidecar.exists():
        raise SystemExit(f"missing {sidecar} — build the sidecar spec first")

    out = DIST / f"LiveTranslate-portable-{version}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        zf.writestr("start.cmd", (ROOT / "packaging" / "portable" / "start.cmd").read_bytes())
        zf.writestr("portable.ini", b"")
        zf.write(sidecar, "tools/update_sidecar.exe")
        _zip_dir(zf, app_dir, "LiveTranslate")

    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    (out.parent / f"{out.name}.sha256").write_text(digest + "\n", encoding="ascii")
    size_mb = out.stat().st_size / 1024 / 1024
    print(f"{out}  ({size_mb:.1f} MB, sha256 {digest})")
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", default="0.1.0")
    args = parser.parse_args()
    build(args.version)


if __name__ == "__main__":
    main()
