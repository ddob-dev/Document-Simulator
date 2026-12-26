"""Tests for contract simulator (A2)."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from invoicebot.simulator.generator import generate
from invoicebot.simulator.validators import validate_ti_iban, validate_ti_vat


# ---------------------------------------------------------------- generation


def test_generate_contracts_creates_files(tmp_path: Path):
    m = generate(count=5, out_dir=tmp_path, seed=42, doc_type="contract")
    assert m["count"] == 5
    assert (tmp_path / "manifest.json").exists()

    pdfs = sorted((tmp_path / "pdf").glob("CON-*.pdf"))
    gts = sorted((tmp_path / "ground_truth").glob("CON-*.json"))
    assert len(pdfs) == 5
    assert len(gts) == 5
    assert len(m["entries"]) == 5
    assert all(e["doc_type"] == "contract" for e in m["entries"])
    assert all(e["template"] == "contract" for e in m["entries"])


def test_generate_mixed_mode(tmp_path: Path):
    """v1.4: mixed cycles through all 8 doc types."""
    m = generate(count=16, out_dir=tmp_path, seed=42, doc_type="mixed")
    assert m["count"] == 16

    # 16 documents / 8 types = 2 of each
    assert len(list((tmp_path / "pdf").glob("RAC-*.pdf"))) == 2
    assert len(list((tmp_path / "pdf").glob("CON-*.pdf"))) == 2
    assert len(list((tmp_path / "pdf").glob("QTE-*.pdf"))) == 2
    assert len(list((tmp_path / "pdf").glob("RCP-*.pdf"))) == 2
    assert len(list((tmp_path / "pdf").glob("CRN-*.pdf"))) == 2
    assert len(list((tmp_path / "pdf").glob("PO-*.pdf"))) == 2
    assert len(list((tmp_path / "pdf").glob("DN-*.pdf"))) == 2
    assert len(list((tmp_path / "pdf").glob("PF-*.pdf"))) == 2

    types = [e["doc_type"] for e in m["entries"]]
    expected_cycle = [
        "invoice", "contract", "quote", "receipt", "credit_note",
        "purchase_order", "delivery_note", "proforma_invoice",
    ] * 2
    assert types == expected_cycle


def test_invalid_doc_type_raises(tmp_path: Path):
    with pytest.raises(ValueError):
        generate(count=1, out_dir=tmp_path, doc_type="bogus")


# ---------------------------------------------------------------- ground truth


def test_contract_ground_truth_consistent(tmp_path: Path):
    generate(count=10, out_dir=tmp_path, seed=42, doc_type="contract")

    for gt in (tmp_path / "ground_truth").glob("CON-*.json"):
        data = json.loads(gt.read_text(encoding="utf-8"))

        # Required fields
        assert data["party_a_name"]
        assert data["party_b_name"]
        assert data["party_a_name"] != data["party_b_name"]
        assert data["contract_number"].startswith("CON-")

        # VAT IDs valid (TI fictional code)
        assert validate_ti_vat(data["party_a_vat_id"])
        assert validate_ti_vat(data["party_b_vat_id"])

        # Payment terms is int in range
        assert isinstance(data["payment_terms"], int)
        assert 0 <= data["payment_terms"] <= 365

        # Obligations non-empty
        assert isinstance(data["key_obligations"], list)
        assert len(data["key_obligations"]) >= 3
        assert all(isinstance(o, str) and o for o in data["key_obligations"])

        # Dates valid ISO and ordered
        cd = date.fromisoformat(data["contract_date"])
        ed = date.fromisoformat(data["effective_date"])
        end = date.fromisoformat(data["end_date"])
        assert cd <= ed <= end

        # Contract value is positive decimal string
        val = Decimal(data["contract_value"])
        assert val > 0

        # Type is one of the pool
        assert data["contract_type"] in {
            "service", "sale", "lease", "mandate", "maintenance"
        }


def test_contract_determinism(tmp_path: Path):
    generate(count=3, out_dir=tmp_path / "a", seed=123, doc_type="contract")
    generate(count=3, out_dir=tmp_path / "b", seed=123, doc_type="contract")

    for gt in (tmp_path / "a" / "ground_truth").glob("*.json"):
        other = tmp_path / "b" / "ground_truth" / gt.name
        assert (
            gt.read_text(encoding="utf-8")
            == other.read_text(encoding="utf-8")
        )


# ---------------------------------------------------------------- scans


def test_contracts_with_scans(tmp_path: Path):
    m = generate(
        count=2, out_dir=tmp_path, seed=5,
        with_scans=True, doc_type="contract",
    )
    assert (tmp_path / "pdf_scanned").exists()
    scanned = list((tmp_path / "pdf_scanned").glob("CON-*.pdf"))
    assert len(scanned) == 2
    assert all("scanned_pdf" in e for e in m["entries"])


# ---------------------------------------------------------------- extractability


def test_contract_pdf_extractable(tmp_path: Path):
    """Ensure contracts produce valid text-extractable PDFs."""
    from invoicebot.extractors import extract_text_pdf

    generate(count=1, out_dir=tmp_path, seed=42, doc_type="contract")
    pdf = next((tmp_path / "pdf").glob("CON-*.pdf"))

    result = extract_text_pdf(pdf)
    assert result.is_digital
    assert "CONTRACT" in result.text
    assert "CON-" in result.text


def test_contract_pdf_contains_all_parties(tmp_path: Path):
    """Sanity: party names appear in extracted text."""
    from invoicebot.extractors import extract_text_pdf

    generate(count=1, out_dir=tmp_path, seed=42, doc_type="contract")
    pdf = next((tmp_path / "pdf").glob("CON-*.pdf"))
    gt = json.loads(
        (tmp_path / "ground_truth" / f"{pdf.stem}.json").read_text(encoding="utf-8")
    )

    text = extract_text_pdf(pdf).text
    # First word of each party name should appear
    assert gt["party_a_name"].split()[0] in text
    assert gt["party_b_name"].split()[0] in text


# ---------------------------------------------------------------- mixed manifest


def test_mixed_manifest_has_both_types(tmp_path: Path):
    """v1.4: mixed cycles through all 8 doc types.

    With count=16, each type appears exactly 2×.
    """
    m = generate(count=16, out_dir=tmp_path, seed=42, doc_type="mixed")
    types = [e["doc_type"] for e in m["entries"]]
    assert types.count("invoice") == 2
    assert types.count("contract") == 2
    assert types.count("quote") == 2
    assert types.count("receipt") == 2
    assert types.count("credit_note") == 2
    assert types.count("purchase_order") == 2
    assert types.count("delivery_note") == 2
    assert types.count("proforma_invoice") == 2
    # All 8 prefix groups exist
    assert len(list((tmp_path / "pdf").glob("RAC-*.pdf"))) == 2
    assert len(list((tmp_path / "pdf").glob("CON-*.pdf"))) == 2
    assert len(list((tmp_path / "pdf").glob("QTE-*.pdf"))) == 2
    assert len(list((tmp_path / "pdf").glob("RCP-*.pdf"))) == 2
    assert len(list((tmp_path / "pdf").glob("CRN-*.pdf"))) == 2
    assert len(list((tmp_path / "pdf").glob("PO-*.pdf"))) == 2
    assert len(list((tmp_path / "pdf").glob("DN-*.pdf"))) == 2
    assert len(list((tmp_path / "pdf").glob("PF-*.pdf"))) == 2
