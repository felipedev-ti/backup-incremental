"""Varredura de uma pasta, com SHA-256 de cada arquivo."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

CHUNK_SIZE = 1024 * 1024  # 1 MiB por leitura, para não carregar arquivos grandes na memória


@dataclass(frozen=True)
class FileInfo:
    """Informações de um arquivo dentro da pasta varrida."""

    path: str  # caminho relativo à raiz, sempre com "/"
    size: int
    mtime: float
    sha256: str


def hash_file(path: str | Path, chunk_size: int = CHUNK_SIZE) -> str:
    """Calcula o SHA-256 de um arquivo lendo em blocos."""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def scan(root: str | Path) -> list[FileInfo]:
    """Varre a pasta recursivamente e devolve os arquivos em ordem alfabética.

    Links simbólicos e itens que não são arquivos comuns são ignorados.
    """
    root = Path(root)
    if not root.is_dir():
        raise NotADirectoryError(f"Pasta não encontrada: {root}")

    result: list[FileInfo] = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        stat = path.stat()
        result.append(
            FileInfo(
                path=path.relative_to(root).as_posix(),
                size=stat.st_size,
                mtime=stat.st_mtime,
                sha256=hash_file(path),
            )
        )
    return result
