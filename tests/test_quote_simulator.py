"""Tests for quote simulator (step 4)."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from invoicebot.simulator.generator import generate


def test_generate_quotes_creates_files(tmp_path: Path):
    m = generate(count=3, out_dir=tmp_path, seed=42, doc_type="quote")
    assert m["count"] == 3
    assert (tmp_path / "manifest.json").exists()

    pdfs = sorted((tmp_path / "pdf").glob("QTE-*.pdf"))
    gts = sorted((tmp_path / "ground_truth").glob("QTE-*.json"))
    assert len(pdfs) == 3
    assert len(gts) == 3
    assert all(e["doc_type"] == "quote" for e in m["entries"])


def test_quote_ground_truth_consistent(tmp_path: Path):
    generate(count=5, out_dir=tmp_path, seed=42, doc_type="quote")

    for gt in (tmp_path / "ground_truth").glob("QTE-*.json"):
        data = json.loads(gt.read_text(encoding="utf-8"))

        # Required fields
        assert data["quote_number"].startswith("QTE-")
        assert data["quote_date"]
        assert data["vendor_name"]
        assert data["customer_name"]
        assert data["vendor_name"] != data["customer_name"]

        # Dates valid ISO, valid_until after quote_date
        qd = date.fromisoformat(data["quote_date"])
        vu = date.fromisoformat(data["valid_until"])
        assert vu > qd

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


def test_quote_determinism(tmp_path: Path):
    generate(count=2, out_dir=tmp_path / "a", seed=123, doc_type="quote")
    generate(count=2, out_dir=tmp_path / "b", seed=123, doc_type="quote")

    for gt in (tmp_path / "a" / "ground_truth").glob("*.json"):
        other = tmp_path / "b" / "ground_truth" / gt.name
        assert gt.read_text(encoding="utf-8") == other.read_text(encoding="utf-8")


def test_quote_pdf_extractable(tmp_path: Path):
    from invoicebot.extractors import extract_text_pdf

    generate(count=1, out_dir=tmp_path, seed=42, doc_type="quote")
    pdf = next((tmp_path / "pdf").glob("QTE-*.pdf"))
    result = extract_text_pdf(pdf)
    assert result.is_digital
    assert "QUOTATION" in result.text
    assert "QTE-" in result.text