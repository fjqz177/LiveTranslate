"""Update manifest handling (plan §4.9) — the cross-platform core.

Every platform's update bridge (Sparkle appcast mirror / Inno silent
reinstall / portable sidecar / AppImageUpdate) shares this logic:
fetch latest.json -> verify its Ed25519 signature -> compare versions ->
pick this platform's asset. Pure core: no Qt, no side effects beyond
an injected HTTP fetch.
"""

from __future__ import annotations

import hashlib
import json
import platform as _platform
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from packaging.version import InvalidVersion, Version

# Release manifest location (stable channel; beta lives at
# .../beta/latest.json). The public key ships in the bundle; the private
# half lives in CI secrets (scripts/sign_release.py).
UPDATE_MANIFEST_URL = (
    "https://github.com/fjqz177/LiveTranslate/releases/latest/download/latest.json"
)

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def release_public_key() -> str | None:
    """The release signing public key bundled with the app (hex).

    Dev runs read packaging/update_public.key from the repository; frozen
    builds get it collected into the bundle by the PyInstaller spec.
    """
    from livetranslate.core.paths import PROJECT_ROOT

    path = PROJECT_ROOT / "packaging" / "update_public.key"
    if path.exists():
        return path.read_text(encoding="ascii").strip()
    return None


class ManifestError(ValueError):
    """The manifest or its signature is invalid (never trust it)."""


@dataclass(frozen=True)
class UpdateInfo:
    """A validated, newer-than-current update for this platform."""

    version: str
    channel: str
    url: str
    sha256: str
    size: int
    notes: str
    min_version: str | None = None


@dataclass(frozen=True)
class UpdateCheckResult:
    """Outcome of a full fetch+verify+compare cycle."""

    kind: str  # "new" | "uptodate" | "none" | "error"
    info: UpdateInfo | None = None
    detail: str = ""


def platform_tag() -> str:
    """The manifest asset key for this machine (§4.9 assets table)."""
    if sys.platform == "win32":
        return "win32"
    machine = _platform.machine().lower()
    if sys.platform == "darwin":
        return "darwin-arm64" if machine in ("arm64", "aarch64") else "darwin-x86_64"
    if sys.platform.startswith("linux"):
        return "linux-x86_64" if machine in ("x86_64", "amd64") else f"linux-{machine}"
    return sys.platform


def verify_manifest(data: bytes, signature_hex: str, public_key_hex: str) -> dict[str, Any]:
    """Verify the Ed25519 signature over the exact manifest bytes, then
    validate the JSON shape. Raises ManifestError on any mismatch."""
    try:
        key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key_hex))
        key.verify(bytes.fromhex(signature_hex), data)
    except (InvalidSignature, ValueError) as e:
        raise ManifestError(f"signature verification failed: {e}") from e
    try:
        manifest = json.loads(data)
    except json.JSONDecodeError as e:
        raise ManifestError(f"manifest is not valid JSON: {e}") from e
    if not isinstance(manifest, dict):
        raise ManifestError("manifest must be a JSON object")
    _validate_manifest(manifest)
    return manifest


def _validate_manifest(manifest: dict[str, Any]) -> None:
    """Structural validation — reject anything malformed before use."""
    for field in ("version", "channel", "assets"):
        if field not in manifest:
            raise ManifestError(f"manifest missing field: {field}")
    if manifest["channel"] not in ("stable", "beta"):
        raise ManifestError(f"unknown channel: {manifest['channel']!r}")
    try:
        Version(str(manifest["version"]))
    except InvalidVersion as e:
        raise ManifestError(f"invalid version: {manifest['version']!r}") from e
    assets = manifest["assets"]
    if not isinstance(assets, dict) or not assets:
        raise ManifestError("assets must be a non-empty object")
    for tag, asset in assets.items():
        if not isinstance(asset, dict):
            raise ManifestError(f"asset {tag!r} must be an object")
        for field in ("url", "sha256"):
            if field not in asset:
                raise ManifestError(f"asset {tag!r} missing field: {field}")
        if not _SHA256_RE.match(str(asset["sha256"])):
            raise ManifestError(f"asset {tag!r} has a malformed sha256")
        if not str(asset["url"]).startswith("https://"):
            raise ManifestError(f"asset {tag!r} url must be https")
    if manifest.get("min_version") is not None:
        try:
            Version(str(manifest["min_version"]))
        except InvalidVersion as e:
            raise ManifestError(f"invalid min_version: {manifest['min_version']!r}") from e


def check_for_update(
    manifest: dict[str, Any],
    current_version: str,
    channel: str = "stable",
    tag: str | None = None,
) -> UpdateInfo | None:
    """Compare the (already verified) manifest against this install."""
    tag = tag or platform_tag()
    asset = manifest.get("assets", {}).get(tag)
    if asset is None:
        return None  # no artifact published for this platform
    try:
        current = Version(current_version)
        latest = Version(str(manifest["version"]))
    except InvalidVersion:
        return None
    if manifest["channel"] == "beta" and channel == "stable":
        return None  # stable users never see beta builds
    if latest <= current:
        return None
    min_version = manifest.get("min_version")
    if min_version is not None and Version(str(min_version)) > current:
        return None  # too old for in-place update; needs a manual install
    return UpdateInfo(
        version=str(manifest["version"]),
        channel=str(manifest["channel"]),
        url=str(asset["url"]),
        sha256=str(asset["sha256"]),
        size=int(asset.get("size", 0)),
        notes=str(manifest.get("notes", "")),
        min_version=str(min_version) if min_version is not None else None,
    )


def verify_sha256(path: Path, expected: str) -> bool:
    """Streaming sha256 check for downloaded artifacts (§4.9 flow)."""
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest() == expected


def download_and_unpack(info: UpdateInfo, dest_dir: Path, timeout: float = 600.0) -> Path:
    """Streaming download -> sha256 verify -> zip extract (§4.9 flow).

    Returns the staging directory; the zip is expected to contain the
    portable onedir folder (the sidecar swaps it into place)."""
    import zipfile

    staging = dest_dir / f".update-{info.version}"
    tmp_zip = dest_dir / f".update-{info.version}.zip"
    if staging.exists():
        shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True, exist_ok=True)
    try:
        with httpx.stream("GET", info.url, follow_redirects=True, timeout=timeout) as resp:
            resp.raise_for_status()
            with tmp_zip.open("wb") as f:
                for chunk in resp.iter_bytes(1024 * 1024):
                    f.write(chunk)
        if not verify_sha256(tmp_zip, info.sha256):
            raise ManifestError("downloaded file sha256 mismatch")
        with zipfile.ZipFile(tmp_zip) as zf:
            # Defense in depth (the package is already signed + sha256-
            # verified): refuse members that would escape the staging dir.
            staging_root = staging.resolve()
            for member in zf.infolist():
                path = Path(member.filename)
                if path.is_absolute() or ".." in path.parts:
                    raise ManifestError(f"unsafe path in update package: {member.filename!r}")
                target = (staging / path).resolve()
                if target != staging_root and not target.is_relative_to(staging_root):
                    raise ManifestError(f"update member escapes staging: {member.filename!r}")
            zf.extractall(staging)
    finally:
        tmp_zip.unlink(missing_ok=True)
    return staging


def fetch_and_check(
    url: str,
    public_key_hex: str,
    current_version: str,
    channel: str = "stable",
    timeout: float = 10.0,
    tag: str | None = None,
) -> UpdateCheckResult:
    """Full cycle over HTTP: manifest + detached signature, verify, compare."""
    try:
        sig_url = f"{url}.sig"
        manifest_resp = httpx.get(url, timeout=timeout, follow_redirects=True)
        if manifest_resp.status_code == 404:
            return UpdateCheckResult(kind="none", detail="manifest not published")
        manifest_resp.raise_for_status()
        sig_resp = httpx.get(sig_url, timeout=timeout, follow_redirects=True)
        if sig_resp.status_code == 404:
            return UpdateCheckResult(kind="error", detail="signature not published")
        sig_resp.raise_for_status()
        manifest = verify_manifest(manifest_resp.content, sig_resp.text.strip(), public_key_hex)
        info = check_for_update(manifest, current_version, channel, tag=tag)
        if info is None:
            return UpdateCheckResult(kind="uptodate")
        return UpdateCheckResult(kind="new", info=info)
    except ManifestError as e:
        return UpdateCheckResult(kind="error", detail=str(e))
    except httpx.HTTPError as e:
        return UpdateCheckResult(kind="error", detail=str(e))
