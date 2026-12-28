"""CLI tests for `invoicebot export` with all 8 doc types (v1.4 step 7)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from openpyxl import load_workbook
from typer.testing import CliRunner

from invoicebot.cli import app

runner = CliRunner()


# ---------------------------------------------------------------- helpers


def _meta_record(doc_type: str, doc_id: str, number: str) -> dict:
    return {
        "stage": "validated",
        "doc_type": doc_type,
        "method": "digital",
        "doc_id": doc_id,
        "source_path": f"inbox/{number}.pdf",
        "extracted_at": "2025-03-15T10:30:00",
        "invoice": None, "contract": None, "quote": None,
        "receipt": None, "credit_note": None,
        "purchase_order": None, "delivery_note": None, "proforma_invoice": None,
        "llm": {"model": "qwen2.5:7b", "prompt_version": f"{doc_type}_v1.0",
                "temperature": 0.0, "retries": 0, "fallback_used": False,
                "duration_ms": 1000, "raw_response": "{}"},
        "validation": {"confidence": 1.0, "warnings": [],
                       "needs_review": False, "critical_missing": []},
    }


def _make_invoice(doc_id: str = "inv1", number: str = "RAC-2025-0001") -> dict:
    r = _meta_record("invoice", doc_id, number)
    r["invoice"] = {
        "invoice_number": number, "invoice_date": "2025-03-15",
        "due_date": "2025-04-15",
        "vendor_name": "ACME d.o.o.", "vendor_vat_id": "TI12345679",
        "vendor_address": "Slovenska 1, 1000 Ljubljana",
        "vendor_iban": "TI56200001234567891",
        "customer_name": "Kupec d.d.", "customer_vat_id": "TI87654321",
        "amount_net": "100.00", "amount_vat": "22.00",
        "amount_gross": "122.00", "vat_rate": "22.0", "currency": "EUR",
        "lines": [{"description": "X", "quantity": "1",
                   "unit_price": "100.00", "total": "100.00"}],
        "reference": "TI00 999999",
        "payment_purpose": None, "notes": None,
    }
    return r


def _make_contract(doc_id: str = "con1", number: str = "CON-2025-0001") -> dict:
    r = _meta_record("contract", doc_id, number)
    r["contract"] = {
        "contract_number": number, "contract_date": "2025-03-15",
        "effective_date": "2025-04-01", "end_date": "2026-03-31",
        "party_a_name": "ACME Ltd.", "party_a_vat_id": "TI12345678",
        "party_a_address": "Slovenska 1, 1000 Ljubljana",
        "party_b_name": "Customer Inc.", "party_b_vat_id": "TI87654321",
        "party_b_address": "Prešernova 5, 2000 Maribor",
        "contract_value": "12000.00", "currency": "EUR",
        "payment_terms": 30, "contract_type": "service",
        "key_obligations": ["Monthly reporting", "24/7 availability"],
        "termination_terms": "30 days written notice",
    }
    return r


def _make_quote(doc_id: str = "qte1", number: str = "QTE-2025-0001") -> dict:
    r = _meta_record("quote", doc_id, number)
    r["quote"] = {
        "quote_number": number, "quote_date": "2025-03-15",
        "valid_until": "2025-04-15",
        "vendor_name": "ACME Ltd.", "vendor_vat_id": "TI12345678",
        "vendor_address": "Slovenska 1, 1000 Ljubljana",
        "customer_name": "Customer Inc.", "customer_vat_id": "TI87654321",
        "customer_address": "Prešernova 5, 2000 Maribor",
        "amount_net": "100.00", "amount_vat": "22.00",
        "amount_gross": "122.00", "vat_rate": "22.0", "currency": "EUR",
        "lines": [{"description": "Service", "quantity": "1",
                   "unit_price": "100.00", "total": "100.00"}],
        "terms": "Payment within 30 days",
    }
    return r


def _make_receipt(doc_id: str = "rcp1", number: str = "RCP-2025-0001") -> dict:
    r = _meta_record("receipt", doc_id, number)
    r["receipt"] = {
        "receipt_number": number, "receipt_date": "2025-03-15",
        "payer_name": "John Doe", "payee_name": "ACME Ltd.",
        "payee_vat_id": "TI12345678",
        "amount": "122.00", "currency": "EUR",
        "payment_method": "card", "reference": "RAC-2024-0042",
    }
    return r


def _make_credit_note(doc_id: str = "cn1", number: str = "CRN-2025-0001") -> dict:
    r = _meta_record("credit_note", doc_id, number)
    r["credit_note"] = {
        "credit_number": number, "credit_date": "2025-03-15",
        "vendor_name": "ACME Ltd.", "vendor_vat_id": "TI12345678",
        "vendor_address": "Slovenska 1, 1000 Ljubljana",
        "customer_name": "Customer Inc.", "customer_vat_id": "TI87654321",
        "customer_address": "Prešernova 5, 2000 Maribor",
        "amount_net": "100.00", "amount_vat": "22.00",
        "amount_gross": "122.00", "vat_rate": "22.0", "currency": "EUR",
        "original_invoice_number": "RAC-2024-0042",
        "reason": "return",
        "lines": [{"description": "Returned goods", "quantity": "1",
                   "unit_price": "100.00", "total": "100.00"}],
    }
    return r


def _make_po(doc_id: str = "po1", number: str = "PO-2025-0001") -> dict:
    r = _meta_record("purchase_order", doc_id, number)
    r["purchase_order"] = {
        "po_number": number, "po_date": "2025-03-15",
        "delivery_date": "2025-04-15",
        "supplier_name": "Supplier Co.", "supplier_vat_id": "TI12345678",
        "supplier_address": "Slovenska 1, 1000 Ljubljana",
        "buyer_name": "Buyer Inc.", "buyer_vat_id": "TI87654321",
        "buyer_address": "Prešernova 5, 2000 Maribor",
        "amount_net": "100.00", "amount_vat": "22.00",
        "amount_gross": "122.00", "vat_rate": "22.0", "currency": "EUR",
        "lines": [{"description": "Widget", "quantity": "10",
                   "unit_price": "10.00", "total": "100.00"}],
        "terms": "Net 30", "reference": "RAC-2024-0042",
    }
    return r


def _make_dn(doc_id: str = "dn1", number: str = "DN-2025-0001") -> dict:
    r = _meta_record("delivery_note", doc_id, number)
    r["delivery_note"] = {
        "dn_number": number, "dn_date": "2025-03-15",
        "delivery_date": "2025-03-16",
        "vendor_name": "Vendor Co.", "vendor_vat_id": "TI12345678",
        "vendor_address": "Slovenska 1, 1000 Ljubljana",
        "customer_name": "Customer Inc.", "customer_vat_id": "TI87654321",
        "customer_address": "Prešernova 5, 2000 Maribor",
        "reference": "PO-2025-0042",
        "lines": [{"description": "Widget", "quantity": "5", "unit": "pcs"}],
        "notes": "Handle with care",
    }
    return r


def _make_pf(doc_id: str = "pf1", number: str = "PF-2025-0001") -> dict:
    r = _meta_record("proforma_invoice", doc_id, number)
    r["proforma_invoice"] = {
        "proforma_number": number, "proforma_date": "2025-03-15",
        "valid_until": "2025-04-15",
        "vendor_name": "Vendor Co.", "vendor_vat_id": "TI12345678",
        "vendor_address": "Slovenska 1, 1000 Ljubljana",
        "vendor_iban": "TI56200001234567891",
        "customer_name": "Customer Inc.", "customer_vat_id": "TI87654321",
        "customer_address": "Prešernova 5, 2000 Maribor",
        "amount_net": "100.00", "amount_vat": "22.00",
        "amount_gross": "122.00", "vat_rate": "22.0", "currency": "EUR",
        "lines": [{"description": "Service", "quantity": "1",
                   "unit_price": "100.00", "total": "100.00"}],
        "reference": "RAC-2024-0042",
        "payment_purpose": "Advance payment",
        "notes": "Pay before delivery",
    }
    return r


def _write(root: Path, record: dict) -> None:
    p = root / "processed" / f"{record['doc_id']}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")


# ---------------------------------------------------------------- per-type export


def test_export_purchase_order_excel(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _write(Path.cwd(), _make_po())

    result = runner.invoke(
        app, ["export", "--doc-type", "purchase_order", "--format", "excel"]
    )
    assert result.exit_code == 0, result.output

    xlsx = list((Path.cwd() / "output").glob("purchase_orders_*.xlsx"))
    assert len(xlsx) == 1
    wb = load_workbook(xlsx[0])
    assert set(wb.sheetnames) == {"Purchase Orders", "PO Items"}


def test_export_delivery_note_excel(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _write(Path.cwd(), _make_dn())

    result = runner.invoke(
        app, ["export", "--doc-type", "delivery_note", "--format", "excel"]
    )
    assert result.exit_code == 0, result.output

    xlsx = list((Path.cwd() / "output").glob("delivery_notes_*.xlsx"))
    assert len(xlsx) == 1
    wb = load_workbook(xlsx[0])
    assert set(wb.sheetnames) == {"Delivery Notes", "DN Items"}
    # Verify no prices
    dn_headers = [c.value for c in wb["DN Items"][1]]
    assert "unit_price" not in dn_headers
    assert "total" not in dn_headers


def test_export_proforma_invoice_excel(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _write(Path.cwd(), _make_pf())

    result = runner.invoke(
        app, ["export", "--doc-type", "proforma_invoice", "--format", "excel"]
    )
    assert result.exit_code == 0, result.output

    xlsx = list((Path.cwd() / "output").glob("proforma_invoices_*.xlsx"))
    assert len(xlsx) == 1
    wb = load_workbook(xlsx[0])
    assert set(wb.sheetnames) == {"Pro-forma Invoices", "PF Items"}


# ---------------------------------------------------------------- --doc-type all with 8 types


def test_export_all_8_types(tmp_path: Path, monkeypatch):
    """--doc-type all exports all 8 doc types (one file per type)."""
    monkeypatch.chdir(tmp_path)
    root = Path.cwd()

    # Create one record for each of the 8 types
    _write(root, _make_invoice())
    _write(root, _make_contract())
    _write(root, _make_quote())
    _write(root, _make_receipt())
    _write(root, _make_credit_note())
    _write(root, _make_po())
    _write(root, _make_dn())
    _write(root, _make_pf())

    result = runner.invoke(
        app, ["export", "--doc-type", "all", "--format", "excel"]
    )
    assert result.exit_code == 0, result.output

    output = root / "output"
    expected_files = [
        "invoices_*.xlsx",
        "contracts_*.xlsx",
        "quotes_*.xlsx",
        "receipts_*.xlsx",
        "credit_notes_*.xlsx",
        "purchase_orders_*.xlsx",
        "delivery_notes_*.xlsx",
        "proforma_invoices_*.xlsx",
    ]
    for pattern in expected_files:
        matches = list(output.glob(pattern))
        assert len(matches) == 1, f"Expected 1 file matching {pattern}, got {matches}"


def test_export_all_8_types_csv(tmp_path: Path, monkeypatch):
    """--doc-type all with --format csv → 8 CSV files."""
    monkeypatch.chdir(tmp_path)
    root = Path.cwd()

    _write(root, _make_invoice())
    _write(root, _make_contract())
    _write(root, _make_quote())
    _write(root, _make_receipt())
    _write(root, _make_credit_note())
    _write(root, _make_po())
    _write(root, _make_dn())
    _write(root, _make_pf())

    result = runner.invoke(
        app, ["export", "--doc-type", "all", "--format", "csv"]
    )
    assert result.exit_code == 0, result.output

    output = root / "output"
    assert len(list(output.glob("*.csv"))) == 8


def test_export_all_only_creates_files_for_present_types(tmp_path: Path, monkeypatch):
    """--doc-type all only creates files for types with records."""
    monkeypatch.chdir(tmp_path)
    root = Path.cwd()

    # Only 2 of 8 types have records
    _write(root, _make_invoice())
    _write(root, _make_po())

    result = runner.invoke(
        app, ["export", "--doc-type", "all", "--format", "excel"]
    )
    assert result.exit_code == 0, result.output

    output = root / "output"
    assert len(list(output.glob("invoices_*.xlsx"))) == 1
    assert len(list(output.glob("purchase_orders_*.xlsx"))) == 1
    # Others should not exist
    for pattern in ("contracts_*", "quotes_*", "receipts_*",
                    "credit_notes_*", "delivery_notes_*", "proforma_invoices_*"):
        assert len(list(output.glob(pattern))) == 0, (
            f"Unexpected file matching {pattern}"
        )