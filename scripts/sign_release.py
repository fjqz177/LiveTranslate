"""Sign / verify the release manifest (plan §4.9).

Format: the detached signature is the hex-encoded Ed25519 signature over
the exact latest.json bytes, written next to it as latest.json.sig. The
public key ships in packaging/update_public.key (bundled into the app by
the spec); the private half lives in packaging/.update_private.key
(gitignored) or in CI as UPDATE_ED25519_PRIVATE_KEY.

Usage:
  uv run scripts/sign_release.py generate             # new keypair -> packaging/
  uv run scripts/sign_release.py sign path/latest.json # writes path/latest.json.sig
  uv run scripts/sign_release.py verify latest.json latest.json.sig
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

PACKAGING_DIR = Path(__file__).resolve().parent.parent / "packaging"
PRIVATE_KEY_PATH = PACKAGING_DIR / ".update_private.key"
PUBLIC_KEY_PATH = PACKAGING_DIR / "update_public.key"


def _load_private_key() -> Ed25519PrivateKey:
    if PRIVATE_KEY_PATH.exists():
        key = serialization.load_pem_private_key(PRIVATE_KEY_PATH.read_bytes(), password=None)
    elif os.environ.get("UPDATE_ED25519_PRIVATE_KEY"):
        key = serialization.load_pem_private_key(
            os.environ["UPDATE_ED25519_PRIVATE_KEY"].encode(), password=None
        )
    else:
        sys.exit("no private key: generate one with --generate or set UPDATE_ED25519_PRIVATE_KEY")
    assert isinstance(key, Ed25519PrivateKey)
    return key


def generate() -> None:
    key = Ed25519PrivateKey.generate()
    public_hex = (
        key.public_key()
        .public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        .hex()
    )
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    PACKAGING_DIR.mkdir(exist_ok=True)
    PRIVATE_KEY_PATH.write_bytes(pem)
    PRIVATE_KEY_PATH.chmod(0o600)  # best effort (POSIX)
    PUBLIC_KEY_PATH.write_text(public_hex + "\n", encoding="ascii")
    print(f"public key  -> {PUBLIC_KEY_PATH}")
    print(f"private key -> {PRIVATE_KEY_PATH} (gitignored, keep secret)")


def sign(manifest_path: Path) -> None:
    key = _load_private_key()
    data = manifest_path.read_bytes()
    signature = key.sign(data).hex()
    sig_path = manifest_path.with_name(manifest_path.name + ".sig")
    sig_path.write_text(signature + "\n", encoding="ascii")
    print(f"signature -> {sig_path}")


def verify(manifest_path: Path, sig_path: Path) -> None:
    public_hex = PUBLIC_KEY_PATH.read_text(encoding="ascii").strip()
    public = Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_hex))
    public.verify(
        bytes.fromhex(sig_path.read_text(encoding="ascii").strip()),
        manifest_path.read_bytes(),
    )
    print("signature OK")


def main() -> None:
    parser = argparse.ArgumentParser(description="release manifest signing")
    parser.add_argument("command", choices=["generate", "sign", "verify"])
    parser.add_argument("paths", nargs="*")
    args = parser.parse_args()
    if args.command == "generate":
        generate()
    elif args.command == "sign":
        sign(Path(args.paths[0]))
    else:
        verify(Path(args.paths[0]), Path(args.paths[1]))


if __name__ == "__main__":
    main()
