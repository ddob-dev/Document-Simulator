"""Integration tests for the review workflow (M7)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from invoicebot.cli import app

runner = CliRunner()


# ---------------------------------------------------------------- helpers


def _make_review_record(
    root: Path,
    doc_id: str = "abc123def4567890",
    invoice_number: str = "RAC-2025-0042",
    confidence: float = 0.45,
    with_pdf: bool = True,
) -> Path:
    """Create a review/ record with optional matching PDF."""
    review = root / "review"
    review.mkdir(parents=True, exist_ok=True)

    data = {
        "stage": "needs_review",
        "method": "digital",
        "doc_id": doc_id,
        "source_path": f"inbox/{doc_id}.pdf",
        "extracted_at": "2025-03-15T10:00:00",
        "page_count": 1,
        "char_count": 500,
        "ocr_required": False,
        "text": "Some text",
        "invoice": {
            "invoice_number": invoice_number,
            "invoice_date": "2025-03-15",
            "due_date": "2025-04-15",
            "vendor_name": "ACME d.o.o.",
            "vendor_vat_id": "TI12345679",
            "vendor_address": "Slovenska 1, 1000 Ljubljana",
            "vendor_iban": "TI56200001234567891",
            "customer_name": "Kupec d.d.",
            "customer_vat_id": "TI87654321",
            "amount_net": "100.00",
            "amount_vat": "22.00",
            "amount_gross": "122.00",
            "vat_rate": "22.0",
            "currency": "EUR",
            "lines": [
                {"description": "X", "quantity": "1",
                 "unit_price": "100.00", "total": "100.00"},
            ],
            "reference": "SI00 999999",
            "payment_purpose": None,
            "notes": None,
        },
        "validation": {
            "confidence": confidence,
            "warnings": ["Manjka kritično polje: vendor_name"],
            "needs_review": True,
            "critical_missing": ["vendor_name"],
        },
    }
    path = review / f"{doc_id}.json"
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    if with_pdf:
        (review / f"{doc_id}.pdf").write_bytes(b"%PDF-1.4 fake")

    return path


# ---------------------------------------------------------------- list


def test_review_list_empty(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["review", "list"])
    assert result.exit_code == 0, result.output
    assert "no documents" in result.output.lower()


def test_review_list_shows_pending(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _make_review_record(Path.cwd())
    result = runner.invoke(app, ["review", "list"])
    assert result.exit_code == 0, result.output
    assert "abc123def4567890" in result.output
    assert "RAC-2025-0042" in result.output
    assert "0.45" in result.output


def test_review_list_handles_multiple(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = Path.cwd()
    _make_review_record(root, doc_id="aaa111", invoice_number="RAC-1", confidence=0.3)
    _make_review_record(root, doc_id="bbb222", invoice_number="RAC-2", confidence=0.6)
    result = runner.invoke(app, ["review", "list"])
    assert result.exit_code == 0, result.output
    assert "2 document" in result.output


# ---------------------------------------------------------------- approve


def test_review_approve_moves_files(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = Path.cwd()
    _make_review_record(root, doc_id="abc123def4567890")
    assert (root / "review" / "abc123def4567890.json").exists()

    result = runner.invoke(app, ["review", "approve", "abc123def4567890"])
    assert result.exit_code == 0, result.output
    assert "approved" in result.output.lower()

    # review/ should be empty
    assert not (root / "review" / "abc123def4567890.json").exists()
    assert not (root / "review" / "abc123def4567890.pdf").exists()

    # processed/ should have both JSON and PDF
    assert (root / "processed" / "abc123def4567890.json").exists()
    assert (root / "processed" / "abc123def4567890.pdf").exists()

    # Verify record content
    data = json.loads(
        (root / "processed" / "abc123def4567890.json").read_text(encoding="utf-8")
    )
    assert data["stage"] == "approved"
    assert data["validation"]["needs_review"] is False
    assert data["validation"]["manually_approved"] is True
    assert "approved_at" in data["validation"]


def test_review_approve_unknown_id_fails(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["review", "approve", "nonexistent"])
    assert result.exit_code == 2
    assert "not in review" in result.output.lower()


def test_review_approve_already_processed_fails(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = Path.cwd()
    _make_review_record(root, doc_id="abc123")
    processed = root / "processed"
    processed.mkdir()
    (processed / "abc123.json").write_text("{}", encoding="utf-8")

    result = runner.invoke(app, ["review", "approve", "abc123"])
    assert result.exit_code == 2
    assert "already" in result.output.lower()


# ---------------------------------------------------------------- reject


def test_review_reject_moves_files(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = Path.cwd()
    _make_review_record(root, doc_id="abc123def4567890")

    result = runner.invoke(
        app, ["review", "reject", "abc123def4567890", "--reason", "slab OCR"]
    )
    assert result.exit_code == 0, result.output
    assert "rejected" in result.output.lower()

    assert not (root / "review" / "abc123def4567890.json").exists()
    assert (root / "rejected" / "abc123def4567890.json").exists()
    assert (root / "rejected" / "abc123def4567890.pdf").exists()

    data = json.loads(
        (root / "rejected" / "abc123def4567890.json").read_text(encoding="utf-8")
    )
    assert data["stage"] == "rejected_manually"
    assert data["validation"]["rejection_reason"] == "slab OCR"


def test_review_reject_unknown_id_fails(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["review", "reject", "nonexistent"])
    assert result.exit_code == 2


# ---------------------------------------------------------------- show


def test_show_reads_from_review(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = Path.cwd()
    _make_review_record(root, doc_id="abc123def4567890")

    result = runner.invoke(app, ["show", "abc123def4567890"])
    assert result.exit_code == 0, result.output
    assert "RAC-2025-0042" in result.output
    assert "review" in result.output.lower()  # location hint


def test_show_unknown_id_fails(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["show", "nonexistent"])
    assert result.exit_code == 2


# ---------------------------------------------------------------- stats


def test_stats_counts_review(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = Path.cwd()
    _make_review_record(root, doc_id="aaa", with_pdf=False)
    _make_review_record(root, doc_id="bbb", with_pdf=False)

    result = runner.invoke(app, ["stats"])
    assert result.exit_code == 0, result.output
    assert "review" in result.output.lower()
    assert "needs_review" in result.output
    # Should show 2 records total
    assert "2" in result.output