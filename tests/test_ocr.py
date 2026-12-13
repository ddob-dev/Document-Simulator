"""Tests for invoicebot.extractors.ocr."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from invoicebot.extractors import OCRError, extract_text_ocr
from invoicebot.extractors.ocr import is_poppler_available, is_tesseract_available
from invoicebot.simulator import generate

import shutil

# ---------------------------------------------------------------- fixtures


def _ocr_available() -> bool:
    return is_tesseract_available() and is_poppler_available()


requires_ocr = pytest.mark.skipif(
    not _ocr_available(),
    reason="Tesseract and/or Poppler not installed",
)


@pytest.fixture()
def scanned_pdf(tmp_path: Path) -> Path:
    """Generate one simulated invoice + degraded scan; return scanned path."""
    generate(count=1, out_dir=tmp_path / "sim", seed=7, with_scans=True)
    scans = list((tmp_path / "sim" / "pdf_scanned").glob("*.pdf"))
    assert len(scans) == 1
    return scans[0]


@pytest.fixture()
def scanned_pdf_with_gt(tmp_path: Path) -> tuple[Path, dict]:
    """Scanned PDF + its ground-truth dict."""
    generate(count=1, out_dir=tmp_path / "sim", seed=7, with_scans=True)
    scans = list((tmp_path / "sim" / "pdf_scanned").glob("*.pdf"))
    assert len(scans) == 1
    scanned = scans[0]
    gt_path = tmp_path / "sim" / "ground_truth" / f"{scanned.stem}.json"
    gt = json.loads(gt_path.read_text(encoding="utf-8"))
    return scanned, gt


# ---------------------------------------------------------------- unit tests


def test_missing_file_raises():
    with pytest.raises(FileNotFoundError):
        extract_text_ocr(Path("/nonexistent/missing.pdf"))


def test_invalid_pdf_raises(tmp_path: Path):
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"this is not a valid PDF")
    # Either OCRError (Poppler failure) or FileNotFoundError-like message
    with pytest.raises(OCRError):
        extract_text_ocr(bad)


@pytest.mark.skipif(not is_tesseract_available(), reason="Tesseract missing")
def test_missing_poppler_raises_clear_error(tmp_path: Path, monkeypatch):
    """If Poppler is not in PATH, the error message must mention Poppler."""
    generate(count=1, out_dir=tmp_path / "sim", seed=1)
    pdf = next((tmp_path / "sim" / "pdf").glob("*.pdf"))

    # Force pdf2image to fail by clearing PATH lookups
    import invoicebot.extractors.ocr as ocr_mod

    def _fail(*args, **kwargs):
        raise RuntimeError("Unable to get page count. Is poppler installed?")

    monkeypatch.setattr(ocr_mod, "convert_from_path", _fail)
    with pytest.raises(OCRError, match="Poppler"):
        extract_text_ocr(pdf)


# ---------------------------------------------------------------- integration (requires OCR stack)


@requires_ocr
def test_ocr_on_scanned_pdf(scanned_pdf: Path):
    result = extract_text_ocr(scanned_pdf, dpi=200, psm=6)
    assert result.method == "ocr"
    assert result.page_count == 1
    assert result.char_count > 50
    assert result.dpi == 200
    assert "slv" in result.lang
    assert 0.0 <= result.avg_confidence <= 100.0
    assert len(result.page_confidences) == 1


@requires_ocr
def test_ocr_extracts_invoice_number(scanned_pdf_with_gt):
    pdf, gt = scanned_pdf_with_gt
    result = extract_text_ocr(pdf, dpi=300, psm=6)

    invoice_number = gt["invoice_number"]
    # OCR may add spaces/dashes; use a lenient check on the numeric part
    numeric = invoice_number.replace("-", "")
    found_loose = any(
        token in result.text.replace(" ", "").replace("-", "")
        for token in (invoice_number, numeric)
    )
    assert found_loose, (
        f"Invoice number {invoice_number} not found in OCR text.\n"
        f"Sample: {result.text[:300]}"
    )


@requires_ocr
def test_ocr_confidence_is_plausible(scanned_pdf: Path):
    result = extract_text_ocr(scanned_pdf, dpi=200)
    # With clean synthetic invoices + mild degradation, confidence should be decent
    assert result.avg_confidence > 20, (
        f"Unexpectedly low OCR confidence: {result.avg_confidence}"
    )


# ---------------------------------------------------------------- CLI integration


@requires_ocr
def test_process_falls_back_to_ocr(tmp_path: Path, monkeypatch):
    from typer.testing import CliRunner

    from invoicebot.cli import app

    generate(count=1, out_dir=tmp_path / "sim", seed=7, with_scans=True)
    scanned = next((tmp_path / "sim" / "pdf_scanned").glob("*.pdf"))

    monkeypatch.chdir(tmp_path)
    inbox = Path("inbox")
    inbox.mkdir()
    shutil.copy(scanned, inbox / scanned.name)

    runner = CliRunner()
    result = runner.invoke(app, ["process", "inbox", "--no-llm"])
    assert result.exit_code == 0, result.output

    processed = list(Path("processed").glob("*.json"))
    assert len(processed) == 1
    data = json.loads(processed[0].read_text(encoding="utf-8"))
    assert data["method"] == "ocr"
    assert data["ocr_required"] is False
    assert data["char_count"] > 50
    assert "ocr_dpi" in data
    assert "ocr_lang" in data
    assert "ocr_avg_confidence" in data


@requires_ocr
def test_process_no_ocr_flag(tmp_path: Path, monkeypatch):
    from typer.testing import CliRunner

    from invoicebot.cli import app

    generate(count=1, out_dir=tmp_path / "sim", seed=7, with_scans=True)
    scanned = next((tmp_path / "sim" / "pdf_scanned").glob("*.pdf"))

    monkeypatch.chdir(tmp_path)
    inbox = Path("inbox")
    inbox.mkdir()
    shutil.copy(scanned, inbox / scanned.name)

    runner = CliRunner()
    result = runner.invoke(app, ["process", "inbox", "--no-ocr", "--no-llm"])
    assert result.exit_code == 0, result.output

    data = json.loads(next(Path("processed").glob("*.json")).read_text(encoding="utf-8"))
    # Without OCR fallback, method stays "needs_ocr" and ocr_required is True
    assert data["method"] == "needs_ocr"
    assert data["ocr_required"] is True
    assert "ocr_dpi" not in data