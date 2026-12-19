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

# ====================================================================
# Contract export tests (v1.2)
# ====================================================================


def _contract_record(
    doc_id: str = "con111",
    contract_number: str = "CON-2025-0042",
    *,
    confidence: float = 1.0,
    needs_review: bool = False,
    warnings: list[str] | None = None,
    n_obligations: int = 3,
    value: str = "12000.00",
) -> dict:
    obligations = [f"Obligation {i}" for i in range(1, n_obligations + 1)]
    return {
        "stage": "validated" if not needs_review else "needs_review",
        "doc_type": "contract",
        "method": "digital",
        "doc_id": doc_id,
        "source_path": f"inbox/{contract_number}.pdf",
        "extracted_at": "2025-03-15T10:30:00",
        "page_count": 1,
        "char_count": 500,
        "ocr_required": False,
        "text": "...",
        "invoice": None,
        "contract": {
            "contract_number": contract_number,
            "contract_date": "2025-03-15",
            "effective_date": "2025-04-01",
            "end_date": "2026-03-31",
            "party_a_name": "ACME Ltd.",
            "party_a_vat_id": "TI12345678",
            "party_a_address": "Slovenska 1, 1000 Ljubljana",
            "party_b_name": "Customer Inc.",
            "party_b_vat_id": "TI87654321",
            "party_b_address": "Prešernova 5, 2000 Maribor",
            "contract_value": value,
            "currency": "EUR",
            "payment_terms": 30,
            "contract_type": "service",
            "key_obligations": obligations,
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
            "confidence": confidence,
            "warnings": warnings or [],
            "needs_review": needs_review,
            "critical_missing": [],
        },
    }


def test_excel_contract_creates_two_sheets(tmp_path: Path):
    out = tmp_path / "contracts.xlsx"
    export_to_excel(
        [_contract_record("a"), _contract_record("b", "CON-2025-0043")],
        out,
        doc_type="contract",
    )
    assert out.exists()

    wb = load_workbook(out)
    assert set(wb.sheetnames) == {"Contracts", "Contract Items"}


def test_excel_contract_header_row(tmp_path: Path):
    out = tmp_path / "contracts.xlsx"
    export_to_excel([_contract_record()], out, doc_type="contract")
    wb = load_workbook(out)

    ws = wb["Contracts"]
    headers = [cell.value for cell in ws[1]]
    assert "contract_number" in headers
    assert "party_a_name" in headers
    assert "party_b_name" in headers
    assert "contract_value" in headers
    assert "payment_terms" in headers
    assert "obligations_count" in headers
    assert "confidence" in headers

    ws_items = wb["Contract Items"]
    item_headers = [cell.value for cell in ws_items[1]]
    assert item_headers == ["doc_id", "contract_number", "item_no", "obligation"]


def test_excel_contract_row_count(tmp_path: Path):
    out = tmp_path / "contracts.xlsx"
    export_to_excel(
        [_contract_record("a", n_obligations=3),
         _contract_record("b", "CON-2025-0043", n_obligations=5)],
        out,
        doc_type="contract",
    )
    wb = load_workbook(out)
    assert wb["Contracts"].max_row == 3  # header + 2 contracts
    assert wb["Contract Items"].max_row == 9  # header + 3 + 5 obligations


def test_excel_contract_value_numeric(tmp_path: Path):
    out = tmp_path / "contracts.xlsx"
    export_to_excel([_contract_record(value="12000.00")], out, doc_type="contract")
    wb = load_workbook(out)
    ws = wb["Contracts"]
    headers = [c.value for c in ws[1]]
    col_idx = headers.index("contract_value") + 1
    cell = ws.cell(row=2, column=col_idx)
    assert isinstance(cell.value, (int, float))
    assert cell.value == 12000.0


def test_excel_contract_payment_terms_int(tmp_path: Path):
    out = tmp_path / "contracts.xlsx"
    export_to_excel([_contract_record()], out, doc_type="contract")
    wb = load_workbook(out)
    ws = wb["Contracts"]
    headers = [c.value for c in ws[1]]
    col_idx = headers.index("payment_terms") + 1
    cell = ws.cell(row=2, column=col_idx)
    assert cell.value == 30
    assert isinstance(cell.value, int)


def test_excel_contract_dates_as_dates(tmp_path: Path):
    out = tmp_path / "contracts.xlsx"
    export_to_excel([_contract_record()], out, doc_type="contract")
    wb = load_workbook(out)
    ws = wb["Contracts"]
    headers = [c.value for c in ws[1]]
    for fld in ("contract_date", "effective_date", "end_date"):
        col_idx = headers.index(fld) + 1
        cell = ws.cell(row=2, column=col_idx)
        assert cell.value is not None
        assert hasattr(cell.value, "year")


def test_excel_contract_skips_records_without_contract(tmp_path: Path):
    records = [
        _contract_record("a"),
        {"doc_id": "b"},  # no contract
        {"doc_id": "c", "contract": None},
    ]
    out = tmp_path / "contracts.xlsx"
    export_to_excel(records, out, doc_type="contract")
    wb = load_workbook(out)
    assert wb["Contracts"].max_row == 2  # header + 1 valid


def test_csv_contract_creates_file(tmp_path: Path):
    out = tmp_path / "contracts.csv"
    export_to_csv([_contract_record()], out, doc_type="contract")
    assert out.exists()


def test_csv_contract_headers(tmp_path: Path):
    out = tmp_path / "contracts.csv"
    export_to_csv([_contract_record()], out, doc_type="contract")
    with out.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter=";")
        rows = list(reader)

    assert "contract_number" in reader.fieldnames
    assert "party_a_name" in reader.fieldnames
    assert "party_b_name" in reader.fieldnames
    assert "obligations_json" in reader.fieldnames
    assert "termination_terms" in reader.fieldnames
    assert len(rows) == 1


def test_csv_contract_obligations_serialized(tmp_path: Path):
    out = tmp_path / "contracts.csv"
    export_to_csv(
        [_contract_record(n_obligations=3)], out, doc_type="contract"
    )
    with out.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f, delimiter=";"))

    obligations = json.loads(rows[0]["obligations_json"])
    assert isinstance(obligations, list)
    assert len(obligations) == 3
    assert obligations[0] == "Obligation 1"


def test_csv_contract_skips_invalid(tmp_path: Path):
    records = [_contract_record("a"), {"doc_id": "b"}]
    out = tmp_path / "contracts.csv"
    export_to_csv(records, out, doc_type="contract")
    with out.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    assert len(rows) == 1


def test_export_default_doc_type_still_invoice(tmp_path: Path):
    """Backwards compat: no doc_type → invoice (uses invoice columns)."""
    out = tmp_path / "test.xlsx"
    export_to_excel([_record()], out)  # no doc_type
    wb = load_workbook(out)
    assert set(wb.sheetnames) == {"Invoices", "Line Items"}