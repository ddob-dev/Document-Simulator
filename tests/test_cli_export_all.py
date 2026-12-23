"""CLI tests for `invoicebot export --doc-type` with all 5 types (v1.3)."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from unittest.mock import patch

import pytest
from openpyxl import load_workbook
from typer.testing import CliRunner

from invoicebot.cli import app
from invoicebot.exporters import GSheetsResult

runner = CliRunner()


# ---------------------------------------------------------------- helpers


def _meta_record(doc_type: str, doc_id: str, number: str) -> dict:
    """Common scaffolding for any doc-type record."""
    return {
        "stage": "validated",
        "doc_type": doc_type,
        "method": "digital",
        "doc_id": doc_id,
        "source_path": f"inbox/{number}.pdf",
        "extracted_at": "2025-03-15T10:30:00",
        "invoice": None, "contract": None,
        "quote": None, "receipt": None, "credit_note": None,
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


def _write(root: Path, record: dict) -> None:
    p = root / "processed" / f"{record['doc_id']}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")


# ---------------------------------------------------------------- per-type export


def test_export_quote_excel(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = Path.cwd()
    _write(root, _make_quote())

    result = runner.invoke(
        app, ["export", "--doc-type", "quote", "--format", "excel"]
    )
    assert result.exit_code == 0, result.output

    xlsx = list((root / "output").glob("quotes_*.xlsx"))
    assert len(xlsx) == 1
    wb = load_workbook(xlsx[0])
    assert set(wb.sheetnames) == {"Quotes", "Quote Items"}


def test_export_receipt_excel_single_sheet(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = Path.cwd()
    _write(root, _make_receipt())

    result = runner.invoke(
        app, ["export", "--doc-type", "receipt", "--format", "excel"]
    )
    assert result.exit_code == 0, result.output

    xlsx = list((root / "output").glob("receipts_*.xlsx"))
    assert len(xlsx) == 1
    wb = load_workbook(xlsx[0])
    assert wb.sheetnames == ["Receipts"]  # single sheet!


def test_export_credit_note_excel(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = Path.cwd()
    _write(root, _make_credit_note())

    result = runner.invoke(
        app, ["export", "--doc-type", "credit_note", "--format", "excel"]
    )
    assert result.exit_code == 0, result.output

    xlsx = list((root / "output").glob("credit_notes_*.xlsx"))
    assert len(xlsx) == 1
    wb = load_workbook(xlsx[0])
    assert set(wb.sheetnames) == {"Credit Notes", "Credit Note Items"}


def test_export_quote_csv(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = Path.cwd()
    _write(root, _make_quote())

    result = runner.invoke(
        app, ["export", "--doc-type", "quote", "--format", "csv"]
    )
    assert result.exit_code == 0, result.output

    csv_files = list((root / "output").glob("quotes_*.csv"))
    assert len(csv_files) == 1
    with csv_files[0].open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    assert rows[0]["quote_number"] == "QTE-2025-0001"


# ---------------------------------------------------------------- --doc-type all


def test_export_all_creates_5_files_per_format(tmp_path: Path, monkeypatch):
    """--doc-type all with --format excel creates 5 files (one per type)."""
    monkeypatch.chdir(tmp_path)
    root = Path.cwd()
    _write(root, _make_invoice())
    _write(root, _make_contract())
    _write(root, _make_quote())
    _write(root, _make_receipt())
    _write(root, _make_credit_note())

    result = runner.invoke(
        app, ["export", "--doc-type", "all", "--format", "excel"]
    )
    assert result.exit_code == 0, result.output

    assert len(list((root / "output").glob("invoices_*.xlsx"))) == 1
    assert len(list((root / "output").glob("contracts_*.xlsx"))) == 1
    assert len(list((root / "output").glob("quotes_*.xlsx"))) == 1
    assert len(list((root / "output").glob("receipts_*.xlsx"))) == 1
    assert len(list((root / "output").glob("credit_notes_*.xlsx"))) == 1

    # Verify sheet structure per type
    quotes_wb = load_workbook(
        next((root / "output").glob("quotes_*.xlsx"))
    )
    assert set(quotes_wb.sheetnames) == {"Quotes", "Quote Items"}

    receipts_wb = load_workbook(
        next((root / "output").glob("receipts_*.xlsx"))
    )
    assert receipts_wb.sheetnames == ["Receipts"]  # single sheet


def test_export_all_with_name_prefix(tmp_path: Path, monkeypatch):
    """--doc-type all + --name custom → custom_<type>_<ts>.xlsx per type."""
    monkeypatch.chdir(tmp_path)
    root = Path.cwd()
    _write(root, _make_quote())
    _write(root, _make_receipt())

    result = runner.invoke(
        app,
        ["export", "--doc-type", "all", "--format", "csv", "--name", "custom"],
    )
    assert result.exit_code == 0, result.output

    assert len(list((root / "output").glob("custom_quotes.csv"))) == 1
    assert len(list((root / "output").glob("custom_receipts.csv"))) == 1


def test_export_all_only_existing_types(tmp_path: Path, monkeypatch):
    """--doc-type all should only create files for types that have records."""
    monkeypatch.chdir(tmp_path)
    root = Path.cwd()
    _write(root, _make_invoice())
    _write(root, _make_quote())
    # No contract, receipt, credit_note

    result = runner.invoke(
        app, ["export", "--doc-type", "all", "--format", "excel"]
    )
    assert result.exit_code == 0, result.output

    assert len(list((root / "output").glob("invoices_*.xlsx"))) == 1
    assert len(list((root / "output").glob("quotes_*.xlsx"))) == 1
    assert len(list((root / "output").glob("contracts_*.xlsx"))) == 0
    assert len(list((root / "output").glob("receipts_*.xlsx"))) == 0
    assert len(list((root / "output").glob("credit_notes_*.xlsx"))) == 0


# ---------------------------------------------------------------- invalid input


def test_export_invalid_doc_type(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["export", "--doc-type", "bogus"])
    assert result.exit_code == 2
    assert "doc-type" in result.output.lower()


def test_export_empty_doc_type(tmp_path: Path, monkeypatch):
    """--doc-type quote with no quote records → 'no records' message."""
    monkeypatch.chdir(tmp_path)
    root = Path.cwd()
    _write(root, _make_invoice())  # only invoice

    result = runner.invoke(app, ["export", "--doc-type", "quote"])
    assert result.exit_code == 0, result.output
    assert "no records" in result.output.lower() or "no quote records" in result.output.lower()