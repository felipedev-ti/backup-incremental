"""Directory scanning with SHA-256 hashing."""

from __future__ import annotations

import hashlib
from fnmatch import fnmatchcase
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

CHUNK_SIZE = 1024 * 1024  # read 1 MiB at a time so large files never load fully into memory


@dataclass(frozen=True)
class FileInfo:
    """Information about a file inside the scanned folder."""

    path: str  # path relative to the root, always using "/"
    size: int
    mtime: float
    sha256: str


def hash_file(path: str | Path, chunk_size: int = CHUNK_SIZE) -> str:
    """Compute the SHA-256 of a file, reading it in chunks."""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def is_excluded(rel_path: str, patterns: Iterable[str]) -> bool:
    """Tell whether a relative path matches any exclude pattern.

    A pattern matches the whole relative path or any single part of it, so
    "*.tmp" matches files in any folder and "build" excludes the whole folder.
    """
    parts = rel_path.split("/")
    for pattern in patterns:
        pattern = pattern.rstrip("/")
        if not pattern:
            continue
        if fnmatchcase(rel_path, pattern):
            return True
        if any(fnmatchcase(part, pattern) for part in parts):
            return True
    return False


def scan(
    root: str | Path,
    known: Iterable[FileInfo] | None = None,
    exclude: Iterable[str] = (),
) -> list[FileInfo]:
    """Recursively scan a folder and return its files in alphabetical order.

    Symbolic links and anything that is not a regular file are ignored.
    When `known` is given, the hash of a file whose path, size and modification
    time match a known entry is reused instead of being computed again.
    Paths matching any `exclude` pattern are skipped.
    """
    root = Path(root)
    if not root.is_dir():
        raise NotADirectoryError(f"Folder not found: {root}")

    cache = {f.path: f for f in known or ()}

    result: list[FileInfo] = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        if is_excluded(rel, exclude):
            continue
        stat = path.stat()
        old = cache.get(rel)
        if old is not None and old.size == stat.st_size and old.mtime == stat.st_mtime:
            digest = old.sha256
        else:
            digest = hash_file(path)
        result.append(
            FileInfo(path=rel, size=stat.st_size, mtime=stat.st_mtime, sha256=digest)
        )
    return result
