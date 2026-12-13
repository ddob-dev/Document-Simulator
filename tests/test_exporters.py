"""Unit tests for invoicebot.exporters."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
from openpyxl import load_workbook

from invoicebot.exporters import export_to_csv, export_to_excel


# ---------------------------------------------------------------- fixtures


def _record(
    doc_id: str = "aaa111",
    invoice_number: str = "RAC-2025-0001",
    *,
    confidence: float = 1.0,
    needs_review: bool = False,
    warnings: list[str] | None = None,
    n_lines: int = 2,
    gross: str = "122.00",
) -> dict:
    lines = [
        {
            "description": f"Service {i}",
            "quantity": "1",
            "unit_price": "50.00",
            "total": "50.00",
        }
        for i in range(1, n_lines + 1)
    ]
    net = f"{50.0 * n_lines:.2f}"
    return {
        "stage": "validated" if not needs_review else "needs_review",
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
            "amount_net": net,
            "amount_vat": "22.00",
            "amount_gross": gross,
            "vat_rate": "22.0",
            "currency": "EUR",
            "lines": lines,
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
            "confidence": confidence,
            "warnings": warnings or [],
            "needs_review": needs_review,
            "critical_missing": [],
        },
    }


@pytest.fixture()
def three_records() -> list[dict]:
    return [
        _record("aaa111", "RAC-2025-0001", n_lines=2),
        _record("bbb222", "RAC-2025-0002", n_lines=3, confidence=0.6,
                needs_review=True, warnings=["Manjka polje X"]),
        _record("ccc333", "RAC-2025-0003", n_lines=1),
    ]


# ---------------------------------------------------------------- Excel


def test_excel_creates_two_sheets(tmp_path: Path, three_records):
    out = tmp_path / "test.xlsx"
    export_to_excel(three_records, out)
    assert out.exists()

    wb = load_workbook(out)
    assert set(wb.sheetnames) == {"Invoices", "Line Items"}


def test_excel_header_row_has_all_columns(tmp_path: Path, three_records):
    out = tmp_path / "test.xlsx"
    export_to_excel(three_records, out)
    wb = load_workbook(out)

    ws = wb["Invoices"]
    headers = [cell.value for cell in ws[1]]
    assert "doc_id" in headers
    assert "invoice_number" in headers
    assert "amount_gross" in headers
    assert "confidence" in headers
    assert "needs_review" in headers
    assert "warnings" in headers

    ws_lines = wb["Line Items"]
    line_headers = [cell.value for cell in ws_lines[1]]
    assert line_headers == [
        "doc_id", "invoice_number", "line_no",
        "description", "quantity", "unit_price", "total",
    ]


def test_excel_header_count(tmp_path: Path, three_records):
    out = tmp_path / "test.xlsx"
    export_to_excel(three_records, out)
    wb = load_workbook(out)
    ws = wb["Invoices"]
    # 1 header row + 3 data rows
    assert ws.max_row == 4


def test_excel_lines_count(tmp_path: Path, three_records):
    out = tmp_path / "test.xlsx"
    export_to_excel(three_records, out)
    wb = load_workbook(out)
    ws = wb["Line Items"]
    # 1 header + (2 + 3 + 1) line rows = 7
    assert ws.max_row == 7


def test_excel_skips_records_without_invoice(tmp_path: Path):
    records = [
        {"doc_id": "a", "invoice": {"invoice_number": "RAC-1", "lines": []}},
        {"doc_id": "b"},  # no invoice
        {"doc_id": "c", "invoice": None},
    ]
    out = tmp_path / "test.xlsx"
    export_to_excel(records, out)
    wb = load_workbook(out)
    ws = wb["Invoices"]
    assert ws.max_row == 2  # header + 1 valid


def test_excel_amounts_are_numeric(tmp_path: Path, three_records):
    out = tmp_path / "test.xlsx"
    export_to_excel(three_records, out)
    wb = load_workbook(out)
    ws = wb["Invoices"]
    headers = [c.value for c in ws[1]]
    col_idx = headers.index("amount_gross") + 1
    cell = ws.cell(row=2, column=col_idx)
    assert isinstance(cell.value, (int, float))
    assert cell.value == 122.0


def test_excel_dates_are_date_objects(tmp_path: Path, three_records):
    out = tmp_path / "test.xlsx"
    export_to_excel(three_records, out)
    wb = load_workbook(out)
    ws = wb["Invoices"]
    headers = [c.value for c in ws[1]]
    col_idx = headers.index("invoice_date") + 1
    cell = ws.cell(row=2, column=col_idx)
    # openpyxl converts date to datetime on read
    assert cell.value is not None
    assert hasattr(cell.value, "year")
    assert cell.value.year == 2025


def test_excel_freezes_header(tmp_path: Path, three_records):
    out = tmp_path / "test.xlsx"
    export_to_excel(three_records, out)
    wb = load_workbook(out)
    assert wb["Invoices"].freeze_panes == "A2"
    assert wb["Line Items"].freeze_panes == "A2"


def test_excel_header_styled(tmp_path: Path, three_records):
    out = tmp_path / "test.xlsx"
    export_to_excel(three_records, out)
    wb = load_workbook(out)
    ws = wb["Invoices"]
    header_cell = ws.cell(row=1, column=1)
    assert header_cell.font.bold is True


def test_excel_creates_parent_dir(tmp_path: Path, three_records):
    out = tmp_path / "nested" / "deep" / "test.xlsx"
    export_to_excel(three_records, out)
    assert out.exists()


def test_excel_needs_review_boolean(tmp_path: Path, three_records):
    out = tmp_path / "test.xlsx"
    export_to_excel(three_records, out)
    wb = load_workbook(out)
    ws = wb["Invoices"]
    headers = [c.value for c in ws[1]]
    col_idx = headers.index("needs_review") + 1
    # Row 2 = first record (False), Row 3 = second (True)
    assert ws.cell(row=2, column=col_idx).value is False
    assert ws.cell(row=3, column=col_idx).value is True


# ---------------------------------------------------------------- CSV


def test_csv_creates_file(tmp_path: Path, three_records):
    out = tmp_path / "test.csv"
    export_to_csv(three_records, out)
    assert out.exists()


def test_csv_has_bom_for_excel(tmp_path: Path, three_records):
    out = tmp_path / "test.csv"
    export_to_csv(three_records, out)
    raw = out.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")  # UTF-8 BOM


def test_csv_uses_semicolon_delimiter(tmp_path: Path, three_records):
    out = tmp_path / "test.csv"
    export_to_csv(three_records, out, delimiter=";")
    with out.open(encoding="utf-8-sig", newline="") as f:
        first_line = f.readline()
    assert ";" in first_line
    assert first_line.count(",") < first_line.count(";")


def test_csv_headers(tmp_path: Path, three_records):
    out = tmp_path / "test.csv"
    export_to_csv(three_records, out)
    with out.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter=";")
        rows = list(reader)

    assert len(rows) == 3
    assert "doc_id" in reader.fieldnames
    assert "invoice_number" in reader.fieldnames
    assert "lines_json" in reader.fieldnames
    assert "confidence" in reader.fieldnames


def test_csv_lines_serialized_as_json(tmp_path: Path, three_records):
    out = tmp_path / "test.csv"
    export_to_csv(three_records, out)
    with out.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f, delimiter=";"))

    lines = json.loads(rows[0]["lines_json"])
    assert isinstance(lines, list)
    assert len(lines) == 2
    assert lines[0]["description"] == "Service 1"


def test_csv_skips_records_without_invoice(tmp_path: Path):
    records = [
        {"doc_id": "a", "invoice": {"invoice_number": "RAC-1", "lines": []}},
        {"doc_id": "b"},
    ]
    out = tmp_path / "test.csv"
    export_to_csv(records, out)
    with out.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    assert len(rows) == 1
    assert rows[0]["doc_id"] == "a"


def test_csv_empty_records(tmp_path: Path):
    out = tmp_path / "empty.csv"
    export_to_csv([], out)
    assert out.exists()
    with out.open(encoding="utf-8-sig", newline="") as f:
        lines = f.readlines()
    # Only header
    assert len(lines) == 1