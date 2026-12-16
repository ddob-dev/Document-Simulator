"""Excel export: two sheets (Invoices + Line Items) via openpyxl."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from loguru import logger
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from ._common import (
    HEADER_FIELDS,
    HEADER_LABELS,
    LINE_FIELDS,
    build_header_row,
    build_line_rows,
)

# Sheet names
SHEET_HEADERS = "Invoices"
SHEET_LINES = "Line Items"

HEADER_MIN_WIDTH = 10
MAX_WIDTH = 50

HEADER_FILL = PatternFill(start_color="2C3E50", end_color="2C3E50", fill_type="solid")
HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_ALIGN = Alignment(horizontal="center", vertical="center")

FMT_NUMBER = "#,##0.00"
FMT_DATE = "DD.MM.YYYY"
FMT_DATETIME = "YYYY-MM-DD HH:MM:SS"
FMT_PERCENT = "0.00"


# ---------------------------------------------------------------- helpers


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


def export_to_excel(records: Iterable[dict], output_path: Path) -> Path:
    """Write records to an .xlsx file with two sheets."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    wb = Workbook()
    ws_headers = wb.active
    ws_headers.title = SHEET_HEADERS
    ws_headers.append(HEADER_LABELS)

    ws_lines = wb.create_sheet(SHEET_LINES)
    ws_lines.append(LINE_FIELDS)

    header_row_count = 0
    line_row_count = 0

    for record in records:
        if not isinstance(record.get("invoice"), dict):
            continue
        ws_headers.append(build_header_row(record))
        header_row_count += 1
        for line_row in build_line_rows(record):
            ws_lines.append(line_row)
            line_row_count += 1

    _style_header(ws_headers)
    _style_header(ws_lines)
    ws_headers.freeze_panes = "A2"
    ws_lines.freeze_panes = "A2"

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

    line_numeric_cols = {5, 6, 7}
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
