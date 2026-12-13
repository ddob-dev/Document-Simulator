"""File-system helpers (pathlib-based, Windows-safe)."""

from __future__ import annotations

import shutil
from pathlib import Path


def ensure_dir(path: Path) -> Path:
    """Create directory (and parents) if missing."""
    path.mkdir(parents=True, exist_ok=True)
    return path


def move_file(src: Path, dest_dir: Path) -> Path:
    """Move a file into dest_dir, avoiding overwrite by suffixing."""
    ensure_dir(dest_dir)
    dest = dest_dir / src.name
    if dest.exists():
        stem, suffix = dest.stem, dest.suffix
        i = 1
        while dest.exists():
            dest = dest_dir / f"{stem}_{i}{suffix}"
            i += 1
    shutil.move(str(src), str(dest))
    return dest


def list_pdfs(folder: Path) -> list[Path]:
    """Return sorted list of *.pdf files in a folder."""
    if not folder.exists():
        return []
    return sorted(p for p in folder.iterdir() if p.suffix.lower() == ".pdf" and p.is_file())