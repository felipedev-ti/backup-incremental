"""Restore a snapshot from a backup destination into a folder."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from .backup import BackupError, object_path
from .manifest import load_manifest
from .scanner import FileInfo, hash_file
from .verify import resolve_snapshot


@dataclass(frozen=True)
class RestoreReport:
    """Result of a restore run (or of a dry run)."""

    snapshot: str
    files: int
    total_bytes: int
    dry_run: bool


def _restore_file(stored: Path, out: Path, info: FileInfo) -> None:
    """Copy one object to its final place, verifying it before publishing it."""
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".tmp")
    try:
        shutil.copyfile(stored, tmp)
        if hash_file(tmp) != info.sha256:
            raise BackupError(f"Stored data is corrupted for: {info.path}")
        os.utime(tmp, (info.mtime, info.mtime))
        os.replace(tmp, out)
    finally:
        tmp.unlink(missing_ok=True)


def restore_snapshot(
    dest: str | Path,
    target: str | Path,
    snapshot: str | None = None,
    execute: bool = False,
) -> RestoreReport:
    """Restore a snapshot (the newest by default) into the target folder.

    Everything is checked before the first file is written: unsafe paths,
    missing data and files that already exist in the target. Existing files are
    never overwritten. Unless execute is True this is a dry run.
    """
    dest = Path(dest)
    snapshot_path = resolve_snapshot(dest, snapshot)
    manifest = load_manifest(snapshot_path)
    root = Path(target).resolve()

    plan: list[tuple[FileInfo, Path, Path]] = []
    conflicts: list[str] = []
    for info in manifest.files:
        out = (root / info.path).resolve()
        if root not in out.parents:
            raise BackupError(f"Unsafe path in snapshot: {info.path}")
        stored = object_path(dest, info.sha256)
        if not stored.is_file():
            raise BackupError(f"Backup data is missing for: {info.path} (run verify)")
        if out.exists() or out.is_symlink():
            conflicts.append(info.path)
        plan.append((info, stored, out))

    if conflicts:
        shown = ", ".join(conflicts[:3])
        more = f" and {len(conflicts) - 3} more" if len(conflicts) > 3 else ""
        raise BackupError(f"Refusing to overwrite existing files: {shown}{more}")

    if execute:
        for info, stored, out in plan:
            _restore_file(stored, out, info)

    return RestoreReport(
        snapshot=snapshot_path.name,
        files=len(plan),
        total_bytes=sum(info.size for info, _, _ in plan),
        dry_run=not execute,
    )
