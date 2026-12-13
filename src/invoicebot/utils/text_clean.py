"""Text normalization helpers for PDF/OCR output."""

from __future__ import annotations

import re

_MULTI_SPACE = re.compile(r"[ \t]+")
_MULTI_NEWLINE = re.compile(r"\n{3,}")
_LINE_ENDINGS = re.compile(r"\r\n?")


def normalize_whitespace(text: str) -> str:
    """Normalize line endings, collapse spaces, trim trailing blanks."""
    text = _LINE_ENDINGS.sub("\n", text)
    text = _MULTI_SPACE.sub(" ", text)
    text = _MULTI_NEWLINE.sub("\n\n", text)
    return text.strip()


def is_probably_digital(text: str, min_chars: int = 100) -> bool:
    """Heuristic: does the extracted text look like a real digital PDF?"""
    return len(text.strip()) >= min_chars