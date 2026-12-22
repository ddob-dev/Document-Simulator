"""Tests for receipt simulator (step 4)."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from invoicebot.simulator.generator import generate
from invoicebot.simulator.validators import validate_ti_vat


def test_generate_receipts_creates_files(tmp_path: Path):
    m = generate(count=3, out_dir=tmp_path, seed=42, doc_type="receipt")
    assert m["count"] == 3

    pdfs = sorted((tmp_path / "pdf").glob("RCP-*.pdf"))
    gts = sorted((tmp_path / "ground_truth").glob("RCP-*.json"))
    assert len(pdfs) == 3
    assert len(gts) == 3
    assert all(e["doc_type"] == "receipt" for e in m["entries"])


def test_receipt_ground_truth_consistent(tmp_path: Path):
    generate(count=5, out_dir=tmp_path, seed=42, doc_type="receipt")

    for gt in (tmp_path / "ground_truth").glob("RCP-*.json"):
        data = json.loads(gt.read_text(encoding="utf-8"))

        # Required fields (receipt_number is REQUIRED)
        assert data["receipt_number"].startswith("RCP-")
        assert data["receipt_date"]
        assert data["payer_name"]
        assert data["payee_name"]
        assert data["payer_name"] != data["payee_name"]

        # Amount positive
        amount = Decimal(data["amount"])
        assert amount > 0

        # Payee VAT valid
        assert validate_ti_vat(data["payee_vat_id"])

        # Payment method known
        assert data["payment_method"] in {
            "cash", "card", "bank_transfer", "cheque", "other"
        }

        assert data["currency"] == "EUR"

        # No lines field (receipts don't have line items)
        assert "lines" not in data


def test_receipt_determinism(tmp_path: Path):
    generate(count=2, out_dir=tmp_path / "a", seed=123, doc_type="receipt")
    generate(count=2, out_dir=tmp_path / "b", seed=123, doc_type="receipt")

    for gt in (tmp_path / "a" / "ground_truth").glob("*.json"):
        other = tmp_path / "b" / "ground_truth" / gt.name
        assert gt.read_text(encoding="utf-8") == other.read_text(encoding="utf-8")


def test_receipt_pdf_extractable(tmp_path: Path):
    from invoicebot.extractors import extract_text_pdf

    generate(count=1, out_dir=tmp_path, seed=42, doc_type="receipt")
    pdf = next((tmp_path / "pdf").glob("RCP-*.pdf"))
    result = extract_text_pdf(pdf)
    assert result.is_digital
    assert "RECEIPT" in result.text
    assert "RCP-" in result.text
    # Receipt should have prominent "Received from:" and "Paid to:" labels
    assert "Received from" in result.text or "received from" in result.text.lower()
    assert "Paid to" in result.text or "paid to" in result.text.lower()