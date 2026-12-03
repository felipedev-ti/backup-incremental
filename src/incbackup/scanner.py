"""Directory scanning with SHA-256 hashing."""

from __future__ import annotations

import hashlib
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


def scan(root: str | Path, known: Iterable[FileInfo] | None = None) -> list[FileInfo]:
    """Recursively scan a folder and return its files in alphabetical order.

    Symbolic links and anything that is not a regular file are ignored.
    When `known` is given, the hash of a file whose path, size and modification
    time match a known entry is reused instead of being computed again.
    """
    root = Path(root)
    if not root.is_dir():
        raise NotADirectoryError(f"Folder not found: {root}")

    cache = {f.path: f for f in known or ()}

    result: list[FileInfo] = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        stat = path.stat()
        rel = path.relative_to(root).as_posix()
        old = cache.get(rel)
        if old is not None and old.size == stat.st_size and old.mtime == stat.st_mtime:
            digest = old.sha256
        else:
            digest = hash_file(path)
        result.append(
            FileInfo(path=rel, size=stat.st_size, mtime=stat.st_mtime, sha256=digest)
        )
    return result
