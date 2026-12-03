"""Incremental backup: compare snapshots and copy only what changed.

Layout of a backup destination:

    objects/ab/ab3f...                  file contents, named by their SHA-256
    snapshots/20260101T120000Z.json     one manifest per backup run
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .manifest import Manifest, build_manifest, load_manifest, save_manifest
from .scanner import FileInfo, hash_file

OBJECTS_DIR = "objects"
SNAPSHOTS_DIR = "snapshots"


class BackupError(Exception):
    """Raised when a backup cannot be completed safely."""


@dataclass(frozen=True)
class Diff:
    """Differences between two manifests, as sorted tuples of relative paths."""

    added: tuple[str, ...]
    modified: tuple[str, ...]
    deleted: tuple[str, ...]
    unchanged: tuple[str, ...]

    @property
    def has_changes(self) -> bool:
        return bool(self.added or self.modified or self.deleted)


@dataclass(frozen=True)
class BackupReport:
    """Result of a backup run (or of a dry run)."""

    snapshot: str | None  # snapshot file name, or None when nothing changed
    diff: Diff
    copied_objects: int  # in a dry run: how many objects would be copied
    copied_bytes: int
    dry_run: bool


def diff_manifests(previous: Manifest | None, current: Manifest) -> Diff:
    """Compare two manifests by content hash.

    With no previous manifest, every file counts as added.
    """
    old = {f.path: f.sha256 for f in previous.files} if previous else {}
    new = {f.path: f.sha256 for f in current.files}
    return Diff(
        added=tuple(sorted(p for p in new if p not in old)),
        modified=tuple(sorted(p for p in new if p in old and new[p] != old[p])),
        deleted=tuple(sorted(p for p in old if p not in new)),
        unchanged=tuple(sorted(p for p in new if p in old and new[p] == old[p])),
    )


def object_path(dest: str | Path, sha256: str) -> Path:
    """Return where the content with this SHA-256 is stored in the destination."""
    return Path(dest) / OBJECTS_DIR / sha256[:2] / sha256


def latest_snapshot_path(dest: str | Path) -> Path | None:
    """Return the newest snapshot manifest in the destination, if any."""
    snapshots = Path(dest) / SNAPSHOTS_DIR
    if not snapshots.is_dir():
        return None
    found = sorted(snapshots.glob("*.json"))
    return found[-1] if found else None


def _store_object(source_file: Path, target: Path, expected_sha256: str) -> None:
    """Copy a file into the object store, verifying the copy before publishing it."""
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".tmp")
    try:
        shutil.copyfile(source_file, tmp)
        if hash_file(tmp) != expected_sha256:
            raise BackupError(f"File changed during backup: {source_file}")
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)


def run_backup(
    source: str | Path,
    dest: str | Path,
    execute: bool = False,
    now: datetime | None = None,
    rehash: bool = False,
    exclude: tuple[str, ...] = (),
) -> BackupReport:
    """Back up a folder into the destination, copying only new content.

    Unless execute is True this is a dry run: nothing is written.
    A snapshot is only written after every object was copied and verified,
    so a failed run never leaves a snapshot that points to missing data.
    """
    source = Path(source)
    dest = Path(dest)

    source_resolved = source.resolve()
    dest_resolved = dest.resolve()
    if dest_resolved == source_resolved or source_resolved in dest_resolved.parents:
        raise BackupError("Destination must not be inside the source folder")

    now = now or datetime.now(timezone.utc)

    latest = latest_snapshot_path(dest)
    previous = load_manifest(latest) if latest else None
    current = build_manifest(
        source,
        created_at=now.isoformat(timespec="seconds"),
        known=None if rehash else previous,
        exclude=exclude,
    )
    diff = diff_manifests(previous, current)

    # Each distinct content is copied once, and only if the store lacks it.
    pending: dict[str, FileInfo] = {}
    for info in current.files:
        if info.sha256 not in pending and not object_path(dest, info.sha256).exists():
            pending[info.sha256] = info
    copied_bytes = sum(info.size for info in pending.values())

    if previous is not None and not diff.has_changes and not pending:
        return BackupReport(None, diff, 0, 0, dry_run=not execute)

    snapshot_name = now.strftime("%Y%m%dT%H%M%SZ") + ".json"
    snapshot_path = dest / SNAPSHOTS_DIR / snapshot_name
    if snapshot_path.exists():
        raise BackupError(f"Snapshot already exists: {snapshot_name}")

    if execute:
        for info in pending.values():
            _store_object(source / info.path, object_path(dest, info.sha256), info.sha256)
        save_manifest(current, snapshot_path)

    return BackupReport(
        snapshot=snapshot_name,
        diff=diff,
        copied_objects=len(pending),
        copied_bytes=copied_bytes,
        dry_run=not execute,
    )
