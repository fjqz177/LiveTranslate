"""Assemble latest.json from release artifacts (plan §4.9).

Pure builder: the release CI runs this after the matrix builds, then signs
the output with scripts/sign_release.py (UPDATE_ED25519_PRIVATE_KEY).

Usage:
  uv run scripts/build_latest_json.py --version 1.2.0 --channel stable \
      --base-url https://github.com/fjqz177/LiveTranslate/releases/download/v1.2.0 \
      --artifact dist/LiveTranslate-1.2.0-setup.exe:win32 \
      --artifact dist/LiveTranslate-portable-1.2.0.zip:win32-portable \
      --artifact dist/LiveTranslate-1.2.0-macos.dmg:darwin-arm64 \
      --artifact dist/LiveTranslate-1.2.0-x86_64.AppImage:linux-x86_64 \
      --out dist/latest.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def build_manifest(
    version: str,
    channel: str,
    base_url: str,
    artifacts: list[tuple[Path, str]],
    notes: str = "",
    min_version: str | None = None,
) -> dict:
    """One asset per platform tag; url/sha256/size filled from the files."""
    assets: dict[str, dict[str, object]] = {}
    for path, tag in artifacts:
        if not path.exists():
            raise SystemExit(f"artifact missing: {path}")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        assets[tag] = {
            "url": f"{base_url.rstrip('/')}/{path.name}",
            "sha256": digest,
            "size": path.stat().st_size,
        }
    manifest: dict[str, object] = {
        "version": version,
        "channel": channel,
        "notes": notes,
        "assets": assets,
    }
    if min_version:
        manifest["min_version"] = min_version
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="build the release manifest")
    parser.add_argument("--version", required=True)
    parser.add_argument("--channel", default="stable", choices=["stable", "beta"])
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--notes", default="")
    parser.add_argument("--min-version", default=None)
    parser.add_argument(
        "--artifact",
        action="append",
        default=[],
        metavar="PATH:TAG",
        help="repeatable; each artifact maps to one manifest asset key",
    )
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    artifacts: list[tuple[Path, str]] = []
    for entry in args.artifact:
        path_s, tag = entry.rsplit(":", 1)
        artifacts.append((Path(path_s), tag))

    manifest = build_manifest(
        args.version,
        args.channel,
        args.base_url,
        artifacts,
        notes=args.notes,
        min_version=args.min_version,
    )
    out = Path(args.out)
    out.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"manifest -> {out} ({len(manifest['assets'])} assets)")


if __name__ == "__main__":
    main()
