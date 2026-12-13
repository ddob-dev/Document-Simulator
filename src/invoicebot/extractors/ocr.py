"""OCR extraction for scanned PDFs using Tesseract + Poppler."""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path

from loguru import logger

from invoicebot.utils.text_clean import normalize_whitespace

# ---------------------------------------------------------------- lazy imports
#
# These are hard dependencies at runtime but we import them lazily so that
# `import invoicebot.extractors.ocr` never crashes if e.g. pytesseract is
# installed without the tesseract binary, or Poppler is not in PATH.

try:
    import pytesseract
    from PIL import Image
except ImportError:  # pragma: no cover
    pytesseract = None  # type: ignore
    Image = None  # type: ignore

try:
    from pdf2image import convert_from_path
except ImportError:  # pragma: no cover
    convert_from_path = None  # type: ignore


class OCRError(Exception):
    """Raised when OCR cannot run or fails on a specific document."""


@dataclass
class OCRResult:
    """Result of OCR extraction on one PDF."""

    text: str
    page_count: int
    char_count: int
    method: str = "ocr"
    dpi: int = 300
    lang: str = "slv+eng"
    psm: int = 6
    avg_confidence: float = 0.0
    page_confidences: list[float] = field(default_factory=list)


# ---------------------------------------------------------------- helpers


def _configure_tesseract(tesseract_cmd: str | None) -> None:
    """Point pytesseract at the Tesseract binary if a custom path is given."""
    if pytesseract is None:
        raise OCRError(
            "pytesseract is not installed. Run: pip install pytesseract"
        )
    if tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd


def _pdf_to_images(path: Path, dpi: int) -> list:
    """Convert a PDF to a list of PIL images using Poppler."""
    if convert_from_path is None:
        raise OCRError(
            "pdf2image is not installed. Run: pip install pdf2image"
        )

    try:
        images = convert_from_path(str(path), dpi=dpi)
    except Exception as exc:
        msg = str(exc).lower()
        if any(k in msg for k in ("poppler", "pdftoppm", "pdftocairo", "not installed")):
            raise OCRError(
                "Poppler not found. Install Poppler for Windows and add its bin/ "
                "folder to PATH, or set POPPLER_PATH in the environment. "
                "Download: https://github.com/oschwartz10612/poppler-windows/releases"
            ) from exc
        raise OCRError(f"Cannot convert PDF to images: {path.name} ({exc})") from exc

    if not images:
        raise OCRError(f"PDF has no pages: {path.name}")
    return images


def _ocr_image(image, lang: str, psm: int) -> tuple[str, float]:
    """Run Tesseract on a single PIL image. Returns (text, avg_confidence)."""
    config = f"--psm {psm}"

    # Main text extraction
    try:
        text = pytesseract.image_to_string(image, lang=lang, config=config)
    except pytesseract.TesseractNotFoundError as exc:
        raise OCRError(
            "Tesseract not found. Install Tesseract OCR and add it to PATH, "
            "or set SMARTDOC_OCR__TESSERACT_CMD in .env. "
            "Download: https://github.com/UB-Mannheim/tesseract/wiki"
        ) from exc
    except pytesseract.TesseractError as exc:
        # Usually missing language data (e.g. 'slv')
        raise OCRError(
            f"Tesseract failed (lang={lang!r}). Check that the language data "
            f"is installed: tesseract --list-langs. Error: {exc}"
        ) from exc

    # Confidence measurement (separate call – keeps text path simple)
    try:
        data = pytesseract.image_to_data(
            image, lang=lang, config=config,
            output_type=pytesseract.Output.DICT,
        )
        confs: list[float] = []
        for i, c in enumerate(data["conf"]):
            try:
                val = float(c)
            except (TypeError, ValueError):
                continue
            if val >= 0 and data["text"][i].strip():
                confs.append(val)
        avg_conf = sum(confs) / len(confs) if confs else 0.0
    except Exception:  # pragma: no cover – non-fatal
        avg_conf = 0.0

    return text, avg_conf


# ---------------------------------------------------------------- public API


def is_tesseract_available() -> bool:
    """Return True if the Tesseract binary is reachable."""
    if pytesseract is None:
        return False
    try:
        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


def is_poppler_available() -> bool:
    """Return True if Poppler (pdftoppm / pdftocairo) is reachable."""
    return shutil.which("pdftoppm") is not None or shutil.which("pdftoppm.exe") is not None


def extract_text(
    path: Path,
    tesseract_cmd: str | None = None,
    lang: str = "slv+eng",
    dpi: int = 300,
    psm: int = 6,
) -> OCRResult:
    """Extract text from a scanned PDF using Tesseract OCR.

    Args:
        path: Path to the PDF.
        tesseract_cmd: Optional explicit path to the tesseract binary
            (e.g. ``C:/Program Files/Tesseract-OCR/tesseract.exe``).
        lang: Tesseract language string, e.g. ``"slv+eng"``.
        dpi: Rasterization DPI. 300 is a good default for invoices.
        psm: Tesseract page segmentation mode (6 = uniform block).

    Returns:
        OCRResult with text, page count, and per-page confidences.

    Raises:
        FileNotFoundError: if ``path`` does not exist.
        OCRError: on any OCR/Poppler/Tesseract failure.
    """
    if not path.exists():
        raise FileNotFoundError(f"PDF not found: {path}")

    _configure_tesseract(tesseract_cmd)

    logger.debug("OCR: rasterizing {} at {} DPI", path.name, dpi)
    images = _pdf_to_images(path, dpi)

    pages_text: list[str] = []
    page_confs: list[float] = []

    for idx, image in enumerate(images, start=1):
        try:
            page_text, avg_conf = _ocr_image(image, lang=lang, psm=psm)
        except OCRError:
            raise
        except Exception as exc:
            logger.warning("OCR page {} of {} failed: {}", idx, path.name, exc)
            page_text, avg_conf = "", 0.0

        pages_text.append(page_text)
        page_confs.append(avg_conf)

        logger.debug(
            "OCR page {}/{}: {} chars, avg conf {:.1f}",
            idx, len(images), len(page_text), avg_conf,
        )

    combined = "\n\n".join(pages_text)
    text = normalize_whitespace(combined)

    overall_conf = (
        sum(page_confs) / len(page_confs) if page_confs else 0.0
    )

    return OCRResult(
        text=text,
        page_count=len(images),
        char_count=len(text),
        method="ocr",
        dpi=dpi,
        lang=lang,
        psm=psm,
        avg_confidence=overall_conf,
        page_confidences=page_confs,
    )