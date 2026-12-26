"""Tests for pro-forma invoice simulator (step 4)."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from invoicebot.simulator.generator import generate
from invoicebot.simulator.validators import validate_ti_vat


def test_generate_pfs_creates_files(tmp_path: Path):
    m = generate(count=3, out_dir=tmp_path, seed=42, doc_type="proforma_invoice")
    assert m["count"] == 3

    pdfs = sorted((tmp_path / "pdf").glob("PF-*.pdf"))
    gts = sorted((tmp_path / "ground_truth").glob("PF-*.json"))
    assert len(pdfs) == 3
    assert len(gts) == 3
    assert all(e["doc_type"] == "proforma_invoice" for e in m["entries"])


def test_pf_ground_truth_consistent(tmp_path: Path):
    generate(count=5, out_dir=tmp_path, seed=42, doc_type="proforma_invoice")

    for gt in (tmp_path / "ground_truth").glob("PF-*.json"):
        data = json.loads(gt.read_text(encoding="utf-8"))

        assert data["proforma_number"].startswith("PF-")
        assert data["proforma_date"]
        assert data["vendor_name"]
        assert data["customer_name"]
        assert data["vendor_name"] != data["customer_name"]

        # Dates: valid_until >= proforma_date
        pd = date.fromisoformat(data["proforma_date"])
        vu = date.fromisoformat(data["valid_until"])
        assert vu >= pd

        # Amounts consistent
        net = Decimal(data["amount_net"])
        vat = Decimal(data["amount_vat"])
        gross = Decimal(data["amount_gross"])
        assert abs(net + vat - gross) <= Decimal("0.01")

        line_sum = sum(Decimal(l["total"]) for l in data["lines"])
        assert abs(line_sum - net) <= Decimal("0.01")

        # VAT valid
        assert validate_ti_vat(data["vendor_vat_id"])

        assert data["currency"] == "EUR"
        assert data["payment_purpose"]
        assert data["vendor_iban"]


def test_pf_pdf_extractable(tmp_path: Path):
    from invoicebot.extractors import extract_text_pdf

    generate(count=1, out_dir=tmp_path, seed=42, doc_type="proforma_invoice")
    pdf = next((tmp_path / "pdf").glob("PF-*.pdf"))
    result = extract_text_pdf(pdf)
    assert result.is_digital
    assert "PRO-FORMA INVOICE" in result.text
    assert "PF-" in result.text


def test_pf_determinism(tmp_path: Path):
    generate(count=2, out_dir=tmp_path / "a", seed=123, doc_type="proforma_invoice")
    generate(count=2, out_dir=tmp_path / "b", seed=123, doc_type="proforma_invoice")

    for gt in (tmp_path / "a" / "ground_truth").glob("*.json"):
        other = tmp_path / "b" / "ground_truth" / gt.name
        assert gt.read_text(encoding="utf-8") == other.read_text(encoding="utf-8")