"""Snapshot lookup and integrity verification."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .backup import SNAPSHOTS_DIR, BackupError, object_path
from .manifest import load_manifest
from .scanner import hash_file


@dataclass(frozen=True)
class VerifyReport:
    """Result of checking one snapshot against the stored objects."""

    snapshot: str
    checked: int  # number of files listed in the snapshot
    missing: tuple[str, ...]  # files whose stored content is gone
    corrupted: tuple[str, ...]  # files whose stored content no longer matches its hash

    @property
    def ok(self) -> bool:
        return not self.missing and not self.corrupted


def list_snapshots(dest: str | Path) -> list[str]:
    """Return the snapshot file names in the destination, oldest first."""
    snapshots = Path(dest) / SNAPSHOTS_DIR
    if not snapshots.is_dir():
        return []
    return sorted(p.name for p in snapshots.glob("*.json"))


def resolve_snapshot(dest: str | Path, name: str | None = None) -> Path:
    """Return the path of a snapshot; the newest one when no name is given.

    The name may be given with or without the .json extension. Only names that
    actually exist in the destination are accepted.
    """
    available = list_snapshots(dest)
    if not available:
        raise BackupError(f"No snapshots found in: {dest}")
    if name is None:
        chosen = available[-1]
    else:
        chosen = name if name.endswith(".json") else name + ".json"
        if chosen not in available:
            raise BackupError(f"Snapshot not found: {name}")
    return Path(dest) / SNAPSHOTS_DIR / chosen


def verify_snapshot(dest: str | Path, snapshot: str | None = None) -> VerifyReport:
    """Check that every file of a snapshot is stored and still matches its hash."""
    path = resolve_snapshot(dest, snapshot)
    manifest = load_manifest(path)

    status_by_hash: dict[str, str] = {}  # each distinct content is hashed only once
    missing: list[str] = []
    corrupted: list[str] = []
    for info in manifest.files:
        status = status_by_hash.get(info.sha256)
        if status is None:
            stored = object_path(dest, info.sha256)
            if not stored.is_file():
                status = "missing"
            elif hash_file(stored) != info.sha256:
                status = "corrupted"
            else:
                status = "ok"
            status_by_hash[info.sha256] = status
        if status == "missing":
            missing.append(info.path)
        elif status == "corrupted":
            corrupted.append(info.path)

    return VerifyReport(
        snapshot=path.name,
        checked=len(manifest.files),
        missing=tuple(missing),
        corrupted=tuple(corrupted),
    )
