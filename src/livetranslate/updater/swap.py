"""Portable-channel directory swap (plan §4.9, Windows 便携版 bridge).

Flow: the frozen app downloads + verifies the new onedir into a staging
folder, spawns this module (frozen standalone as update_sidecar.exe), then
exits. The sidecar waits for the app to die, swaps folders and restarts.
Any swap failure rolls back before the restart is attempted.

SEC-6 hardening (protocol 2):
- `--token`: a fresh 32-hex one-time token the app generates per update;
  the sidecar refuses malformed/absent tokens (raises the bar for a local
  process driving the sidecar blindly).
- Path constraints: `--app-dir` must be exactly the sidecar's sibling
  `app` dir; `--new-dir` must be a `.update-*` staging dir under the same
  root; `--restart` must be the known onedir binary inside app-dir. The
  sidecar can never swap arbitrary directories or launch arbitrary exes.
- `--checksums <json>`: the app writes a full-tree sha256 manifest right
  after unpacking; the sidecar re-verifies it just before the swap,
  closing the verify→swap TOCTOU window against staged tampering.

Residual risk (documented): a same-user process with write access to the
install root can always tamper with the app's own files; these guards
ensure the sidecar itself is not the vehicle for that tampering.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

log = logging.getLogger("LiveTranslate.Sidecar")

_QUERY_LIMITED_INFORMATION = 0x1000
_DETACHED_PROCESS = 0x00000008

# SEC-6 protocol version: bump when the argument contract changes; the
# sidecar refuses anything it does not understand.
_PROTOCOL = "2"
_TOKEN_RE = re.compile(r"^[0-9a-f]{32}$")
_ONEDIR_EXE = "LiveTranslate.exe" if os.name == "nt" else "LiveTranslate"
_CHUNK = 1 << 20


class SidecarError(ValueError):
    """Invalid sidecar invocation (protocol/token/layout/checksum)."""


def _pid_alive(pid: int) -> bool:
    if sys.platform == "win32":
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return False
        kernel32.CloseHandle(handle)
        return True
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def wait_for_pid(pid: int | None, timeout: float = 15.0) -> None:
    """Block until the app process exits (files are locked until then)."""
    if pid is None:
        return
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not _pid_alive(pid):
            return
        time.sleep(0.2)
    raise TimeoutError(f"process {pid} did not exit within {timeout:.0f}s")


def write_checksums(directory: Path, out_path: Path) -> None:
    """Full-tree sha256 manifest of a staged onedir (app side, post-unpack)."""
    root = directory.resolve()
    manifest: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            rel = path.relative_to(root).as_posix()
            h = hashlib.sha256()
            with path.open("rb") as fh:
                for chunk in iter(lambda: fh.read(_CHUNK), b""):
                    h.update(chunk)
            manifest[rel] = h.hexdigest()
    out_path.write_text(json.dumps(manifest, sort_keys=True), encoding="utf-8")


def verify_checksums(directory: Path, manifest: dict[str, str]) -> None:
    """Sidecar-side re-verification (SEC-6): every manifest entry must
    match the staged bytes exactly, and no entry may escape the dir."""
    root = directory.resolve()
    for rel, expected in manifest.items():
        target = (root / rel).resolve()
        try:
            target.relative_to(root)
        except ValueError:
            raise SidecarError(f"checksum entry escapes new-dir: {rel!r}") from None
        if not target.is_file():
            raise SidecarError(f"checksum entry missing: {rel}")
        h = hashlib.sha256()
        with target.open("rb") as fh:
            for chunk in iter(lambda: fh.read(_CHUNK), b""):
                h.update(chunk)
        if h.hexdigest() != expected:
            raise SidecarError(f"checksum mismatch: {rel}")


def swap_dirs(app_dir: Path, new_dir: Path) -> None:
    """Atomically-ish replace app_dir with new_dir; roll back on failure.

    Sequence: app_dir -> app_dir.old, new_dir -> app_dir, delete the backup.
    Any OSError restores the original layout before propagating.
    """
    backup = app_dir.with_name(app_dir.name + ".old")
    if backup.exists():
        shutil.rmtree(backup, ignore_errors=True)
    try:
        os.replace(app_dir, backup)
        os.replace(new_dir, app_dir)
    except OSError:
        if not app_dir.exists() and backup.exists():
            os.replace(backup, app_dir)  # rollback
        raise
    shutil.rmtree(backup, ignore_errors=True)


def _restart(exe: str) -> None:
    cwd = str(Path(exe).resolve().parent)
    if sys.platform == "win32":
        subprocess.Popen([exe], cwd=cwd, close_fds=True, creationflags=_DETACHED_PROCESS)
    else:
        subprocess.Popen([exe], cwd=cwd, close_fds=True)


def _validate_invocation(args: argparse.Namespace) -> tuple[Path, Path]:
    """SEC-6 argument contract. Raises SidecarError on any violation."""
    if args.protocol != _PROTOCOL:
        raise SidecarError(f"unsupported protocol {args.protocol!r} (need {_PROTOCOL})")
    if not _TOKEN_RE.fullmatch(args.token or ""):
        raise SidecarError("missing or malformed --token (32 lowercase hex chars)")
    sidecar = Path(sys.executable).resolve()
    root = sidecar.parent.parent
    app_dir = Path(args.app_dir).resolve()
    if app_dir != root / "app":
        raise SidecarError(f"--app-dir must be the sidecar's sibling app dir: {app_dir}")
    new_dir = Path(args.new_dir).resolve()
    # Real layout: <root>/.update-<version>/app — the staging dir is a
    # .update-* sibling under the install root.
    if new_dir.parent.parent != root or not new_dir.parent.name.startswith(".update-"):
        raise SidecarError(f"--new-dir must be a .update-* staging dir under {root}")
    if app_dir in new_dir.parents or new_dir in app_dir.parents or app_dir == new_dir:
        raise SidecarError("--new-dir must not overlap --app-dir")
    if args.restart:
        restart = Path(args.restart).resolve()
        if restart != app_dir / _ONEDIR_EXE:
            raise SidecarError(f"--restart must be the onedir binary inside app-dir: {restart}")
    return app_dir, new_dir


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="portable update sidecar")
    parser.add_argument("--protocol", default=_PROTOCOL, help="sidecar protocol version")
    parser.add_argument("--token", required=True, help="one-time update token (32 hex)")
    parser.add_argument("--app-dir", required=True, help="current install folder")
    parser.add_argument("--new-dir", required=True, help="staged replacement folder")
    parser.add_argument("--wait-pid", type=int, default=None)
    parser.add_argument("--restart", default=None, help="exe to launch after the swap")
    parser.add_argument("--checksums", default=None, help="manifest json to verify pre-swap")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    try:
        app_dir, new_dir = _validate_invocation(args)
        if args.checksums:
            manifest = json.loads(Path(args.checksums).read_text(encoding="utf-8"))
            verify_checksums(new_dir, manifest)
            log.info("staged payload checksums verified (%d files)", len(manifest))
        wait_for_pid(args.wait_pid)
        swap_dirs(app_dir, new_dir)
        log.info("swap complete: %s -> %s", args.new_dir, args.app_dir)
    except Exception as e:
        log.error("swap failed: %s", e)
        return 1
    if args.restart:
        _restart(args.restart)
    return 0
