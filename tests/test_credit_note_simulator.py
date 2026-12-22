"""Tests for credit note simulator (step 4)."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from invoicebot.simulator.generator import generate
from invoicebot.simulator.validators import validate_ti_vat


def test_generate_credit_notes_creates_files(tmp_path: Path):
    m = generate(count=3, out_dir=tmp_path, seed=42, doc_type="credit_note")
    assert m["count"] == 3

    pdfs = sorted((tmp_path / "pdf").glob("CRN-*.pdf"))
    gts = sorted((tmp_path / "ground_truth").glob("CRN-*.json"))
    assert len(pdfs) == 3
    assert len(gts) == 3
    assert all(e["doc_type"] == "credit_note" for e in m["entries"])


def test_credit_note_ground_truth_consistent(tmp_path: Path):
    generate(count=5, out_dir=tmp_path, seed=42, doc_type="credit_note")

    for gt in (tmp_path / "ground_truth").glob("CRN-*.json"):
        data = json.loads(gt.read_text(encoding="utf-8"))

        # Required
        assert data["credit_number"].startswith("CRN-")
        assert data["credit_date"]
        assert data["vendor_name"]
        assert data["customer_name"]
        assert data["vendor_name"] != data["customer_name"]

        # VAT valid
        assert validate_ti_vat(data["vendor_vat_id"])
        assert validate_ti_vat(data["customer_vat_id"])

        # Amounts consistent
        net = Decimal(data["amount_net"])
        vat = Decimal(data["amount_vat"])
        gross = Decimal(data["amount_gross"])
        assert abs(net + vat - gross) <= Decimal("0.01")

        line_sum = sum(Decimal(l["total"]) for l in data["lines"])
        assert abs(line_sum - net) <= Decimal("0.01")

        # Reason in known set
        assert data["reason"] in {"return", "discount", "correction", "other"}

        # vat_rate present
        assert data["vat_rate"] is not None

        # Original invoice number may be None or RAC-*
        orig = data["original_invoice_number"]
        assert orig is None or orig.startswith("RAC-")

        assert data["currency"] == "EUR"


def test_credit_note_determinism(tmp_path: Path):
    generate(count=2, out_dir=tmp_path / "a", seed=123, doc_type="credit_note")
    generate(count=2, out_dir=tmp_path / "b", seed=123, doc_type="credit_note")

    for gt in (tmp_path / "a" / "ground_truth").glob("*.json"):
        other = tmp_path / "b" / "ground_truth" / gt.name
        assert gt.read_text(encoding="utf-8") == other.read_text(encoding="utf-8")


def test_credit_note_pdf_extractable(tmp_path: Path):
    from invoicebot.extractors import extract_text_pdf

    generate(count=1, out_dir=tmp_path, seed=42, doc_type="credit_note")
    pdf = next((tmp_path / "pdf").glob("CRN-*.pdf"))
    result = extract_text_pdf(pdf)
    assert result.is_digital
    assert "CREDIT NOTE" in result.text
    assert "CRN-" in result.text