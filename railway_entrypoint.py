#!/usr/bin/env python3
"""Prepare a Railway volume, then run Ombre Brain without root privileges.

Railway mounts volumes as root.  This tiny wrapper performs the one operation
that needs root (making the vault writable), drops to an unprivileged numeric
UID/GID, and replaces itself with the project's existing entrypoint.
"""

from __future__ import annotations

import os
from pathlib import Path


DEFAULT_UID = 10001
DEFAULT_GID = 10001
DEFAULT_VAULT = Path("/app/buckets")


def _numeric_env(name: str, default: int) -> int:
    raw = os.environ.get(name, str(default)).strip()
    try:
        value = int(raw)
    except ValueError as exc:
        raise SystemExit(f"[ombre-entrypoint] FATAL: {name} must be an integer") from exc
    if value <= 0:
        raise SystemExit(f"[ombre-entrypoint] FATAL: {name} must be greater than zero")
    return value


def _vault_path() -> Path:
    raw = (
        os.environ.get("OMBRE_VAULT_DIR")
        or os.environ.get("OMBRE_BUCKETS_DIR")
        or str(DEFAULT_VAULT)
    )
    vault = Path(raw)
    if not vault.is_absolute():
        raise SystemExit("[ombre-entrypoint] FATAL: the vault path must be absolute")
    resolved = vault.resolve(strict=False)
    if resolved in (Path("/"), Path("/app")):
        raise SystemExit(f"[ombre-entrypoint] FATAL: unsafe vault path: {resolved}")
    return resolved


def _chown_tree(root: Path, uid: int, gid: int) -> None:
    """Change ownership without following symlinks outside the vault."""
    root.mkdir(parents=True, exist_ok=True)
    os.chown(root, uid, gid, follow_symlinks=False)
    for current, directories, files in os.walk(root, followlinks=False):
        current_path = Path(current)
        for name in directories:
            os.chown(current_path / name, uid, gid, follow_symlinks=False)
        for name in files:
            os.chown(current_path / name, uid, gid, follow_symlinks=False)


def _prepare_home(uid: int, gid: int) -> None:
    home = Path(os.environ.get("OMBRE_RUN_HOME", "/tmp/ombre-home"))
    if not home.is_absolute() or home.resolve(strict=False) == Path("/"):
        raise SystemExit("[ombre-entrypoint] FATAL: OMBRE_RUN_HOME must be a safe absolute path")
    home.mkdir(parents=True, exist_ok=True)
    os.chown(home, uid, gid, follow_symlinks=False)
    os.environ["HOME"] = str(home)


def main() -> None:
    uid = _numeric_env("OMBRE_RUN_UID", DEFAULT_UID)
    gid = _numeric_env("OMBRE_RUN_GID", DEFAULT_GID)
    vault = _vault_path()

    if os.geteuid() == 0:
        _chown_tree(vault, uid, gid)
        _prepare_home(uid, gid)
        os.setgroups([])
        os.setgid(gid)
        os.setuid(uid)

    print(
        f"[ombre-entrypoint] launching application uid={os.geteuid()} "
        f"gid={os.getegid()} vault={vault}",
        flush=True,
    )
    os.execv("/bin/sh", ["/bin/sh", "/app/entrypoint.sh"])


if __name__ == "__main__":
    main()
