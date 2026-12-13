"""Extract text from digital PDFs using pypdf."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from loguru import logger
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from invoicebot.utils.text_clean import is_probably_digital, normalize_whitespace


class PDFExtractionError(Exception):
    """Raised when a PDF cannot be read or parsed."""


@dataclass
class PDFTextResult:
    """Result of extracting text from one PDF."""

    text: str
    page_count: int
    char_count: int
    method: Literal["digital", "needs_ocr"]

    @property
    def is_digital(self) -> bool:
        return self.method == "digital"


def extract_text(
    path: Path,
    min_chars: int = 100,
) -> PDFTextResult:
    """Extract text from a PDF file.

    Args:
        path: Path to the PDF file.
        min_chars: Minimum characters to classify the PDF as "digital".
            Below this threshold, the PDF is flagged as `needs_ocr`.

    Returns:
        PDFTextResult with the extracted text and method classification.

    Raises:
        FileNotFoundError: if the file does not exist.
        PDFExtractionError: if the file is not a valid, readable PDF.
    """
    if not path.exists():
        raise FileNotFoundError(f"PDF not found: {path}")

    try:
        reader = PdfReader(str(path))
    except PdfReadError as exc:
        raise PDFExtractionError(f"Invalid PDF: {path.name} ({exc})") from exc
    except Exception as exc:
        raise PDFExtractionError(f"Cannot open PDF: {path.name} ({exc})") from exc

    # Handle encrypted PDFs (try empty password)
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception as exc:
            raise PDFExtractionError(
                f"Encrypted PDF cannot be opened: {path.name}"
            ) from exc

    pages_text: list[str] = []
    for idx, page in enumerate(reader.pages):
        try:
            page_text = page.extract_text() or ""
        except Exception as exc:  # malformed page - skip but log
            logger.debug("Page {} of {} failed to extract: {}", idx + 1, path.name, exc)
            page_text = ""
        pages_text.append(page_text)

    raw = "\n\n".join(pages_text)
    text = normalize_whitespace(raw)

    char_count = len(text)
    method: Literal["digital", "needs_ocr"] = (
        "digital" if is_probably_digital(text, min_chars) else "needs_ocr"
    )

    return PDFTextResult(
        text=text,
        page_count=len(reader.pages),
        char_count=char_count,
        method=method,
    )