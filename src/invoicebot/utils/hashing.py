"""SHA-256 hashing utilities."""

from __future__ import annotations

import hashlib
from pathlib import Path

DEFAULT_CHUNK_SIZE = 65536  # 64 KiB
DOC_ID_LENGTH = 16


def sha256_file(path: Path, chunk_size: int = DEFAULT_CHUNK_SIZE) -> str:
    """Return hex SHA-256 of a file's contents."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(chunk_size), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def doc_id_from_path(path: Path) -> str:
    """Return the short (16-char) document ID used across the pipeline."""
    return sha256_file(path)[:DOC_ID_LENGTH]