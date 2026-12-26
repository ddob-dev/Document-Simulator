"""Tests for purchase order simulator (step 4)."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from invoicebot.simulator.generator import generate


def test_generate_pos_creates_files(tmp_path: Path):
    m = generate(count=3, out_dir=tmp_path, seed=42, doc_type="purchase_order")
    assert m["count"] == 3

    pdfs = sorted((tmp_path / "pdf").glob("PO-*.pdf"))
    gts = sorted((tmp_path / "ground_truth").glob("PO-*.json"))
    assert len(pdfs) == 3
    assert len(gts) == 3
    assert all(e["doc_type"] == "purchase_order" for e in m["entries"])


def test_po_ground_truth_consistent(tmp_path: Path):
    generate(count=5, out_dir=tmp_path, seed=42, doc_type="purchase_order")

    for gt in (tmp_path / "ground_truth").glob("PO-*.json"):
        data = json.loads(gt.read_text(encoding="utf-8"))

        assert data["po_number"].startswith("PO-")
        assert data["po_date"]
        assert data["supplier_name"]
        assert data["buyer_name"]
        assert data["supplier_name"] != data["buyer_name"]

        # Dates valid, delivery >= PO date
        pd = date.fromisoformat(data["po_date"])
        dd = date.fromisoformat(data["delivery_date"])
        assert dd >= pd

        # Amounts consistent
        net = Decimal(data["amount_net"])
        vat = Decimal(data["amount_vat"])
        gross = Decimal(data["amount_gross"])
        assert abs(net + vat - gross) <= Decimal("0.01")

        line_sum = sum(Decimal(l["total"]) for l in data["lines"])
        assert abs(line_sum - net) <= Decimal("0.01")

        assert len(data["lines"]) >= 1
        assert data["currency"] == "EUR"
        assert data["terms"]


def test_po_pdf_extractable(tmp_path: Path):
    from invoicebot.extractors import extract_text_pdf

    generate(count=1, out_dir=tmp_path, seed=42, doc_type="purchase_order")
    pdf = next((tmp_path / "pdf").glob("PO-*.pdf"))
    result = extract_text_pdf(pdf)
    assert result.is_digital
    assert "PURCHASE ORDER" in result.text
    assert "PO-" in result.text


def test_po_determinism(tmp_path: Path):
    generate(count=2, out_dir=tmp_path / "a", seed=123, doc_type="purchase_order")
    generate(count=2, out_dir=tmp_path / "b", seed=123, doc_type="purchase_order")

    for gt in (tmp_path / "a" / "ground_truth").glob("*.json"):
        other = tmp_path / "b" / "ground_truth" / gt.name
        assert gt.read_text(encoding="utf-8") == other.read_text(encoding="utf-8")