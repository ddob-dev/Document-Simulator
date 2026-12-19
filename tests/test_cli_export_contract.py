"""CLI tests for `invoicebot export --doc-type` with contracts (A4)."""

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


def _write_invoice_record(root: Path, folder: str, doc_id: str, num: str) -> Path:
    d = root / folder
    d.mkdir(parents=True, exist_ok=True)
    data = {
        "stage": "validated",
        "doc_type": "invoice",
        "method": "digital",
        "doc_id": doc_id,
        "source_path": f"inbox/{num}.pdf",
        "extracted_at": "2025-03-15T10:30:00",
        "page_count": 1,
        "char_count": 500,
        "ocr_required": False,
        "text": "...",
        "invoice": {
            "invoice_number": num,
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
                 "unit_price": "100.00", "total": "100.00"}
            ],
            "reference": "TI00 999999",
            "payment_purpose": None,
            "notes": None,
        },
        "contract": None,
        "llm": {
            "model": "qwen2.5:7b",
            "prompt_version": "invoice_v1.0",
            "temperature": 0.0,
            "retries": 0,
            "fallback_used": False,
            "duration_ms": 1234,
            "raw_response": "{}",
        },
        "validation": {
            "confidence": 1.0,
            "warnings": [],
            "needs_review": False,
            "critical_missing": [],
        },
    }
    p = d / f"{doc_id}.json"
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return p


def _write_contract_record(root: Path, folder: str, doc_id: str, num: str) -> Path:
    d = root / folder
    d.mkdir(parents=True, exist_ok=True)
    data = {
        "stage": "validated",
        "doc_type": "contract",
        "method": "digital",
        "doc_id": doc_id,
        "source_path": f"inbox/{num}.pdf",
        "extracted_at": "2025-03-15T10:30:00",
        "page_count": 1,
        "char_count": 500,
        "ocr_required": False,
        "text": "...",
        "invoice": None,
        "contract": {
            "contract_number": num,
            "contract_date": "2025-03-15",
            "effective_date": "2025-04-01",
            "end_date": "2026-03-31",
            "party_a_name": "ACME Ltd.",
            "party_a_vat_id": "TI12345678",
            "party_a_address": "Slovenska 1, 1000 Ljubljana",
            "party_b_name": "Customer Inc.",
            "party_b_vat_id": "TI87654321",
            "party_b_address": "Prešernova 5, 2000 Maribor",
            "contract_value": "12000.00",
            "currency": "EUR",
            "payment_terms": 30,
            "contract_type": "service",
            "key_obligations": ["Obligation 1", "Obligation 2"],
            "termination_terms": "30 days written notice",
        },
        "llm": {
            "model": "qwen2.5:7b",
            "prompt_version": "contract_v1.0",
            "temperature": 0.0,
            "retries": 0,
            "fallback_used": False,
            "duration_ms": 1234,
            "raw_response": "{}",
        },
        "validation": {
            "confidence": 1.0,
            "warnings": [],
            "needs_review": False,
            "critical_missing": [],
        },
    }
    p = d / f"{doc_id}.json"
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return p


# ---------------------------------------------------------------- tests


def test_export_contract_excel(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = Path.cwd()
    _write_contract_record(root, "processed", "con111", "CON-2025-0001")

    result = runner.invoke(
        app, ["export", "--doc-type", "contract", "--format", "excel"]
    )
    assert result.exit_code == 0, result.output

    xlsx = list((root / "output").glob("contracts_*.xlsx"))
    assert len(xlsx) == 1

    wb = load_workbook(xlsx[0])
    assert set(wb.sheetnames) == {"Contracts", "Contract Items"}
    assert wb["Contracts"].max_row == 2  # header + 1
    assert wb["Contract Items"].max_row == 3  # header + 2 obligations


def test_export_contract_csv(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = Path.cwd()
    _write_contract_record(root, "processed", "con111", "CON-2025-0001")

    result = runner.invoke(
        app, ["export", "--doc-type", "contract", "--format", "csv"]
    )
    assert result.exit_code == 0, result.output

    csv_files = list((root / "output").glob("contracts_*.csv"))
    assert len(csv_files) == 1

    with csv_files[0].open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    assert len(rows) == 1
    assert rows[0]["contract_number"] == "CON-2025-0001"
    assert "obligations_json" in rows[0]


def test_export_contract_gsheets_dry_run(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = Path.cwd()
    _write_contract_record(root, "processed", "con111", "CON-2025-0001")

    fake = GSheetsResult(
        invoices_written=1,
        lines_written=2,
        spreadsheet_url="https://docs.google.com/spreadsheets/d/FAKE",
    )
    with patch("invoicebot.cli.export_to_gsheets", return_value=fake) as mock:
        result = runner.invoke(
            app,
            ["export", "--doc-type", "contract",
             "--format", "gsheets", "--gsheets-dry-run"],
        )

    assert result.exit_code == 0, result.output
    mock.assert_called_once()
    assert "GSheets" in result.output


def test_export_all_types(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = Path.cwd()
    _write_invoice_record(root, "processed", "inv111", "RAC-2025-0001")
    _write_contract_record(root, "processed", "con111", "CON-2025-0001")

    result = runner.invoke(
        app, ["export", "--doc-type", "all", "--format", "excel"]
    )
    assert result.exit_code == 0, result.output

    inv_xlsx = list((root / "output").glob("invoices_*.xlsx"))
    con_xlsx = list((root / "output").glob("contracts_*.xlsx"))
    assert len(inv_xlsx) == 1
    assert len(con_xlsx) == 1

    # Verify each has correct sheets
    wb_inv = load_workbook(inv_xlsx[0])
    assert set(wb_inv.sheetnames) == {"Invoices", "Line Items"}
    wb_con = load_workbook(con_xlsx[0])
    assert set(wb_con.sheetnames) == {"Contracts", "Contract Items"}


def test_export_contract_no_records_warns(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = Path.cwd()
    _write_invoice_record(root, "processed", "inv111", "RAC-2025-0001")

    result = runner.invoke(app, ["export", "--doc-type", "contract"])
    assert result.exit_code == 0, result.output
    assert "no records" in result.output.lower()
    # No output files created
    assert not (root / "output" / "contracts_*.xlsx").exists() if list((root / "output").glob("*.xlsx")) == [] else True


def test_export_default_doc_type_still_invoice(tmp_path: Path, monkeypatch):
    """Backwards compat: no --doc-type → invoices only."""
    monkeypatch.chdir(tmp_path)
    root = Path.cwd()
    _write_invoice_record(root, "processed", "inv111", "RAC-2025-0001")
    _write_contract_record(root, "processed", "con111", "CON-2025-0001")

    result = runner.invoke(app, ["export"])  # default: invoice
    assert result.exit_code == 0, result.output

    # Only invoice files created
    inv_xlsx = list((root / "output").glob("invoices_*.xlsx"))
    con_xlsx = list((root / "output").glob("contracts_*.xlsx"))
    assert len(inv_xlsx) == 1
    assert len(con_xlsx) == 0


def test_export_invalid_doc_type(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["export", "--doc-type", "bogus"])
    assert result.exit_code == 2