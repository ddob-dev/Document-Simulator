"""Tests for delivery note simulator (step 4)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from invoicebot.simulator.generator import generate
from invoicebot.simulator.validators import validate_ti_vat


def test_generate_dns_creates_files(tmp_path: Path):
    m = generate(count=3, out_dir=tmp_path, seed=42, doc_type="delivery_note")
    assert m["count"] == 3

    pdfs = sorted((tmp_path / "pdf").glob("DN-*.pdf"))
    gts = sorted((tmp_path / "ground_truth").glob("DN-*.json"))
    assert len(pdfs) == 3
    assert len(gts) == 3
    assert all(e["doc_type"] == "delivery_note" for e in m["entries"])


def test_dn_ground_truth_consistent(tmp_path: Path):
    generate(count=5, out_dir=tmp_path, seed=42, doc_type="delivery_note")

    for gt in (tmp_path / "ground_truth").glob("DN-*.json"):
        data = json.loads(gt.read_text(encoding="utf-8"))

        assert data["dn_number"].startswith("DN-")
        assert data["dn_date"]
        assert data["vendor_name"]
        assert data["customer_name"]
        assert data["vendor_name"] != data["customer_name"]

        # Dates valid
        dd = date.fromisoformat(data["dn_date"])
        dl = date.fromisoformat(data["delivery_date"])
        assert dl >= dd

        # NO PRICES – DN has no amount fields
        assert "amount_net" not in data
        assert "amount_vat" not in data
        assert "amount_gross" not in data

        # Lines have description, quantity, unit – NO unit_price, NO total
        assert len(data["lines"]) >= 1
        for line in data["lines"]:
            assert "description" in line
            assert "quantity" in line
            assert "unit" in line
            assert "unit_price" not in line, "DN line must not have unit_price"
            assert "total" not in line, "DN line must not have total"

        # VAT IDs valid
        assert validate_ti_vat(data["vendor_vat_id"])
        assert validate_ti_vat(data["customer_vat_id"])

        assert data["notes"]


def test_dn_pdf_extractable(tmp_path: Path):
    from invoicebot.extractors import extract_text_pdf

    generate(count=1, out_dir=tmp_path, seed=42, doc_type="delivery_note")
    pdf = next((tmp_path / "pdf").glob("DN-*.pdf"))
    result = extract_text_pdf(pdf)
    assert result.is_digital
    assert "DELIVERY NOTE" in result.text
    assert "DN-" in result.text
    # Should have "Quantity" and "Unit" headers (NO price columns)
    assert "Quantity" in result.text
    assert "Unit" in result.text
    # Should NOT have price-related labels
    assert "Unit price" not in result.text
    assert "Total:" not in result.text


def test_dn_determinism(tmp_path: Path):
    generate(count=2, out_dir=tmp_path / "a", seed=123, doc_type="delivery_note")
    generate(count=2, out_dir=tmp_path / "b", seed=123, doc_type="delivery_note")

    for gt in (tmp_path / "a" / "ground_truth").glob("*.json"):
        other = tmp_path / "b" / "ground_truth" / gt.name
        assert gt.read_text(encoding="utf-8") == other.read_text(encoding="utf-8")