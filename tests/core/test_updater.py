"""Update manifest core tests (plan §4.9): sign/verify, structure
validation, version comparison, channel and platform selection.
"""

from __future__ import annotations

import json

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from livetranslate.core.updater import (
    ManifestError,
    UpdateInfo,
    check_for_update,
    fetch_and_check,
    platform_tag,
    release_public_key,
    verify_manifest,
    verify_sha256,
)


def _keypair() -> tuple[str, str]:
    """(public_hex, private_pem) ephemeral pair."""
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
    ).decode()
    return public_hex, pem


def _manifest(**overrides) -> dict:
    base = {
        "version": "1.2.0",
        "channel": "stable",
        "notes": "fixes",
        "assets": {
            "win32": {
                "url": "https://example.com/LiveTranslate-1.2.0-setup.exe",
                "sha256": "a" * 64,
                "size": 100,
            },
            "linux-x86_64": {
                "url": "https://example.com/LiveTranslate-1.2.0.AppImage",
                "sha256": "b" * 64,
                "size": 200,
            },
        },
        "min_version": "0.9.0",
    }
    base.update(overrides)
    return base


def _sign(data: bytes, pem: str) -> str:
    key = serialization.load_pem_private_key(pem.encode(), password=None)
    assert isinstance(key, Ed25519PrivateKey)
    return key.sign(data).hex()


class TestVerifyManifest:
    def test_valid_roundtrip(self):
        public_hex, pem = _keypair()
        data = json.dumps(_manifest()).encode()
        sig = _sign(data, pem)
        manifest = verify_manifest(data, sig, public_hex)
        assert manifest["version"] == "1.2.0"

    def test_tampered_bytes_rejected(self):
        public_hex, pem = _keypair()
        data = json.dumps(_manifest()).encode()
        sig = _sign(data, pem)
        with pytest.raises(ManifestError):
            verify_manifest(data + b"x", sig, public_hex)

    def test_wrong_key_rejected(self):
        _, pem = _keypair()
        other_public, _ = _keypair()
        data = json.dumps(_manifest()).encode()
        with pytest.raises(ManifestError):
            verify_manifest(data, _sign(data, pem), other_public)

    @pytest.mark.parametrize(
        "overrides",
        [
            {"version": None},  # missing
            {"channel": "nightly"},
            {"assets": {}},
            {"assets": {"win32": {"url": "https://x", "sha256": "zz"}}},
            {"assets": {"win32": {"url": "http://x", "sha256": "a" * 64}}},
            {"assets": {"win32": {"url": "https://x"}}},
            {"version": "not-a-version"},
            {"min_version": "bogus"},
        ],
    )
    def test_malformed_manifest_rejected(self, overrides):
        public_hex, pem = _keypair()
        manifest = _manifest()
        for key, value in overrides.items():
            if value is None:
                manifest.pop(key, None)
            else:
                manifest[key] = value
        data = json.dumps(manifest).encode()
        with pytest.raises(ManifestError):
            verify_manifest(data, _sign(data, pem), public_hex)

    def test_non_json_rejected(self):
        public_hex, pem = _keypair()
        data = b"{not json"
        with pytest.raises(ManifestError):
            verify_manifest(data, _sign(data, pem), public_hex)


class TestCheckForUpdate:
    def test_newer_version_selected(self):
        info = check_for_update(_manifest(), "1.0.0", tag="win32")
        assert isinstance(info, UpdateInfo)
        assert info.version == "1.2.0"
        assert info.url.endswith("setup.exe")

    def test_current_or_newer_is_noop(self):
        assert check_for_update(_manifest(), "1.2.0", tag="win32") is None
        assert check_for_update(_manifest(), "1.3.0", tag="win32") is None

    def test_missing_platform_asset_is_noop(self):
        assert check_for_update(_manifest(), "1.0.0", tag="darwin-arm64") is None

    def test_stable_channel_skips_beta(self):
        manifest = _manifest(channel="beta")
        assert check_for_update(manifest, "1.0.0", "stable", tag="win32") is None
        assert check_for_update(manifest, "1.0.0", "beta", tag="win32") is not None

    def test_min_version_gate(self):
        assert check_for_update(_manifest(min_version="1.5.0"), "1.4.0", tag="win32") is None
        assert check_for_update(_manifest(min_version="1.5.0"), "1.6.0", tag="win32") is None


class TestVerifySha256:
    def test_roundtrip(self, tmp_path):
        target = tmp_path / "blob.bin"
        target.write_bytes(b"hello update")
        import hashlib

        expected = hashlib.sha256(b"hello update").hexdigest()
        assert verify_sha256(target, expected) is True
        assert verify_sha256(target, "0" * 64) is False


class _FakeResponse:
    def __init__(self, content: bytes, status: int = 200):
        self.content = content
        self.status_code = status
        self.text = content.decode()

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class TestFetchAndCheck:
    def test_full_cycle_new(self, monkeypatch):
        public_hex, pem = _keypair()
        data = json.dumps(_manifest()).encode()
        sig = _sign(data, pem)

        def fake_get(url, **_kwargs):
            if url.endswith(".sig"):
                return _FakeResponse(sig.encode())
            return _FakeResponse(data)

        monkeypatch.setattr("livetranslate.core.updater.httpx.get", fake_get)
        result = fetch_and_check("https://example.com/latest.json", public_hex, "1.0.0")
        assert result.kind == "new"
        assert result.info is not None and result.info.version == "1.2.0"

    def test_missing_manifest(self, monkeypatch):
        public_hex, _ = _keypair()
        monkeypatch.setattr(
            "livetranslate.core.updater.httpx.get",
            lambda url, timeout=None, follow_redirects=False: _FakeResponse(b"", 404),
        )
        result = fetch_and_check("https://example.com/latest.json", public_hex, "1.0.0")
        assert result.kind == "none"

    def test_bad_signature_reported(self, monkeypatch):
        public_hex, _ = _keypair()
        data = json.dumps(_manifest()).encode()
        monkeypatch.setattr(
            "livetranslate.core.updater.httpx.get",
            lambda url, timeout=None, follow_redirects=False: _FakeResponse(data),
        )
        result = fetch_and_check("https://example.com/latest.json", public_hex, "1.0.0")
        assert result.kind == "error"
        assert "signature" in result.detail


class TestReleaseKey:
    def test_bundled_public_key_exists(self):
        key = release_public_key()
        assert key is not None
        assert len(key) == 64  # 32-byte Ed25519 public key as hex

    def test_platform_tag_shape(self):
        tag = platform_tag()
        assert tag in ("win32", "darwin-arm64", "darwin-x86_64", "linux-x86_64") or tag.startswith(
            "linux-"
        )


class TestDownloadAndUnpack:
    def _zip_payload(self) -> tuple[bytes, str]:
        import hashlib
        import io
        import zipfile

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("LiveTranslate/LiveTranslate.exe", b"MZ")
            zf.writestr("LiveTranslate/_internal/x.txt", b"x")
        payload = buf.getvalue()
        return payload, hashlib.sha256(payload).hexdigest()

    def test_download_verify_unpack(self, tmp_path, monkeypatch):
        payload, sha = self._zip_payload()
        info = UpdateInfo(
            version="1.2.0",
            channel="stable",
            url="https://example.com/p.zip",
            sha256=sha,
            size=len(payload),
            notes="",
        )

        class FakeResp:
            status_code = 200

            def raise_for_status(self):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def iter_bytes(self, _n):
                yield payload

        monkeypatch.setattr("livetranslate.core.updater.httpx.stream", lambda *a, **k: FakeResp())
        from livetranslate.core.updater import download_and_unpack

        staging = download_and_unpack(info, tmp_path)
        assert (staging / "LiveTranslate" / "LiveTranslate.exe").read_bytes() == b"MZ"
        assert not (tmp_path / ".update-1.2.0.zip").exists()

    def test_sha_mismatch_raises(self, tmp_path, monkeypatch):
        payload, _sha = self._zip_payload()
        info = UpdateInfo(
            version="1.2.0",
            channel="stable",
            url="https://example.com/p.zip",
            sha256="0" * 64,
            size=len(payload),
            notes="",
        )

        class FakeResp:
            status_code = 200

            def raise_for_status(self):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def iter_bytes(self, _n):
                yield payload

        monkeypatch.setattr("livetranslate.core.updater.httpx.stream", lambda *a, **k: FakeResp())
        from livetranslate.core.updater import download_and_unpack

        with pytest.raises(ManifestError):
            download_and_unpack(info, tmp_path)

    def test_unsafe_zip_members_rejected(self, tmp_path, monkeypatch):
        """Defense in depth: even a sha256-verified package must not extract
        outside the staging dir (ZIP-slip)."""
        import hashlib
        import io
        import zipfile

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("LiveTranslate/LiveTranslate.exe", b"MZ")
            zf.writestr("../escape.txt", b"boom")
        payload = buf.getvalue()
        info = UpdateInfo(
            version="1.2.0",
            channel="stable",
            url="https://example.com/p.zip",
            sha256=hashlib.sha256(payload).hexdigest(),
            size=len(payload),
            notes="",
        )

        class FakeResp:
            status_code = 200

            def raise_for_status(self):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def iter_bytes(self, _n):
                yield payload

        monkeypatch.setattr("livetranslate.core.updater.httpx.stream", lambda *a, **k: FakeResp())
        from livetranslate.core.updater import download_and_unpack

        with pytest.raises(ManifestError, match="unsafe path"):
            download_and_unpack(info, tmp_path)
        assert not (tmp_path / "escape.txt").exists()
