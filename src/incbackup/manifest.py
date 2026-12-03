"""Backup manifests: a JSON record of every file in a snapshot."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from .scanner import FileInfo, scan

FORMAT_VERSION = 1


@dataclass(frozen=True)
class Manifest:
    """A snapshot of a folder at a point in time."""

    created_at: str  # ISO 8601 timestamp in UTC
    source: str  # absolute path of the folder that was scanned
    files: tuple[FileInfo, ...]
    format_version: int = FORMAT_VERSION


def build_manifest(
    root: str | Path,
    created_at: str | None = None,
    known: Manifest | None = None,
    exclude: tuple[str, ...] = (),
) -> Manifest:
    """Scan a folder and build a manifest describing its current state.

    Hashes from `known` are reused for files that did not change.
    """
    root = Path(root)
    files = tuple(scan(root, known=known.files if known else None, exclude=exclude))
    if created_at is None:
        created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return Manifest(created_at=created_at, source=str(root.resolve()), files=files)


def manifest_to_dict(manifest: Manifest) -> dict:
    """Convert a manifest into a JSON-serializable dictionary."""
    return {
        "format_version": manifest.format_version,
        "created_at": manifest.created_at,
        "source": manifest.source,
        "files": [asdict(f) for f in manifest.files],
    }


def manifest_from_dict(data: dict) -> Manifest:
    """Rebuild a manifest from a dictionary, validating its structure.

    Raises ValueError if the data is malformed or uses an unknown format version.
    """
    if not isinstance(data, dict):
        raise ValueError("Invalid manifest: expected a JSON object")
    if data.get("format_version") != FORMAT_VERSION:
        raise ValueError(
            f"Unsupported manifest format version: {data.get('format_version')!r}"
        )
    try:
        files = tuple(
            FileInfo(
                path=item["path"],
                size=item["size"],
                mtime=item["mtime"],
                sha256=item["sha256"],
            )
            for item in data["files"]
        )
        return Manifest(
            created_at=data["created_at"],
            source=data["source"],
            files=files,
        )
    except (KeyError, TypeError) as exc:
        raise ValueError(f"Invalid manifest: {exc!r}") from exc


def save_manifest(manifest: Manifest, path: str | Path) -> None:
    """Write a manifest to disk as JSON.

    The file is written to a temporary name first and then renamed, so an
    interrupted write never leaves a half-written manifest behind.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(path.name + ".tmp")
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(manifest_to_dict(manifest), f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp_path, path)


def load_manifest(path: str | Path) -> Manifest:
    """Read a manifest from a JSON file.

    Raises ValueError if the file is not valid JSON or not a valid manifest.
    """
    with open(path, encoding="utf-8") as f:
        data = json.load(f)  # json.JSONDecodeError is a subclass of ValueError
    return manifest_from_dict(data)
