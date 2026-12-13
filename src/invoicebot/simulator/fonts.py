"""Font discovery & registration for ReportLab PDF generation."""

from __future__ import annotations

from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

REGULAR_NAME = "InvoiceSans"
BOLD_NAME = "InvoiceSans-Bold"

_registered = False

# Candidate font pairs, in priority order.
# Each tuple: (regular_path, bold_path_or_None)
_CANDIDATES: list[tuple[Path, Path | None]] = [
    # Project-local (preferred)
    (Path("config/fonts/DejaVuSans.ttf"), Path("config/fonts/DejaVuSans-Bold.ttf")),
    (Path("config/fonts/DejaVuSans.ttf"), None),
    # Linux
    (Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
     Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")),
    (Path("/usr/share/fonts/TTF/DejaVuSans.ttf"),
     Path("/usr/share/fonts/TTF/DejaVuSans-Bold.ttf")),
    # macOS
    (Path("/Library/Fonts/DejaVuSans.ttf"), None),
    (Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
     Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf")),
    # Windows
    (Path("C:/Windows/Fonts/DejaVuSans.ttf"), Path("C:/Windows/Fonts/DejaVuSans-Bold.ttf")),
    (Path("C:/Windows/Fonts/arial.ttf"), Path("C:/Windows/Fonts/arialbd.ttf")),
    (Path("C:/Windows/Fonts/calibri.ttf"), Path("C:/Windows/Fonts/calibrib.ttf")),
    (Path("C:/Windows/Fonts/segoeui.ttf"), Path("C:/Windows/Fonts/segoeuib.ttf")),
]


def find_fonts() -> tuple[Path, Path | None]:
    """Return (regular, bold_or_None) font paths, or raise with guidance."""
    for regular, bold in _CANDIDATES:
        if regular.exists():
            bold_path = bold if bold and bold.exists() else None
            return regular, bold_path
    raise FileNotFoundError(
        "No TTF font with Slovene (č š ž) support found.\n\n"
        "Fix: download DejaVuSans.ttf (and optionally DejaVuSans-Bold.ttf) from\n"
        "     https://github.com/dejavu-fonts/dejavu-fonts/releases\n"
        "and place them in:  config/fonts/\n\n"
        "Looked in: \n  - " + "\n  - ".join(str(p) for p, _ in _CANDIDATES)
    )


def register_fonts() -> tuple[str, str]:
    """Register fonts with ReportLab. Idempotent. Returns font names."""
    global _registered
    if _registered:
        return REGULAR_NAME, BOLD_NAME

    regular, bold = find_fonts()
    pdfmetrics.registerFont(TTFont(REGULAR_NAME, str(regular)))
    if bold is not None:
        pdfmetrics.registerFont(TTFont(BOLD_NAME, str(bold)))
    else:
        # Fall back to regular for bold
        pdfmetrics.registerFont(TTFont(BOLD_NAME, str(regular)))

    _registered = True
    return REGULAR_NAME, BOLD_NAME