"""Tests for invoicebot.utils."""

from __future__ import annotations

from pathlib import Path

from invoicebot.utils import (
    doc_id_from_path,
    ensure_dir,
    move_file,
    normalize_whitespace,
    sha256_file,
)


def test_sha256_file(tmp_path: Path):
    f = tmp_path / "a.txt"
    f.write_bytes(b"hello")
    # sha256("hello") = 2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824
    assert sha256_file(f) == "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"


def test_doc_id_from_path_truncates(tmp_path: Path):
    f = tmp_path / "a.pdf"
    f.write_bytes(b"some bytes")
    did = doc_id_from_path(f)
    assert len(did) == 16
    assert all(c in "0123456789abcdef" for c in did)


def test_ensure_dir(tmp_path: Path):
    p = tmp_path / "x" / "y" / "z"
    assert not p.exists()
    assert ensure_dir(p) == p
    assert p.exists() and p.is_dir()


def test_move_file_no_overwrite(tmp_path: Path):
    src = tmp_path / "a.txt"
    src.write_text("hello")
    dest_dir = tmp_path / "out"
    p1 = move_file(src, dest_dir)
    assert p1.name == "a.txt"

    src2 = tmp_path / "a.txt"
    src2.write_text("world")
    p2 = move_file(src2, dest_dir)
    assert p2.name == "a_1.txt"
    assert p1.read_text() == "hello"
    assert p2.read_text() == "world"


def test_normalize_whitespace():
    text = "  hello   world\r\n\r\n\r\n\r\nfoo\tbar  "
    assert normalize_whitespace(text) == "hello world\n\nfoo bar"