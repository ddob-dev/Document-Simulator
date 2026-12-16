"""CLI integration tests for invoicebot export."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
from openpyxl import load_workbook
from typer.testing import CliRunner

from invoicebot.cli import app

runner = CliRunner()


# ---------------------------------------------------------------- helpers


def _write_record(root: Path, folder: str, doc_id: str, invoice_number: str) -> Path:
    d = root / folder
    d.mkdir(parents=True, exist_ok=True)
    data = {
        "stage": "validated",
        "method": "digital",
        "doc_id": doc_id,
        "source_path": f"inbox/{invoice_number}.pdf",
        "extracted_at": "2025-03-15T10:30:00",
        "page_count": 1,
        "char_count": 500,
        "ocr_required": False,
        "text": "...",
        "invoice": {
            "invoice_number": invoice_number,
            "invoice_date": "2025-03-15",
            "due_date": "2025-04-15",
            "vendor_name": "ACME d.o.o.",
            "vendor_vat_id": "SI12345679",
            "vendor_address": "Slovenska 1, 1000 Ljubljana",
            "vendor_iban": "SI56200001234567891",
            "customer_name": "Kupec d.d.",
            "customer_vat_id": "SI87654321",
            "amount_net": "100.00",
            "amount_vat": "22.00",
            "amount_gross": "122.00",
            "vat_rate": "22.0",
            "currency": "EUR",
            "lines": [
                {"description": "X", "quantity": "1",
                 "unit_price": "100.00", "total": "100.00"},
            ],
            "reference": "SI00 999999",
            "payment_purpose": None,
            "notes": None,
        },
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


# ---------------------------------------------------------------- tests


def test_export_both_default(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = Path.cwd()
    _write_record(root, "processed", "aaa111", "RAC-2025-0001")
    _write_record(root, "processed", "bbb222", "RAC-2025-0002")

    result = runner.invoke(app, ["export"])
    assert result.exit_code == 0, result.output

    xlsx = list((root / "output").glob("invoices_*.xlsx"))
    csv_f = list((root / "output").glob("invoices_*.csv"))
    assert len(xlsx) == 1
    assert len(csv_f) == 1

    wb = load_workbook(xlsx[0])
    assert wb["Invoices"].max_row == 3  # header + 2
    assert wb["Line Items"].max_row == 3


def test_export_excel_only(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = Path.cwd()
    _write_record(root, "processed", "aaa111", "RAC-2025-0001")

    result = runner.invoke(app, ["export", "--format", "excel"])
    assert result.exit_code == 0, result.output
    assert len(list((root / "output").glob("*.xlsx"))) == 1
    assert len(list((root / "output").glob("*.csv"))) == 0


def test_export_csv_only(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = Path.cwd()
    _write_record(root, "processed", "aaa111", "RAC-2025-0001")

    result = runner.invoke(app, ["export", "--format", "csv"])
    assert result.exit_code == 0, result.output
    assert len(list((root / "output").glob("*.xlsx"))) == 0
    assert len(list((root / "output").glob("*.csv"))) == 1


def test_export_include_review(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = Path.cwd()
    _write_record(root, "processed", "aaa111", "RAC-2025-0001")
    _write_record(root, "review", "bbb222", "RAC-2025-0002")

    # Without --include-review → only 1 record
    r1 = runner.invoke(app, ["export", "--format", "csv", "--name", "no_review"])
    assert r1.exit_code == 0, r1.output
    with (root / "output" / "no_review.csv").open(
        encoding="utf-8-sig", newline=""
    ) as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    assert len(rows) == 1

    # With --include-review → 2 records
    r2 = runner.invoke(
        app, ["export", "--format", "csv", "--name", "with_review", "--include-review"]
    )
    assert r2.exit_code == 0, r2.output
    with (root / "output" / "with_review.csv").open(
        encoding="utf-8-sig", newline=""
    ) as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    assert len(rows) == 2


def test_export_empty_warns_and_exits(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (Path.cwd() / "processed").mkdir()
    result = runner.invoke(app, ["export"])
    assert result.exit_code == 0
    assert "no records" in result.output.lower()


def test_export_invalid_format(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _write_record(Path.cwd(), "processed", "a", "RAC-1")
    result = runner.invoke(app, ["export", "--format", "xml"])
    assert result.exit_code == 2


def test_export_custom_name_and_dir(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = Path.cwd()
    _write_record(root, "processed", "aaa111", "RAC-2025-0001")

    result = runner.invoke(
        app, ["export", "--format", "csv", "--name", "custom", "--out", "myout"]
    )
    assert result.exit_code == 0, result.output
    assert (root / "myout" / "custom.csv").exists()

# added for gsheet testing
def test_export_format_gsheets_dry_run(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = Path.cwd()
    _write_record(root, "processed", "aaa111", "RAC-2025-0001")

    from unittest.mock import patch as _patch
    from invoicebot.exporters import GSheetsResult

    fake = GSheetsResult(
        invoices_written=1,
        lines_written=1,
        spreadsheet_url="https://docs.google.com/spreadsheets/d/FAKE",
    )
    with _patch("invoicebot.cli.export_to_gsheets", return_value=fake) as mock:
        result = runner.invoke(
            app, ["export", "--format", "gsheets", "--gsheets-dry-run"]
        )

    assert result.exit_code == 0, result.output
    mock.assert_called_once()
    assert "GSheets" in result.output


def test_export_format_all(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = Path.cwd()
    _write_record(root, "processed", "aaa111", "RAC-2025-0001")

    from unittest.mock import patch as _patch
    from invoicebot.exporters import GSheetsResult

    fake = GSheetsResult(
        invoices_written=1,
        lines_written=1,
        spreadsheet_url="https://docs.google.com/spreadsheets/d/FAKE",
    )
    with _patch("invoicebot.cli.export_to_gsheets", return_value=fake):
        result = runner.invoke(app, ["export", "--format", "all"])

    assert result.exit_code == 0, result.output
    # All three formats should appear in output
    assert "Excel" in result.output
    assert "CSV" in result.output
    assert "GSheets" in result.output
