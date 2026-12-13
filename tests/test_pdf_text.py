"""Tests for invoicebot.extractors.pdf_text."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from invoicebot.extractors import PDFExtractionError, extract_text
from invoicebot.simulator import generate


# ---------------------------------------------------------------- helpers


def _amount_variants(value: str) -> list[str]:
    """Return all plausible string representations of an amount.

    ``"1234.56"`` → ``["1234.56", "1234,56", "1,234.56", "1.234,56"]``
    """
    variants: list[str] = [value, value.replace(".", ",")]
    try:
        f = float(value)
        # English style: 1,234.56
        variants.append(f"{f:,.2f}")
        # Slovene style: 1.234,56
        variants.append(
            f"{f:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        )
    except (ValueError, TypeError):
        pass
    # De-duplicate while preserving order
    return list(dict.fromkeys(variants))


# ---------------------------------------------------------------- fixtures


@pytest.fixture()
def simulated_pdf(tmp_path: Path) -> Path:
    """Generate one invoice and return its PDF path."""
    generate(count=1, out_dir=tmp_path / "sim", seed=42)
    pdfs = list((tmp_path / "sim" / "pdf").glob("*.pdf"))
    assert len(pdfs) == 1
    return pdfs[0]


# ---------------------------------------------------------------- extractor


def test_extracts_digital_pdf(simulated_pdf: Path):
    result = extract_text(simulated_pdf)
    assert result.is_digital
    assert result.method == "digital"
    assert result.page_count == 1
    assert result.char_count > 100
    assert len(result.text) == result.char_count


def test_extracted_text_contains_key_fields(tmp_path: Path):
    generate(count=1, out_dir=tmp_path / "sim", seed=42)
    pdf = next((tmp_path / "sim" / "pdf").glob("*.pdf"))
    gt = json.loads(
        (tmp_path / "sim" / "ground_truth" / f"{pdf.stem}.json").read_text(encoding="utf-8")
    )

    result = extract_text(pdf)

    # Invoice number appears verbatim
    assert gt["invoice_number"] in result.text

    # First word of vendor name (multi-word names may break across lines)
    assert gt["vendor_name"].split()[0] in result.text

    # Gross amount appears in any of its formatted forms
    variants = _amount_variants(gt["amount_gross"])
    assert any(v in result.text for v in variants), (
        f"None of {variants} found in extracted text"
    )


def test_small_text_classified_as_needs_ocr(tmp_path: Path):
    """A PDF with too little text should be flagged for OCR."""
    from reportlab.pdfgen import canvas

    pdf_path = tmp_path / "tiny.pdf"
    c = canvas.Canvas(str(pdf_path))
    c.drawString(100, 750, "hi")
    c.save()

    result = extract_text(pdf_path, min_chars=100)
    assert result.method == "needs_ocr"
    assert result.char_count < 100


def test_file_not_found_raises():
    with pytest.raises(FileNotFoundError):
        extract_text(Path("/nonexistent/missing.pdf"))


def test_invalid_pdf_raises(tmp_path: Path):
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"this is not a valid PDF file")
    with pytest.raises(PDFExtractionError):
        extract_text(bad)


@pytest.mark.parametrize("template", ["A", "B", "C"])
def test_all_templates_extractable(tmp_path: Path, template: str):
    generate(count=1, out_dir=tmp_path / "sim", seed=7, template=template)
    pdf = next((tmp_path / "sim" / "pdf").glob("*.pdf"))
    result = extract_text(pdf)
    assert result.is_digital
    assert "RAC-" in result.text


# ---------------------------------------------------------------- CLI integration
#
# Notes:
# - Uses monkeypatch.chdir instead of CliRunner.isolated_filesystem
#   (the latter isn't available in Typer's CliRunner).
# - Uses --no-llm so tests don't require a running Ollama instance.
#   These tests verify text-extraction wiring, not LLM extraction.


def test_process_cli_creates_processed_json(tmp_path: Path, monkeypatch):
    from typer.testing import CliRunner

    from invoicebot.cli import app

    generate(count=2, out_dir=tmp_path / "sim", seed=42)
    pdf_dir = tmp_path / "sim" / "pdf"

    monkeypatch.chdir(tmp_path)
    inbox = Path("inbox")
    inbox.mkdir()
    for pdf in pdf_dir.glob("*.pdf"):
        shutil.copy(pdf, inbox / pdf.name)

    runner = CliRunner()
    result = runner.invoke(app, ["process", "inbox", "--no-llm"])
    assert result.exit_code == 0, result.output

    processed = sorted(Path("processed").glob("*.json"))
    assert len(processed) == 2
    for p in processed:
        data = json.loads(p.read_text(encoding="utf-8"))
        assert data["stage"] == "text_extracted"
        assert data["method"] == "digital"
        assert data["char_count"] > 100
        assert data["ocr_required"] is False
        assert "RAC-" in data["text"]


def test_process_cli_skips_already_done(tmp_path: Path, monkeypatch):
    from typer.testing import CliRunner

    from invoicebot.cli import app

    generate(count=1, out_dir=tmp_path / "sim", seed=42)
    pdf_dir = tmp_path / "sim" / "pdf"

    monkeypatch.chdir(tmp_path)
    inbox = Path("inbox")
    inbox.mkdir()
    for pdf in pdf_dir.glob("*.pdf"):
        shutil.copy(pdf, inbox / pdf.name)

    runner = CliRunner()

    # First run – processes
    r1 = runner.invoke(app, ["process", "inbox", "--no-llm"])
    assert r1.exit_code == 0
    assert len(list(Path("processed").glob("*.json"))) == 1

    # Second run – should skip
    r2 = runner.invoke(app, ["process", "inbox", "--no-llm"])
    assert r2.exit_code == 0
    assert len(list(Path("processed").glob("*.json"))) == 1

    # Force – reprocesses (still only 1 file, overwritten)
    r3 = runner.invoke(app, ["process", "inbox", "--no-llm", "--force"])
    assert r3.exit_code == 0
    assert len(list(Path("processed").glob("*.json"))) == 1


def test_process_cli_dry_run(tmp_path: Path, monkeypatch):
    from typer.testing import CliRunner

    from invoicebot.cli import app

    generate(count=3, out_dir=tmp_path / "sim", seed=1)
    pdf_dir = tmp_path / "sim" / "pdf"

    monkeypatch.chdir(tmp_path)
    inbox = Path("inbox")
    inbox.mkdir()
    for pdf in pdf_dir.glob("*.pdf"):
        shutil.copy(pdf, inbox / pdf.name)

    runner = CliRunner()
    result = runner.invoke(app, ["process", "inbox", "--no-llm", "--dry-run"])
    assert result.exit_code == 0
    # Dry run must not write anything
    assert not Path("processed").exists()