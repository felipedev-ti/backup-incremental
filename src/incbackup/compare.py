"""Compare two snapshots of a backup."""

from __future__ import annotations

from pathlib import Path

from .backup import Diff, diff_manifests
from .manifest import load_manifest
from .verify import resolve_snapshot


def compare_snapshots(dest: str | Path, first: str, second: str) -> Diff:
    """Return what changed going from the first snapshot to the second.

    Snapshot names may be given with or without the .json extension.
    Raises BackupError if either snapshot does not exist.
    """
    first_manifest = load_manifest(resolve_snapshot(dest, first))
    second_manifest = load_manifest(resolve_snapshot(dest, second))
    return diff_manifests(first_manifest, second_manifest)
