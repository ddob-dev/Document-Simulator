"""Excel export: sheets per doc_type via openpyxl (v1.3 – 5 types)."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from loguru import logger
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from ._common import (
    CONTRACT_HEADER_FIELDS,
    CONTRACT_HEADER_LABELS,
    CONTRACT_ITEM_FIELDS,
    CREDIT_NOTE_HEADER_FIELDS,
    CREDIT_NOTE_HEADER_LABELS,
    CREDIT_NOTE_ITEM_FIELDS,
    DELIVERY_NOTE_HEADER_FIELDS,
    DELIVERY_NOTE_HEADER_LABELS,
    DELIVERY_NOTE_ITEM_FIELDS,
    HEADER_FIELDS,
    HEADER_LABELS,
    LINE_FIELDS,
    PROFORMA_INVOICE_HEADER_FIELDS,
    PROFORMA_INVOICE_HEADER_LABELS,
    PROFORMA_INVOICE_ITEM_FIELDS,
    PURCHASE_ORDER_HEADER_FIELDS,
    PURCHASE_ORDER_HEADER_LABELS,
    PURCHASE_ORDER_ITEM_FIELDS,
    QUOTE_HEADER_FIELDS,
    QUOTE_HEADER_LABELS,
    QUOTE_ITEM_FIELDS,
    RECEIPT_HEADER_FIELDS,
    RECEIPT_HEADER_LABELS,
    build_contract_header_row,
    build_contract_item_rows,
    build_credit_note_header_row,
    build_credit_note_item_rows,
    build_delivery_note_header_row,
    build_delivery_note_item_rows,
    build_header_row,
    build_line_rows,
    build_proforma_invoice_header_row,
    build_proforma_invoice_item_rows,
    build_purchase_order_header_row,
    build_purchase_order_item_rows,
    build_quote_header_row,
    build_quote_item_rows,
    build_receipt_header_row,
)

HEADER_MIN_WIDTH = 10
MAX_WIDTH = 50

HEADER_FILL = PatternFill(start_color="2C3E50", end_color="2C3E50", fill_type="solid")
HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_ALIGN = Alignment(horizontal="center", vertical="center")

FMT_NUMBER = "#,##0.00"
FMT_INT = "0"
FMT_DATE = "DD.MM.YYYY"
FMT_DATETIME = "YYYY-MM-DD HH:MM:SS"
FMT_PERCENT = "0.00"


# ---------------------------------------------------------------- config (v1.3)

# Per-doc_type sheet configuration.
# - header_sheet: name of the main sheet (or single sheet for receipt)
# - items_sheet:  name of the items sheet, or None (receipt has no items)
# - header_fields: list of (key, label) tuples – used for number format
# - header_builder: function(record) -> list[row cells]
# - item_fields: list of column names for items sheet (None for receipt)
# - item_builder: function(record) -> list[list[item cells]] (None for receipt)
# - payload_key: which key in the record dict contains the payload
# - date_fields / amount_fields: for number formatting
_EXCEL_CONFIG: dict[str, dict] = {
    "invoice": {
        "header_sheet": "Invoices",
        "items_sheet": "Line Items",
        "header_fields": HEADER_FIELDS,
        "header_labels": HEADER_LABELS,
        "header_builder": build_header_row,
        "item_fields": LINE_FIELDS,
        "item_builder": build_line_rows,
        "payload_key": "invoice",
        "date_fields": ("invoice_date", "due_date"),
        "amount_fields": ("amount_net", "amount_vat", "amount_gross", "vat_rate"),
    },
    "contract": {
        "header_sheet": "Contracts",
        "items_sheet": "Contract Items",
        "header_fields": CONTRACT_HEADER_FIELDS,
        "header_labels": CONTRACT_HEADER_LABELS,
        "header_builder": build_contract_header_row,
        "item_fields": CONTRACT_ITEM_FIELDS,
        "item_builder": build_contract_item_rows,
        "payload_key": "contract",
        "date_fields": ("contract_date", "effective_date", "end_date"),
        "amount_fields": ("contract_value",),
    },
    "quote": {
        "header_sheet": "Quotes",
        "items_sheet": "Quote Items",
        "header_fields": QUOTE_HEADER_FIELDS,
        "header_labels": QUOTE_HEADER_LABELS,
        "header_builder": build_quote_header_row,
        "item_fields": QUOTE_ITEM_FIELDS,
        "item_builder": build_quote_item_rows,
        "payload_key": "quote",
        "date_fields": ("quote_date", "valid_until"),
        "amount_fields": ("amount_net", "amount_vat", "amount_gross", "vat_rate"),
    },
    "receipt": {
        "header_sheet": "Receipts",
        "items_sheet": None,  # single sheet
        "header_fields": RECEIPT_HEADER_FIELDS,
        "header_labels": RECEIPT_HEADER_LABELS,
        "header_builder": build_receipt_header_row,
        "item_fields": None,
        "item_builder": None,
        "payload_key": "receipt",
        "date_fields": ("receipt_date",),
        "amount_fields": ("amount",),
    },
    "credit_note": {
        "header_sheet": "Credit Notes",
        "items_sheet": "Credit Note Items",
        "header_fields": CREDIT_NOTE_HEADER_FIELDS,
        "header_labels": CREDIT_NOTE_HEADER_LABELS,
        "header_builder": build_credit_note_header_row,
        "item_fields": CREDIT_NOTE_ITEM_FIELDS,
        "item_builder": build_credit_note_item_rows,
        "payload_key": "credit_note",
        "date_fields": ("credit_date",),
        "amount_fields": ("amount_net", "amount_vat", "amount_gross", "vat_rate"),
    },
        "purchase_order": {
        "header_sheet": "Purchase Orders",
        "items_sheet": "PO Items",
        "header_fields": PURCHASE_ORDER_HEADER_FIELDS,
        "header_labels": PURCHASE_ORDER_HEADER_LABELS,
        "header_builder": build_purchase_order_header_row,
        "item_fields": PURCHASE_ORDER_ITEM_FIELDS,
        "item_builder": build_purchase_order_item_rows,
        "payload_key": "purchase_order",
        "date_fields": ("po_date", "delivery_date"),
        "amount_fields": ("amount_net", "amount_vat", "amount_gross", "vat_rate"),
    },
    "delivery_note": {
        "header_sheet": "Delivery Notes",
        "items_sheet": "DN Items",
        "header_fields": DELIVERY_NOTE_HEADER_FIELDS,
        "header_labels": DELIVERY_NOTE_HEADER_LABELS,
        "header_builder": build_delivery_note_header_row,
        "item_fields": DELIVERY_NOTE_ITEM_FIELDS,
        "item_builder": build_delivery_note_item_rows,
        "payload_key": "delivery_note",
        "date_fields": ("dn_date", "delivery_date"),
        "amount_fields": (),  # DN has no amounts
    },
    "proforma_invoice": {
        "header_sheet": "Pro-forma Invoices",
        "items_sheet": "PF Items",
        "header_fields": PROFORMA_INVOICE_HEADER_FIELDS,
        "header_labels": PROFORMA_INVOICE_HEADER_LABELS,
        "header_builder": build_proforma_invoice_header_row,
        "item_fields": PROFORMA_INVOICE_ITEM_FIELDS,
        "item_builder": build_proforma_invoice_item_rows,
        "payload_key": "proforma_invoice",
        "date_fields": ("proforma_date", "valid_until"),
        "amount_fields": ("amount_net", "amount_vat", "amount_gross", "vat_rate"),
    },
}

_VALID_DOC_TYPES = tuple(_EXCEL_CONFIG.keys())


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


def _apply_header_formats(
    ws_headers,
    header_row_count: int,
    header_fields: list[tuple[str, str]],
    date_fields: tuple[str, ...],
    amount_fields: tuple[str, ...],
    int_fields: tuple[str, ...] = (),
) -> None:
    """Apply number/date formats to the header sheet columns."""
    for col_idx, (_, field) in enumerate(header_fields, start=1):
        letter = get_column_letter(col_idx)
        for row_idx in range(2, header_row_count + 2):
            cell = ws_headers[f"{letter}{row_idx}"]
            if field in amount_fields:
                cell.number_format = FMT_NUMBER
            elif field in int_fields:
                cell.number_format = FMT_INT
            elif field in date_fields:
                cell.number_format = FMT_DATE
            elif field == "processed_at":
                cell.number_format = FMT_DATETIME
            elif field == "confidence":
                cell.number_format = FMT_PERCENT


# ---------------------------------------------------------------- public API


def export_to_excel(
    records: Iterable[dict],
    output_path: Path,
    doc_type: str = "invoice",
) -> Path:
    """Write records to an .xlsx file with sheets matching the doc_type.

    Args:
        records: Iterable of raw record dicts.
        output_path: Destination ``.xlsx`` path (parent dirs created).
        doc_type: "invoice" | "contract" | "quote" | "receipt" | "credit_note".
            Receipt produces a single sheet (no items); others produce two.

    Returns:
        The output path.
    """
    if doc_type not in _EXCEL_CONFIG:
        raise ValueError(
            f"Invalid doc_type: {doc_type!r}. Use one of: {_VALID_DOC_TYPES}."
        )

    cfg = _EXCEL_CONFIG[doc_type]
    payload_key = cfg["payload_key"]
    header_builder = cfg["header_builder"]
    items_sheet_name = cfg["items_sheet"]
    item_fields = cfg["item_fields"]
    item_builder = cfg["item_builder"]

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    wb = Workbook()
    ws_headers = wb.active
    ws_headers.title = cfg["header_sheet"]
    ws_headers.append(cfg["header_labels"])

    ws_lines = None
    if items_sheet_name is not None:
        ws_lines = wb.create_sheet(items_sheet_name)
        ws_lines.append(item_fields)

    header_row_count = 0
    line_row_count = 0

    for record in records:
        if not isinstance(record.get(payload_key), dict):
            continue
        ws_headers.append(header_builder(record))
        header_row_count += 1
        if item_builder is not None:
            for row in item_builder(record):
                ws_lines.append(row)
                line_row_count += 1

    _style_header(ws_headers)
    ws_headers.freeze_panes = "A2"

    if ws_lines is not None:
        _style_header(ws_lines)
        ws_lines.freeze_panes = "A2"

    # Extra int format for contract's payment_terms
    int_fields = ("payment_terms",) if doc_type == "contract" else ()
    _apply_header_formats(
        ws_headers, header_row_count,
        cfg["header_fields"], cfg["date_fields"], cfg["amount_fields"],
        int_fields=int_fields,
    )

    # Apply number format to numeric item columns (quantity, unit_price, total).
    # Some item sheets don't have these columns (e.g. contract items only have
    # doc_id, contract_number, item_no, obligation) – only format what exists.
    numeric_item_names = {"quantity", "unit_price", "total"}
    if (
        ws_lines is not None
        and line_row_count > 0
        and item_fields is not None
    ):
        numeric_col_indices = [
            idx
            for idx, name in enumerate(item_fields, start=1)
            if name in numeric_item_names
        ]
        for row_idx in range(2, line_row_count + 2):
            for col_idx in numeric_col_indices:
                ws_lines.cell(row=row_idx, column=col_idx).number_format = FMT_NUMBER

    _auto_width(ws_headers)
    if ws_lines is not None:
        _auto_width(ws_lines)

    wb.save(output_path)
    logger.info(
        "Excel exported ({}): {} ({} headers, {} items)",
        doc_type, output_path, header_row_count, line_row_count,
    )
    return output_path
