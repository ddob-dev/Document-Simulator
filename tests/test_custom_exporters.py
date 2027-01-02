"""Tests for custom type exporters (v1.5 step 5)."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from openpyxl import load_workbook

from invoicebot.exporters import (
    GSheetsError,
    export_to_csv,
    export_to_excel,
    export_to_gsheets,
)
from invoicebot.models.dynamic import build_model_from_yaml
from invoicebot.models.registry import (
    DocumentTypeSpec,
    FieldSpec,
    get_registry,
    reset_registry,
)


# ---------------------------------------------------------------- fixture


@pytest.fixture(autouse=True)
def _clean_registry():
    reset_registry()
    yield
    reset_registry()


# ---------------------------------------------------------------- helpers


def _register_custom(
    name: str,
    *,
    fields: list[dict],
    rules: list[dict] | None = None,
    number_prefix: str | None = None,
    critical_fields: list[str] | None = None,
) -> DocumentTypeSpec:
    """Register custom type in singleton registry."""
    registry = get_registry()
    yaml_spec = {"name": name, "fields": fields}
    Model = build_model_from_yaml(yaml_spec)
    prefix = number_prefix or (name[:3].upper() + "-")
    number_field = fields[0]["name"]

    spec = DocumentTypeSpec(
        name=name,
        display_name=name.replace("_", " ").title(),
        description="",
        number_field=number_field,
        number_prefix=prefix,
        number_format=None,
        fields=[
            FieldSpec(
                name=f["name"],
                type=f["type"],
                required=bool(f.get("required", False)),
                default=f.get("default"),
                item_fields=list(f.get("item_fields") or []),
            )
            for f in fields
        ],
        critical_fields=tuple(critical_fields or [number_field]),
        rules=list(rules or []),
        detection_signals=(rf"\b{name}\b",),
        prompt_path=Path(f"config/prompts/custom/{name}_v1.0.txt"),
        fallback_prompt_path=None,
        simulator_hints={},
        is_builtin=False,
        model_class=Model,
    )
    registry.unregister(name)  # no-op if not present
    registry.register(spec)
    return spec


def _expense_report_fields() -> list[dict]:
    return [
        {"name": "report_number", "type": "str", "required": True},
        {"name": "report_date", "type": "date", "required": True},
        {"name": "employee_name", "type": "str", "required": True},
        {"name": "total_amount", "type": "decimal", "required": True},
        {"name": "currency", "type": "str", "required": False, "default": "EUR"},
        {"name": "lines", "type": "list",
         "item_fields": ["description", "date", "category", "amount"]},
    ]


def _subscription_fields() -> list[dict]:
    return [
        {"name": "subscription_number", "type": "str", "required": True},
        {"name": "subscription_date", "type": "date", "required": True},
        {"name": "customer_name", "type": "str", "required": True},
        {"name": "amount", "type": "decimal", "required": True},
        {"name": "currency", "type": "str", "required": False, "default": "EUR"},
    ]


def _expense_record_v15(doc_id: str = "exp123") -> dict:
    """v1.5-style record (payload in 'custom')."""
    return {
        "stage": "validated",
        "doc_type": "expense_report",
        "method": "digital",
        "doc_id": doc_id,
        "source_path": "inbox/EXP-2024-0001.pdf",
        "extracted_at": "2025-03-15T10:30:00",
        "custom": {
            "report_number": "EXP-2024-0001",
            "report_date": "2025-03-15",
            "employee_name": "John Doe",
            "total_amount": "100.00",
            "currency": "EUR",
            "lines": [
                {"description": "Taxi", "date": "2025-03-14",
                 "category": "Travel", "amount": "25.00"},
                {"description": "Hotel", "date": "2025-03-14",
                 "category": "Accommodation", "amount": "75.00"},
            ],
        },
        "llm": {
            "model": "qwen2.5:7b", "prompt_version": "expense_report_v1.0",
            "temperature": 0.0, "retries": 0, "fallback_used": False,
            "duration_ms": 1000, "raw_response": "{}",
        },
        "validation": {
            "confidence": 1.0, "warnings": [],
            "needs_review": False, "critical_missing": [],
        },
    }


def _expense_record_v14(doc_id: str = "exp123") -> dict:
    """v1.4-style record (payload under doc_type key)."""
    r = _expense_record_v15(doc_id)
    r["expense_report"] = r.pop("custom")
    return r


def _subscription_record_v15(doc_id: str = "sub123") -> dict:
    return {
        "stage": "validated",
        "doc_type": "subscription",
        "method": "digital",
        "doc_id": doc_id,
        "source_path": "inbox/SUB-2024-0001.pdf",
        "extracted_at": "2025-03-15T10:30:00",
        "custom": {
            "subscription_number": "SUB-2024-0001",
            "subscription_date": "2025-03-15",
            "customer_name": "ACME d.o.o.",
            "amount": "99.00",
            "currency": "EUR",
        },
        "llm": {
            "model": "qwen2.5:7b", "prompt_version": "subscription_v1.0",
            "temperature": 0.0, "retries": 0, "fallback_used": False,
            "duration_ms": 1000, "raw_response": "{}",
        },
        "validation": {
            "confidence": 1.0, "warnings": [],
            "needs_review": False, "critical_missing": [],
        },
    }


def _gsheets_config(tmp_path: Path):
    """Build AppConfig with GSheets credentials and spreadsheet_id."""
    from invoicebot.config import AppConfig

    cfg = AppConfig()
    cfg.gsheets.spreadsheet_id = "FAKE_SPREADSHEET_ID"
    creds = tmp_path / "creds.json"
    creds.write_text(
        json.dumps({
            "type": "service_account",
            "client_email": "test@project.iam.gserviceaccount.com",
            "private_key": "fake",
        }),
        encoding="utf-8",
    )
    cfg.gsheets.credentials_path = creds
    return cfg


# ---------------------------------------------------------------- Excel


def test_excel_custom_with_list_field_creates_two_sheets(tmp_path: Path):
    _register_custom("expense_report", fields=_expense_report_fields())
    out = tmp_path / "expenses.xlsx"

    export_to_excel([_expense_record_v15()], out, doc_type="expense_report")

    wb = load_workbook(out)
    assert set(wb.sheetnames) == {"Expense Report", "Expense Report Items"}

    ws = wb["Expense Report"]
    assert ws.max_row == 2  # header + 1 record
    headers = [c.value for c in ws[1]]
    # All custom fields (list replaced by count) + meta
    for expected in ("report_number", "report_date", "employee_name",
                     "total_amount", "currency", "lines_count",
                     "doc_id", "confidence"):
        assert expected in headers

    ws_items = wb["Expense Report Items"]
    assert ws_items.max_row == 3  # header + 2 lines
    item_headers = [c.value for c in ws_items[1]]
    assert item_headers == ["doc_id", "report_number", "line_no",
                            "description", "date", "category", "amount"]


def test_excel_custom_without_list_field_single_sheet(tmp_path: Path):
    _register_custom("subscription", fields=_subscription_fields())
    out = tmp_path / "subs.xlsx"

    export_to_excel([_subscription_record_v15()], out, doc_type="subscription")

    wb = load_workbook(out)
    assert wb.sheetnames == ["Subscription"]  # only one sheet
    ws = wb["Subscription"]
    headers = [c.value for c in ws[1]]
    assert "subscription_number" in headers
    assert "customer_name" in headers
    assert "amount" in headers
    # No lines_count (no list field)
    assert "lines_count" not in headers


def test_excel_custom_lines_count_value(tmp_path: Path):
    _register_custom("expense_report", fields=_expense_report_fields())
    out = tmp_path / "expenses.xlsx"

    export_to_excel([_expense_record_v15()], out, doc_type="expense_report")
    wb = load_workbook(out)
    ws = wb["Expense Report"]
    headers = [c.value for c in ws[1]]
    count_col = headers.index("lines_count") + 1
    assert ws.cell(row=2, column=count_col).value == 2


def test_excel_custom_date_field_formatted(tmp_path: Path):
    _register_custom("expense_report", fields=_expense_report_fields())
    out = tmp_path / "expenses.xlsx"

    export_to_excel([_expense_record_v15()], out, doc_type="expense_report")
    wb = load_workbook(out)
    ws = wb["Expense Report"]
    headers = [c.value for c in ws[1]]
    date_col = headers.index("report_date") + 1
    cell = ws.cell(row=2, column=date_col)
    # Date parsed from "2025-03-15" to datetime
    assert cell.value is not None
    assert hasattr(cell.value, "year")
    assert cell.value.year == 2025


def test_excel_custom_amount_field_numeric(tmp_path: Path):
    _register_custom("expense_report", fields=_expense_report_fields())
    out = tmp_path / "expenses.xlsx"

    export_to_excel([_expense_record_v15()], out, doc_type="expense_report")
    wb = load_workbook(out)
    ws = wb["Expense Report"]
    headers = [c.value for c in ws[1]]
    amt_col = headers.index("total_amount") + 1
    cell = ws.cell(row=2, column=amt_col)
    assert isinstance(cell.value, (int, float))
    assert cell.value == 100.0


def test_excel_custom_v14_storage_also_works(tmp_path: Path):
    """Records stored under doc_type key (v1.4 style) also work."""
    _register_custom("expense_report", fields=_expense_report_fields())
    out = tmp_path / "expenses.xlsx"

    export_to_excel([_expense_record_v14()], out, doc_type="expense_report")
    wb = load_workbook(out)
    assert wb["Expense Report"].max_row == 2


def test_excel_custom_multiple_records(tmp_path: Path):
    _register_custom("expense_report", fields=_expense_report_fields())
    out = tmp_path / "expenses.xlsx"

    records = [
        _expense_record_v15("exp1"),
        _expense_record_v15("exp2"),
    ]
    export_to_excel(records, out, doc_type="expense_report")

    wb = load_workbook(out)
    assert wb["Expense Report"].max_row == 3  # header + 2
    assert wb["Expense Report Items"].max_row == 5  # header + 4 (2×2)


def test_excel_custom_skips_records_without_payload(tmp_path: Path):
    _register_custom("expense_report", fields=_expense_report_fields())
    out = tmp_path / "expenses.xlsx"

    records = [
        _expense_record_v15("exp1"),
        {"doc_id": "nope", "doc_type": "expense_report"},  # no payload
    ]
    export_to_excel(records, out, doc_type="expense_report")

    wb = load_workbook(out)
    assert wb["Expense Report"].max_row == 2  # only 1 valid record


# ---------------------------------------------------------------- CSV


def test_csv_custom_with_list_field(tmp_path: Path):
    _register_custom("expense_report", fields=_expense_report_fields())
    out = tmp_path / "expenses.csv"

    export_to_csv([_expense_record_v15()], out, doc_type="expense_report")

    with out.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f, delimiter=";"))

    assert len(rows) == 1
    row = rows[0]
    assert row["report_number"] == "EXP-2024-0001"
    assert row["employee_name"] == "John Doe"
    assert row["total_amount"] == "100.00"
    assert row["lines_count"] == "2"
    # lines_json parseable
    lines = json.loads(row["lines_json"])
    assert len(lines) == 2
    assert lines[0]["description"] == "Taxi"


def test_csv_custom_without_list_field(tmp_path: Path):
    _register_custom("subscription", fields=_subscription_fields())
    out = tmp_path / "subs.csv"

    export_to_csv([_subscription_record_v15()], out, doc_type="subscription")

    with out.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f, delimiter=";"))

    assert len(rows) == 1
    assert rows[0]["subscription_number"] == "SUB-2024-0001"
    assert "lines_json" not in rows[0]
    assert "lines_count" not in rows[0]


def test_csv_custom_v14_storage_also_works(tmp_path: Path):
    _register_custom("expense_report", fields=_expense_report_fields())
    out = tmp_path / "expenses.csv"

    export_to_csv([_expense_record_v14()], out, doc_type="expense_report")

    with out.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    assert len(rows) == 1
    assert rows[0]["report_number"] == "EXP-2024-0001"


# ---------------------------------------------------------------- GSheets (mocked)


def test_gsheets_custom_with_list_field_dry_run(tmp_path: Path):
    _register_custom("expense_report", fields=_expense_report_fields())
    cfg = _gsheets_config(tmp_path)

    result = export_to_gsheets(
        [_expense_record_v15()], cfg, dry_run=True, doc_type="expense_report",
    )

    assert result.invoices_written == 1
    assert result.lines_written == 2
    assert "FAKE_SPREADSHEET_ID" in result.spreadsheet_url


def test_gsheets_custom_with_list_field_writes_two_tabs(tmp_path: Path):
    _register_custom("expense_report", fields=_expense_report_fields())
    cfg = _gsheets_config(tmp_path)

    mock_ws_h = MagicMock()
    mock_ws_i = MagicMock()
    mock_sh = MagicMock()
    mock_sh.worksheet.side_effect = [mock_ws_h, mock_ws_i]
    mock_client = MagicMock()
    mock_client.open_by_key.return_value = mock_sh

    with patch(
        "invoicebot.exporters.gsheets.GSCredentials.from_service_account_file",
        return_value=MagicMock(),
    ), patch(
        "invoicebot.exporters.gsheets.gspread.authorize",
        return_value=mock_client,
    ):
        result = export_to_gsheets(
            [_expense_record_v15()], cfg, doc_type="expense_report",
        )

    assert result.invoices_written == 1
    assert result.lines_written == 2
    mock_ws_h.update.assert_called_once()
    mock_ws_i.update.assert_called_once()


def test_gsheets_custom_without_list_field_single_tab(tmp_path: Path):
    _register_custom("subscription", fields=_subscription_fields())
    cfg = _gsheets_config(tmp_path)

    mock_ws_h = MagicMock()
    mock_sh = MagicMock()
    mock_sh.worksheet.side_effect = [mock_ws_h]  # only 1 call!
    mock_client = MagicMock()
    mock_client.open_by_key.return_value = mock_sh

    with patch(
        "invoicebot.exporters.gsheets.GSCredentials.from_service_account_file",
        return_value=MagicMock(),
    ), patch(
        "invoicebot.exporters.gsheets.gspread.authorize",
        return_value=mock_client,
    ):
        result = export_to_gsheets(
            [_subscription_record_v15()], cfg, doc_type="subscription",
        )

    assert result.invoices_written == 1
    assert result.lines_written == 0
    mock_ws_h.update.assert_called_once()


def test_gsheets_custom_dry_run_no_api_calls(tmp_path: Path):
    _register_custom("expense_report", fields=_expense_report_fields())
    cfg = _gsheets_config(tmp_path)

    with patch(
        "invoicebot.exporters.gsheets.GSCredentials.from_service_account_file",
    ) as mock_creds, patch(
        "invoicebot.exporters.gsheets.gspread.authorize",
    ) as mock_auth:
        result = export_to_gsheets(
            [_expense_record_v15()], cfg, dry_run=True, doc_type="expense_report",
        )

    mock_creds.assert_not_called()
    mock_auth.assert_not_called()
    assert result.invoices_written == 1


# ---------------------------------------------------------------- error handling


def test_excel_invalid_doc_type_raises(tmp_path: Path):
    out = tmp_path / "bad.xlsx"
    with pytest.raises(ValueError, match="Unknown doc_type"):
        export_to_excel([], out, doc_type="not_a_real_type")


def test_csv_invalid_doc_type_raises(tmp_path: Path):
    out = tmp_path / "bad.csv"
    with pytest.raises(ValueError, match="Unknown doc_type"):
        export_to_csv([], out, doc_type="not_a_real_type")


def test_gsheets_invalid_doc_type_raises(tmp_path: Path):
    cfg = _gsheets_config(tmp_path)
    with pytest.raises(GSheetsError, match="Unknown doc_type"):
        export_to_gsheets([], cfg, doc_type="not_a_real_type")


# ---------------------------------------------------------------- built-in unaffected


def test_builtin_invoice_export_still_works(tmp_path: Path):
    """Registering custom types doesn't break built-in export."""
    _register_custom("expense_report", fields=_expense_report_fields())

    # Minimal invoice record
    invoice_record = {
        "stage": "validated",
        "doc_type": "invoice",
        "method": "digital",
        "doc_id": "inv123",
        "source_path": "inbox/RAC-2024-0001.pdf",
        "extracted_at": "2025-03-15T10:30:00",
        "invoice": {
            "invoice_number": "RAC-2024-0001",
            "invoice_date": "2025-03-15",
            "due_date": "2025-04-15",
            "vendor_name": "ACME d.o.o.",
            "vendor_vat_id": "TI12345679",
            "vendor_address": "Slovenska 1, 1000 Ljubljana",
            "vendor_iban": "TI56200001234567891",
            "customer_name": "Kupec d.d.",
            "customer_vat_id": "TI87654321",
            "amount_net": "100.00", "amount_vat": "22.00",
            "amount_gross": "122.00", "vat_rate": "22.0", "currency": "EUR",
            "lines": [{"description": "X", "quantity": "1",
                       "unit_price": "100.00", "total": "100.00"}],
            "reference": "TI00 999999",
            "payment_purpose": None, "notes": None,
        },
        "llm": {"model": "qwen2.5:7b", "prompt_version": "invoice_v1.0",
                "temperature": 0.0, "retries": 0, "fallback_used": False,
                "duration_ms": 1000, "raw_response": "{}"},
        "validation": {"confidence": 1.0, "warnings": [],
                       "needs_review": False, "critical_missing": []},
    }

    out_xlsx = tmp_path / "invoices.xlsx"
    export_to_excel([invoice_record], out_xlsx, doc_type="invoice")
    wb = load_workbook(out_xlsx)
    assert set(wb.sheetnames) == {"Invoices", "Line Items"}

    out_csv = tmp_path / "invoices.csv"
    export_to_csv([invoice_record], out_csv, doc_type="invoice")
    with out_csv.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    assert rows[0]["invoice_number"] == "RAC-2024-0001"
