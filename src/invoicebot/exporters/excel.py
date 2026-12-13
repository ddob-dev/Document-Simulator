"""Excel export: two sheets (Invoices + Line Items) via openpyxl."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Iterable

from loguru import logger
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

# Sheet names
SHEET_HEADERS = "Invoices"
SHEET_LINES = "Line Items"

# Column headers for the "Računi" sheet (order matters – matches row builder)
HEADER_FIELDS: list[tuple[str, str]] = [
    ("doc_id",         "doc_id"),
    ("source_file",    "source_file"),
    ("processed_at",   "processed_at"),
    ("invoice_number", "invoice_number"),
    ("invoice_date",   "invoice_date"),
    ("due_date",       "due_date"),
    ("vendor_name",    "vendor_name"),
    ("vendor_vat_id",  "vendor_vat_id"),
    ("vendor_address", "vendor_address"),
    ("vendor_iban",    "vendor_iban"),
    ("customer_name",  "customer_name"),
    ("customer_vat_id", "customer_vat_id"),
    ("amount_net",     "amount_net"),
    ("amount_vat",     "amount_vat"),
    ("amount_gross",   "amount_gross"),
    ("vat_rate",       "vat_rate"),
    ("currency",       "currency"),
    ("lines_count",    "lines_count"),
    ("confidence",     "confidence"),
    ("needs_review",   "needs_review"),
    ("warnings",       "warnings"),
    ("model",          "model"),
    ("prompt_version", "prompt_version"),
]

LINE_FIELDS: list[str] = [
    "doc_id", "invoice_number", "line_no",
    "description", "quantity", "unit_price", "total",
]

# Column widths (in "Excel character" units). Auto-adjust limited by MAX.
HEADER_MIN_WIDTH = 10
MAX_WIDTH = 50

# Header styling
HEADER_FILL = PatternFill(start_color="2C3E50", end_color="2C3E50", fill_type="solid")
HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_ALIGN = Alignment(horizontal="center", vertical="center")

# Number / date formats
FMT_NUMBER = "#,##0.00"
FMT_DATE = "DD.MM.YYYY"
FMT_DATETIME = "YYYY-MM-DD HH:MM:SS"
FMT_PERCENT = "0.00"


# ---------------------------------------------------------------- helpers


def _to_float(value) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(Decimal(str(value)))
    except (InvalidOperation, ValueError, TypeError):
        return None


def _to_date(value) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError:
            return None
    return None


def _to_datetime(value) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None
    return None


def _basename(path_str: str | None) -> str:
    if not path_str:
        return ""
    try:
        return Path(path_str).name
    except Exception:
        return str(path_str)


def _join_warnings(warnings) -> str:
    if not warnings:
        return ""
    if isinstance(warnings, str):
        return warnings
    return "; ".join(str(w) for w in warnings)


def _style_header(ws, header_row: int = 1) -> None:
    for cell in ws[header_row]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = HEADER_ALIGN


def _auto_width(ws) -> None:
    for col_idx, column in enumerate(ws.columns, start=1):
        max_len = HEADER_MIN_WIDTH
        for cell in column:
            if cell.value is None:
                continue
            max_len = max(max_len, len(str(cell.value)))
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max_len + 2, MAX_WIDTH)


# ---------------------------------------------------------------- public API


def export_to_excel(
    records: Iterable[dict],
    output_path: Path,
) -> Path:
    """Write records to an .xlsx file with two sheets.

    Args:
        records: Iterable of raw record dicts (each must contain ``invoice``).
        output_path: Destination ``.xlsx`` path (parent dirs are created).

    Returns:
        The output path.

    Notes:
        - Rows without a valid ``invoice`` field are skipped.
        - The ``Računi`` sheet has one row per invoice.
        - The ``Postavke`` sheet has one row per invoice line, with ``doc_id`` as FK.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    wb = Workbook()
    ws_headers = wb.active
    ws_headers.title = SHEET_HEADERS
    ws_headers.append([label for _, label in HEADER_FIELDS])

    ws_lines = wb.create_sheet(SHEET_LINES)
    ws_lines.append(LINE_FIELDS)

    header_row_count = 0
    line_row_count = 0

    for record in records:
        invoice = record.get("invoice")
        if not isinstance(invoice, dict):
            continue

        doc_id = record.get("doc_id", "")
        validation = record.get("validation", {}) or {}
        llm = record.get("llm", {}) or {}

        # --- header row
        row: list = []
        for _, field in HEADER_FIELDS:
            if field == "doc_id":
                row.append(doc_id)
            elif field == "source_file":
                row.append(_basename(record.get("source_path")))
            elif field == "processed_at":
                row.append(_to_datetime(record.get("extracted_at")))
            elif field == "invoice_date":
                row.append(_to_date(invoice.get("invoice_date")))
            elif field == "due_date":
                row.append(_to_date(invoice.get("due_date")))
            elif field == "amount_net":
                row.append(_to_float(invoice.get("amount_net")))
            elif field == "amount_vat":
                row.append(_to_float(invoice.get("amount_vat")))
            elif field == "amount_gross":
                row.append(_to_float(invoice.get("amount_gross")))
            elif field == "vat_rate":
                row.append(_to_float(invoice.get("vat_rate")))
            elif field == "lines_count":
                row.append(len(invoice.get("lines") or []))
            elif field == "confidence":
                row.append(_to_float(validation.get("confidence")))
            elif field == "needs_review":
                row.append(bool(validation.get("needs_review", False)))
            elif field == "warnings":
                row.append(_join_warnings(validation.get("warnings")))
            elif field == "model":
                row.append(llm.get("model", ""))
            elif field == "prompt_version":
                row.append(llm.get("prompt_version", ""))
            else:
                row.append(invoice.get(field))
        ws_headers.append(row)
        header_row_count += 1

        # --- line rows
        invoice_number = invoice.get("invoice_number", "")
        for idx, line in enumerate(invoice.get("lines") or [], start=1):
            ws_lines.append([
                doc_id,
                invoice_number,
                idx,
                line.get("description", ""),
                _to_float(line.get("quantity")),
                _to_float(line.get("unit_price")),
                _to_float(line.get("total")),
            ])
            line_row_count += 1

    # ---------------------------------------------------------- formatting
    _style_header(ws_headers)
    _style_header(ws_lines)
    ws_headers.freeze_panes = "A2"
    ws_lines.freeze_panes = "A2"

    # Number / date formats on headers sheet
    for col_idx, (_, field) in enumerate(HEADER_FIELDS, start=1):
        letter = get_column_letter(col_idx)
        for row_idx in range(2, header_row_count + 2):
            cell = ws_headers[f"{letter}{row_idx}"]
            if field in ("amount_net", "amount_vat", "amount_gross", "vat_rate"):
                cell.number_format = FMT_NUMBER
            elif field in ("invoice_date", "due_date"):
                cell.number_format = FMT_DATE
            elif field == "processed_at":
                cell.number_format = FMT_DATETIME
            elif field == "confidence":
                cell.number_format = FMT_PERCENT

    # Number formats on lines sheet
    line_numeric_cols = {5, 6, 7}  # quantity, unit_price, total
    for row_idx in range(2, line_row_count + 2):
        for col_idx in line_numeric_cols:
            ws_lines.cell(row=row_idx, column=col_idx).number_format = FMT_NUMBER

    _auto_width(ws_headers)
    _auto_width(ws_lines)

    wb.save(output_path)
    logger.info(
        "Excel exported: {} ({} invoices, {} lines)",
        output_path, header_row_count, line_row_count,
    )
    return output_path