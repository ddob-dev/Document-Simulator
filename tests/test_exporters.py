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



# ====================================================================
# Quote export (v1.3)
# ====================================================================


def _quote_record(
    doc_id: str = "qte111",
    quote_number: str = "QTE-2025-0001",
    *,
    n_lines: int = 2,
) -> dict:
    lines = [
        {"description": f"Service {i}", "quantity": "1",
         "unit_price": "50.00", "total": "50.00"}
        for i in range(1, n_lines + 1)
    ]
    net = f"{50.0 * n_lines:.2f}"
    return {
        "stage": "validated",
        "doc_type": "quote",
        "method": "digital",
        "doc_id": doc_id,
        "source_path": f"inbox/{quote_number}.pdf",
        "extracted_at": "2025-03-15T10:30:00",
        "invoice": None, "contract": None, "receipt": None, "credit_note": None,
        "quote": {
            "quote_number": quote_number,
            "quote_date": "2025-03-15",
            "valid_until": "2025-04-15",
            "vendor_name": "ACME Ltd.",
            "vendor_vat_id": "TI12345678",
            "vendor_address": "Slovenska 1, 1000 Ljubljana",
            "customer_name": "Customer Inc.",
            "customer_vat_id": "TI87654321",
            "customer_address": "Prešernova 5, 2000 Maribor",
            "amount_net": net,
            "amount_vat": "22.00",
            "amount_gross": "122.00",
            "vat_rate": "22.0",
            "currency": "EUR",
            "lines": lines,
            "terms": "Payment within 30 days",
        },
        "llm": {"model": "qwen2.5:7b", "prompt_version": "quote_v1.0",
                "temperature": 0.0, "retries": 0, "fallback_used": False,
                "duration_ms": 1000, "raw_response": "{}"},
        "validation": {"confidence": 1.0, "warnings": [],
                       "needs_review": False, "critical_missing": []},
    }


def test_excel_quote_two_sheets(tmp_path: Path):
    out = tmp_path / "quotes.xlsx"
    export_to_excel([_quote_record()], out, doc_type="quote")
    wb = load_workbook(out)
    assert set(wb.sheetnames) == {"Quotes", "Quote Items"}
    assert wb["Quotes"].max_row == 2  # header + 1
    assert wb["Quote Items"].max_row == 3  # header + 2 lines


def test_excel_quote_headers(tmp_path: Path):
    out = tmp_path / "quotes.xlsx"
    export_to_excel([_quote_record()], out, doc_type="quote")
    wb = load_workbook(out)
    headers = [c.value for c in wb["Quotes"][1]]
    for expected in ("quote_number", "quote_date", "valid_until",
                     "vendor_name", "customer_name",
                     "amount_gross", "terms", "confidence"):
        assert expected in headers


def test_csv_quote(tmp_path: Path):
    out = tmp_path / "quotes.csv"
    export_to_csv([_quote_record()], out, doc_type="quote")
    with out.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    assert len(rows) == 1
    assert rows[0]["quote_number"] == "QTE-2025-0001"
    assert "lines_json" in rows[0]
    assert "terms" in rows[0]


# ====================================================================
# Receipt export (v1.3 – single sheet, no items!)
# ====================================================================


def _receipt_record(
    doc_id: str = "rcp111",
    receipt_number: str = "RCP-2025-0001",
) -> dict:
    return {
        "stage": "validated",
        "doc_type": "receipt",
        "method": "digital",
        "doc_id": doc_id,
        "source_path": f"inbox/{receipt_number}.pdf",
        "extracted_at": "2025-03-15T10:30:00",
        "invoice": None, "contract": None, "quote": None, "credit_note": None,
        "receipt": {
            "receipt_number": receipt_number,
            "receipt_date": "2025-03-15",
            "payer_name": "John Doe",
            "payee_name": "ACME Ltd.",
            "payee_vat_id": "TI12345678",
            "amount": "122.00",
            "currency": "EUR",
            "payment_method": "card",
            "reference": "RAC-2024-0042",
        },
        "llm": {"model": "qwen2.5:7b", "prompt_version": "receipt_v1.0",
                "temperature": 0.0, "retries": 0, "fallback_used": False,
                "duration_ms": 1000, "raw_response": "{}"},
        "validation": {"confidence": 1.0, "warnings": [],
                       "needs_review": False, "critical_missing": []},
    }


def test_excel_receipt_single_sheet(tmp_path: Path):
    """Receipt has ONLY ONE sheet (no items)."""
    out = tmp_path / "receipts.xlsx"
    export_to_excel([_receipt_record()], out, doc_type="receipt")
    wb = load_workbook(out)
    assert wb.sheetnames == ["Receipts"]
    assert wb["Receipts"].max_row == 2  # header + 1


def test_excel_receipt_headers(tmp_path: Path):
    out = tmp_path / "receipts.xlsx"
    export_to_excel([_receipt_record()], out, doc_type="receipt")
    wb = load_workbook(out)
    headers = [c.value for c in wb["Receipts"][1]]
    for expected in ("receipt_number", "receipt_date",
                     "payer_name", "payee_name",
                     "amount", "currency", "payment_method", "reference"):
        assert expected in headers
    # Must NOT contain line-related columns
    assert "lines_count" not in headers
    assert "lines_json" not in headers


def test_csv_receipt(tmp_path: Path):
    out = tmp_path / "receipts.csv"
    export_to_csv([_receipt_record()], out, doc_type="receipt")
    with out.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    assert len(rows) == 1
    assert rows[0]["receipt_number"] == "RCP-2025-0001"
    assert "lines_json" not in rows[0]  # no lines for receipt


# ====================================================================
# Credit Note export (v1.3)
# ====================================================================


def _credit_note_record(
    doc_id: str = "cn111",
    credit_number: str = "CRN-2025-0001",
    *,
    n_lines: int = 2,
) -> dict:
    lines = [
        {"description": f"Returned item {i}", "quantity": "1",
         "unit_price": "50.00", "total": "50.00"}
        for i in range(1, n_lines + 1)
    ]
    net = f"{50.0 * n_lines:.2f}"
    return {
        "stage": "validated",
        "doc_type": "credit_note",
        "method": "digital",
        "doc_id": doc_id,
        "source_path": f"inbox/{credit_number}.pdf",
        "extracted_at": "2025-03-15T10:30:00",
        "invoice": None, "contract": None, "quote": None, "receipt": None,
        "credit_note": {
            "credit_number": credit_number,
            "credit_date": "2025-03-15",
            "vendor_name": "ACME Ltd.",
            "vendor_vat_id": "TI12345678",
            "vendor_address": "Slovenska 1, 1000 Ljubljana",
            "customer_name": "Customer Inc.",
            "customer_vat_id": "TI87654321",
            "customer_address": "Prešernova 5, 2000 Maribor",
            "amount_net": net,
            "amount_vat": "22.00",
            "amount_gross": "122.00",
            "vat_rate": "22.0",
            "currency": "EUR",
            "original_invoice_number": "RAC-2024-0042",
            "reason": "return",
            "lines": lines,
        },
        "llm": {"model": "qwen2.5:7b", "prompt_version": "credit_note_v1.0",
                "temperature": 0.0, "retries": 0, "fallback_used": False,
                "duration_ms": 1000, "raw_response": "{}"},
        "validation": {"confidence": 1.0, "warnings": [],
                       "needs_review": False, "critical_missing": []},
    }


def test_excel_credit_note_two_sheets(tmp_path: Path):
    out = tmp_path / "credit_notes.xlsx"
    export_to_excel([_credit_note_record()], out, doc_type="credit_note")
    wb = load_workbook(out)
    assert set(wb.sheetnames) == {"Credit Notes", "Credit Note Items"}
    assert wb["Credit Notes"].max_row == 2
    assert wb["Credit Note Items"].max_row == 3


def test_excel_credit_note_headers(tmp_path: Path):
    out = tmp_path / "credit_notes.xlsx"
    export_to_excel([_credit_note_record()], out, doc_type="credit_note")
    wb = load_workbook(out)
    headers = [c.value for c in wb["Credit Notes"][1]]
    for expected in ("credit_number", "credit_date", "original_invoice_number",
                     "reason", "amount_gross", "vat_rate"):
        assert expected in headers


def test_csv_credit_note(tmp_path: Path):
    out = tmp_path / "credit_notes.csv"
    export_to_csv([_credit_note_record()], out, doc_type="credit_note")
    with out.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    assert len(rows) == 1
    assert rows[0]["credit_number"] == "CRN-2025-0001"
    assert rows[0]["reason"] == "return"
    assert "lines_json" in rows[0]


def test_invalid_doc_type_raises_excel(tmp_path: Path):
    out = tmp_path / "bad.xlsx"
    with pytest.raises(ValueError, match="Unknown doc_type"):
        export_to_excel([], out, doc_type="bogus")


def test_invalid_doc_type_raises_csv(tmp_path: Path):
    out = tmp_path / "bad.csv"
    with pytest.raises(ValueError, match="Unknown doc_type"):
        export_to_csv([], out, doc_type="bogus")



# ====================================================================
# v1.4 – Purchase Order / Delivery Note / Pro-forma Invoice
# ====================================================================


def _purchase_order_record(
    doc_id: str = "po111",
    po_number: str = "PO-2025-0001",
    *,
    n_lines: int = 2,
) -> dict:
    lines = [
        {"description": f"Widget {i}", "quantity": "10",
         "unit_price": "10.00", "total": "100.00"}
        for i in range(1, n_lines + 1)
    ]
    return {
        "stage": "validated",
        "doc_type": "purchase_order",
        "method": "digital",
        "doc_id": doc_id,
        "source_path": f"inbox/{po_number}.pdf",
        "extracted_at": "2025-03-15T10:30:00",
        "invoice": None, "contract": None, "quote": None,
        "receipt": None, "credit_note": None,
        "delivery_note": None, "proforma_invoice": None,
        "purchase_order": {
            "po_number": po_number,
            "po_date": "2025-03-15",
            "delivery_date": "2025-04-15",
            "supplier_name": "Supplier Co.",
            "supplier_vat_id": "TI12345678",
            "supplier_address": "Slovenska 1, 1000 Ljubljana",
            "buyer_name": "Buyer Inc.",
            "buyer_vat_id": "TI87654321",
            "buyer_address": "Prešernova 5, 2000 Maribor",
            "amount_net": f"{100.0 * n_lines:.2f}",
            "amount_vat": "22.00",
            "amount_gross": "122.00",
            "vat_rate": "22.0",
            "currency": "EUR",
            "lines": lines,
            "terms": "Net 30",
            "reference": "RAC-2024-0042",
        },
        "llm": {"model": "qwen2.5:7b", "prompt_version": "purchase_order_v1.0",
                "temperature": 0.0, "retries": 0, "fallback_used": False,
                "duration_ms": 1000, "raw_response": "{}"},
        "validation": {"confidence": 1.0, "warnings": [],
                       "needs_review": False, "critical_missing": []},
    }


def _delivery_note_record(
    doc_id: str = "dn111",
    dn_number: str = "DN-2025-0001",
    *,
    n_lines: int = 2,
) -> dict:
    lines = [
        {"description": f"Widget {i}", "quantity": "5", "unit": "pcs"}
        for i in range(1, n_lines + 1)
    ]
    return {
        "stage": "validated",
        "doc_type": "delivery_note",
        "method": "digital",
        "doc_id": doc_id,
        "source_path": f"inbox/{dn_number}.pdf",
        "extracted_at": "2025-03-15T10:30:00",
        "invoice": None, "contract": None, "quote": None,
        "receipt": None, "credit_note": None,
        "purchase_order": None, "proforma_invoice": None,
        "delivery_note": {
            "dn_number": dn_number,
            "dn_date": "2025-03-15",
            "delivery_date": "2025-03-16",
            "vendor_name": "Vendor Co.",
            "vendor_vat_id": "TI12345678",
            "vendor_address": "Slovenska 1, 1000 Ljubljana",
            "customer_name": "Customer Inc.",
            "customer_vat_id": "TI87654321",
            "customer_address": "Prešernova 5, 2000 Maribor",
            "reference": "PO-2025-0042",
            "lines": lines,
            "notes": "Handle with care",
        },
        "llm": {"model": "qwen2.5:7b", "prompt_version": "delivery_note_v1.0",
                "temperature": 0.0, "retries": 0, "fallback_used": False,
                "duration_ms": 1000, "raw_response": "{}"},
        "validation": {"confidence": 1.0, "warnings": [],
                       "needs_review": False, "critical_missing": []},
    }


def _proforma_invoice_record(
    doc_id: str = "pf111",
    pf_number: str = "PF-2025-0001",
    *,
    n_lines: int = 2,
) -> dict:
    lines = [
        {"description": f"Service {i}", "quantity": "1",
         "unit_price": "50.00", "total": "50.00"}
        for i in range(1, n_lines + 1)
    ]
    return {
        "stage": "validated",
        "doc_type": "proforma_invoice",
        "method": "digital",
        "doc_id": doc_id,
        "source_path": f"inbox/{pf_number}.pdf",
        "extracted_at": "2025-03-15T10:30:00",
        "invoice": None, "contract": None, "quote": None,
        "receipt": None, "credit_note": None,
        "purchase_order": None, "delivery_note": None,
        "proforma_invoice": {
            "proforma_number": pf_number,
            "proforma_date": "2025-03-15",
            "valid_until": "2025-04-15",
            "vendor_name": "Vendor Co.",
            "vendor_vat_id": "TI12345678",
            "vendor_address": "Slovenska 1, 1000 Ljubljana",
            "vendor_iban": "TI56200001234567891",
            "customer_name": "Customer Inc.",
            "customer_vat_id": "TI87654321",
            "customer_address": "Prešernova 5, 2000 Maribor",
            "amount_net": f"{50.0 * n_lines:.2f}",
            "amount_vat": "22.00",
            "amount_gross": "122.00",
            "vat_rate": "22.0",
            "currency": "EUR",
            "lines": lines,
            "reference": "RAC-2024-0042",
            "payment_purpose": "Advance payment",
            "notes": "Pay before delivery",
        },
        "llm": {"model": "qwen2.5:7b", "prompt_version": "proforma_invoice_v1.0",
                "temperature": 0.0, "retries": 0, "fallback_used": False,
                "duration_ms": 1000, "raw_response": "{}"},
        "validation": {"confidence": 1.0, "warnings": [],
                       "needs_review": False, "critical_missing": []},
    }


def test_excel_purchase_order_two_sheets(tmp_path: Path):
    out = tmp_path / "pos.xlsx"
    export_to_excel([_purchase_order_record()], out, doc_type="purchase_order")
    wb = load_workbook(out)
    assert set(wb.sheetnames) == {"Purchase Orders", "PO Items"}
    assert wb["Purchase Orders"].max_row == 2
    assert wb["PO Items"].max_row == 3


def test_excel_delivery_note_two_sheets(tmp_path: Path):
    out = tmp_path / "dns.xlsx"
    export_to_excel([_delivery_note_record()], out, doc_type="delivery_note")
    wb = load_workbook(out)
    assert set(wb.sheetnames) == {"Delivery Notes", "DN Items"}
    assert wb["Delivery Notes"].max_row == 2
    assert wb["DN Items"].max_row == 3


def test_excel_delivery_note_items_no_prices(tmp_path: Path):
    """DN Items sheet must NOT have unit_price or total columns."""
    out = tmp_path / "dns.xlsx"
    export_to_excel([_delivery_note_record()], out, doc_type="delivery_note")
    wb = load_workbook(out)
    headers = [c.value for c in wb["DN Items"][1]]
    assert headers == ["doc_id", "dn_number", "line_no",
                       "description", "quantity", "unit"]
    assert "unit_price" not in headers
    assert "total" not in headers


def test_excel_delivery_note_header_no_amounts(tmp_path: Path):
    """Delivery Notes sheet must NOT have amount_* columns."""
    out = tmp_path / "dns.xlsx"
    export_to_excel([_delivery_note_record()], out, doc_type="delivery_note")
    wb = load_workbook(out)
    headers = [c.value for c in wb["Delivery Notes"][1]]
    for bad in ("amount_net", "amount_vat", "amount_gross", "vat_rate", "currency"):
        assert bad not in headers


def test_excel_proforma_invoice_two_sheets(tmp_path: Path):
    out = tmp_path / "pfs.xlsx"
    export_to_excel([_proforma_invoice_record()], out, doc_type="proforma_invoice")
    wb = load_workbook(out)
    assert set(wb.sheetnames) == {"Pro-forma Invoices", "PF Items"}
    assert wb["Pro-forma Invoices"].max_row == 2
    assert wb["PF Items"].max_row == 3


def test_csv_purchase_order(tmp_path: Path):
    out = tmp_path / "pos.csv"
    export_to_csv([_purchase_order_record()], out, doc_type="purchase_order")
    with out.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    assert len(rows) == 1
    assert rows[0]["po_number"] == "PO-2025-0001"
    assert "lines_json" in rows[0]


def test_csv_delivery_note(tmp_path: Path):
    out = tmp_path / "dns.csv"
    export_to_csv([_delivery_note_record()], out, doc_type="delivery_note")
    with out.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    assert len(rows) == 1
    assert rows[0]["dn_number"] == "DN-2025-0001"
    assert "amount_gross" not in rows[0]
    # DN lines serialized – should not contain price info
    lines = json.loads(rows[0]["lines_json"])
    assert all("unit_price" not in line and "total" not in line for line in lines)


def test_csv_proforma_invoice(tmp_path: Path):
    out = tmp_path / "pfs.csv"
    export_to_csv([_proforma_invoice_record()], out, doc_type="proforma_invoice")
    with out.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    assert len(rows) == 1
    assert rows[0]["proforma_number"] == "PF-2025-0001"
    assert rows[0]["payment_purpose"] == "Advance payment"
