"""Google Sheets export via gspread (v1.3 – 5 types)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from loguru import logger

from ._common import (
    CONTRACT_HEADER_LABELS,
    CONTRACT_ITEM_FIELDS,
    CREDIT_NOTE_HEADER_LABELS,
    CREDIT_NOTE_ITEM_FIELDS,
    DELIVERY_NOTE_HEADER_LABELS,
    DELIVERY_NOTE_ITEM_FIELDS,
    HEADER_LABELS,
    LINE_FIELDS,
    PROFORMA_INVOICE_HEADER_LABELS,
    PROFORMA_INVOICE_ITEM_FIELDS,
    PURCHASE_ORDER_HEADER_LABELS,
    PURCHASE_ORDER_ITEM_FIELDS,
    QUOTE_HEADER_LABELS,
    QUOTE_ITEM_FIELDS,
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
    to_gsheets_value,
)

try:
    import gspread
    from google.oauth2.service_account import Credentials as GSCredentials
except ImportError:  # pragma: no cover
    gspread = None  # type: ignore
    GSCredentials = None  # type: ignore


SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]


class GSheetsError(Exception):
    """Raised on any Google Sheets export failure."""


@dataclass
class GSheetsResult:
    """Result of a gsheets export.

    ``invoices_written`` = header rows written (invoice/contract/quote/receipt/credit_note
    depending on doc_type).
    ``lines_written`` = item rows written (line items / obligations, or 0 for receipt).
    """

    invoices_written: int
    lines_written: int
    spreadsheet_url: str


# ---------------------------------------------------------------- config

# Per-doc_type sheet configuration
# - header_ws_attr: which GSheetsConfig field holds the header worksheet name
# - items_ws_attr:  which GSheetsConfig field holds the items worksheet name (None for receipt)
# - header_labels:  list of column labels for the header worksheet
# - header_builder: function(record) -> list[cells]
# - item_fields:    list of column names for items worksheet (None for receipt)
# - item_builder:   function(record) -> list[list[cells]] (None for receipt)
# - payload_key:    key in the record dict
_GSHEETS_CONFIG: dict[str, dict] = {
    "invoice": {
        "header_ws_attr": "worksheet_invoices",
        "items_ws_attr":  "worksheet_lines",
        "header_labels":  HEADER_LABELS,
        "header_builder": build_header_row,
        "item_fields":    LINE_FIELDS,
        "item_builder":   build_line_rows,
        "payload_key":    "invoice",
    },
    "contract": {
        "header_ws_attr": "worksheet_contracts",
        "items_ws_attr":  "worksheet_contract_items",
        "header_labels":  CONTRACT_HEADER_LABELS,
        "header_builder": build_contract_header_row,
        "item_fields":    CONTRACT_ITEM_FIELDS,
        "item_builder":   build_contract_item_rows,
        "payload_key":    "contract",
    },
    "quote": {
        "header_ws_attr": "worksheet_quotes",
        "items_ws_attr":  "worksheet_quote_items",
        "header_labels":  QUOTE_HEADER_LABELS,
        "header_builder": build_quote_header_row,
        "item_fields":    QUOTE_ITEM_FIELDS,
        "item_builder":   build_quote_item_rows,
        "payload_key":    "quote",
    },
    "receipt": {
        "header_ws_attr": "worksheet_receipts",
        "items_ws_attr":  None,  # single tab
        "header_labels":  RECEIPT_HEADER_LABELS,
        "header_builder": build_receipt_header_row,
        "item_fields":    None,
        "item_builder":   None,
        "payload_key":    "receipt",
    },
    "credit_note": {
        "header_ws_attr": "worksheet_credit_notes",
        "items_ws_attr":  "worksheet_credit_note_items",
        "header_labels":  CREDIT_NOTE_HEADER_LABELS,
        "header_builder": build_credit_note_header_row,
        "item_fields":    CREDIT_NOTE_ITEM_FIELDS,
        "item_builder":   build_credit_note_item_rows,
        "payload_key":    "credit_note",
    },
        "purchase_order": {
        "header_ws_attr": "worksheet_purchase_orders",
        "items_ws_attr":  "worksheet_purchase_order_items",
        "header_labels":  PURCHASE_ORDER_HEADER_LABELS,
        "header_builder": build_purchase_order_header_row,
        "item_fields":    PURCHASE_ORDER_ITEM_FIELDS,
        "item_builder":   build_purchase_order_item_rows,
        "payload_key":    "purchase_order",
    },
    "delivery_note": {
        "header_ws_attr": "worksheet_delivery_notes",
        "items_ws_attr":  "worksheet_delivery_note_items",
        "header_labels":  DELIVERY_NOTE_HEADER_LABELS,
        "header_builder": build_delivery_note_header_row,
        "item_fields":    DELIVERY_NOTE_ITEM_FIELDS,
        "item_builder":   build_delivery_note_item_rows,
        "payload_key":    "delivery_note",
    },
    "proforma_invoice": {
        "header_ws_attr": "worksheet_proforma_invoices",
        "items_ws_attr":  "worksheet_proforma_invoice_items",
        "header_labels":  PROFORMA_INVOICE_HEADER_LABELS,
        "header_builder": build_proforma_invoice_header_row,
        "item_fields":    PROFORMA_INVOICE_ITEM_FIELDS,
        "item_builder":   build_proforma_invoice_item_rows,
        "payload_key":    "proforma_invoice",
    },
}

_VALID_DOC_TYPES = tuple(_GSHEETS_CONFIG.keys())


# ---------------------------------------------------------------- public API


def export_to_gsheets(
    records: Iterable[dict],
    config,  # AppConfig
    *,
    dry_run: bool = False,
    append: bool = False,
    doc_type: str = "invoice",
) -> GSheetsResult:
    """Export records to Google Sheets worksheets matching the doc_type.

    Supports built-in types (config-driven) and custom types (registry-driven).
    """
    if gspread is None or GSCredentials is None:
        raise GSheetsError(
            "gspread / google-auth not installed. "
            "Run: pip install gspread google-auth"
        )

    gs_cfg = config.gsheets
    if not gs_cfg.spreadsheet_id:
        raise GSheetsError(
            "Google Sheets not configured. Set `gsheets.spreadsheet_id` "
            "in config/config.yaml (see docs/SETUP_GOOGLE_SHEETS.md)."
        )

    creds_path = Path(gs_cfg.credentials_path)
    if not creds_path.exists():
        raise GSheetsError(
            f"Service account JSON not found: {creds_path}. "
            f"See docs/SETUP_GOOGLE_SHEETS.md."
        )

    if doc_type in _GSHEETS_CONFIG:
        return _export_builtin_gsheets(
            records,
            config,
            doc_type,
            dry_run,
            append,
        )

    return _export_custom_gsheets(
        records,
        config,
        doc_type,
        dry_run,
        append,
    )


def _export_builtin_gsheets(
    records: Iterable[dict],
    config,
    doc_type: str,
    dry_run: bool,
    append: bool,
) -> GSheetsResult:
    """Export a built-in type (config-driven)."""
    gs_cfg = config.gsheets
    creds_path = Path(gs_cfg.credentials_path)

    cfg = _GSHEETS_CONFIG[doc_type]
    payload_key = cfg["payload_key"]
    header_builder = cfg["header_builder"]
    item_builder = cfg["item_builder"]

    # ---------------------------------------------------------- build rows
    header_rows: list[list] = []
    item_rows: list[list] = []

    for record in records:
        if not isinstance(record.get(payload_key), dict):
            continue
        header_rows.append(
            [to_gsheets_value(v) for v in header_builder(record)]
        )
        if item_builder is not None:
            for row in item_builder(record):
                item_rows.append([to_gsheets_value(v) for v in row])

    url = f"https://docs.google.com/spreadsheets/d/{gs_cfg.spreadsheet_id}"

    if dry_run:
        logger.info(
            "GSheets dry run ({}): {} headers, {} items → {}",
            doc_type, len(header_rows), len(item_rows), url,
        )
        return GSheetsResult(
            invoices_written=len(header_rows),
            lines_written=len(item_rows),
            spreadsheet_url=url,
        )

    # ---------------------------------------------------------- worksheet names
    header_ws_name = getattr(gs_cfg, cfg["header_ws_attr"])
    item_ws_attr = cfg["items_ws_attr"]
    item_ws_name = getattr(gs_cfg, item_ws_attr) if item_ws_attr else None

    # ---------------------------------------------------------- authenticate
    try:
        creds = GSCredentials.from_service_account_file(
            str(creds_path), scopes=SCOPES
        )
        client = gspread.authorize(creds)
        sh = client.open_by_key(gs_cfg.spreadsheet_id)
    except Exception as exc:
        raise GSheetsError(
            f"Cannot connect to Google Sheets: {exc}"
        ) from exc

    # ---------------------------------------------------------- write
    try:
        header_ws = _get_or_create_worksheet(sh, header_ws_name)
        _write_sheet(header_ws, cfg["header_labels"], header_rows, append)
        _freeze_first_row(header_ws)

        if item_ws_name is not None and cfg["item_fields"] is not None:
            item_ws = _get_or_create_worksheet(sh, item_ws_name)
            _write_sheet(item_ws, cfg["item_fields"], item_rows, append)
            _freeze_first_row(item_ws)

    except GSheetsError:
        raise
    except Exception as exc:
        raise GSheetsError(f"Google Sheets export failed: {exc}") from exc

    logger.info(
        "GSheets exported ({}): {} headers, {} items → {}",
        doc_type, len(header_rows), len(item_rows), url,
    )
    return GSheetsResult(
        invoices_written=len(header_rows),
        lines_written=len(item_rows),
        spreadsheet_url=url,
    )


# ---------------------------------------------------------------- internals


def _get_or_create_worksheet(sh, name: str):
    try:
        return sh.worksheet(name)
    except gspread.WorksheetNotFound:
        return sh.add_worksheet(title=name, rows=1000, cols=30)


def _write_sheet(ws, headers: list, rows: list[list], append: bool) -> None:
    """Write headers + rows to a worksheet (overwrite or append)."""
    if append:
        if rows:
            ws.append_rows(rows, value_input_option="USER_ENTERED")
        return

    ws.clear()
    data = [headers] + rows
    if data:
        ws.update(
            values=data,
            range_name="A1",
            value_input_option="USER_ENTERED",
        )


def _freeze_first_row(ws) -> None:
    try:
        ws.freeze(rows=1)
    except Exception as exc:
        logger.debug("freeze header failed (non-fatal): {}", exc)



# ---------------------------------------------------------------- custom types (v1.5)


def _export_custom_gsheets(
    records: Iterable[dict],
    config,
    doc_type: str,
    dry_run: bool = False,
    append: bool = False,
) -> GSheetsResult:
    """Export a custom type (registry-driven)."""
    from ._common import (
        _get_custom_payload,
        _get_custom_spec,
        build_custom_header_row,
        build_custom_item_rows,
        get_custom_display_name,
        get_custom_header_fields,
        get_custom_item_fields,
    )

    if gspread is None or GSCredentials is None:
        raise GSheetsError(
            "gspread / google-auth not installed. "
            "Run: pip install gspread google-auth"
        )

    try:
        spec = _get_custom_spec(doc_type)
    except ValueError as exc:
        # Unknown doc_type → GSheetsError (consistent with built-in path)
        raise GSheetsError(str(exc)) from exc

    header_fields = get_custom_header_fields(doc_type)
    item_fields = get_custom_item_fields(doc_type)
    header_labels = [label for _, label in header_fields]

    gs_cfg = config.gsheets
    if not gs_cfg.spreadsheet_id:
        raise GSheetsError(
            "Google Sheets not configured. Set `gsheets.spreadsheet_id` "
            "in config/config.yaml (see docs/SETUP_GOOGLE_SHEETS.md)."
        )
    creds_path = Path(gs_cfg.credentials_path)
    if not creds_path.exists():
        raise GSheetsError(
            f"Service account JSON not found: {creds_path}. "
            f"See docs/SETUP_GOOGLE_SHEETS.md."
        )

    # Build rows
    header_rows: list[list] = []
    item_rows: list[list] = []

    for record in records:
        if not _get_custom_payload(record, doc_type):
            continue
        header_rows.append(
            [to_gsheets_value(v) for v in build_custom_header_row(record, doc_type)]
        )
        if item_fields is not None:
            for row in build_custom_item_rows(record, doc_type):
                item_rows.append([to_gsheets_value(v) for v in row])

    url = f"https://docs.google.com/spreadsheets/d/{gs_cfg.spreadsheet_id}"

    if dry_run:
        logger.info(
            "GSheets dry run ({}): {} headers, {} items → {}",
            doc_type, len(header_rows), len(item_rows), url,
        )
        return GSheetsResult(
            invoices_written=len(header_rows),
            lines_written=len(item_rows),
            spreadsheet_url=url,
        )

    # Worksheet names
    display = get_custom_display_name(doc_type)
    header_ws_name = display[:100]  # GSheets limit
    item_ws_name = (
        f"{display} Items"[:100] if item_fields is not None else None
    )

    # Authenticate
    try:
        creds = GSCredentials.from_service_account_file(
            str(creds_path), scopes=SCOPES,
        )
        client = gspread.authorize(creds)
        sh = client.open_by_key(gs_cfg.spreadsheet_id)
    except Exception as exc:
        raise GSheetsError(
            f"Cannot connect to Google Sheets: {exc}"
        ) from exc

    # Write
    try:
        header_ws = _get_or_create_worksheet(sh, header_ws_name)
        _write_sheet(header_ws, header_labels, header_rows, append)
        _freeze_first_row(header_ws)

        if item_ws_name is not None and item_fields is not None:
            item_ws = _get_or_create_worksheet(sh, item_ws_name)
            _write_sheet(item_ws, item_fields, item_rows, append)
            _freeze_first_row(item_ws)

    except GSheetsError:
        raise
    except Exception as exc:
        raise GSheetsError(f"Google Sheets export failed: {exc}") from exc

    logger.info(
        "GSheets exported ({}): {} headers, {} items → {}",
        doc_type, len(header_rows), len(item_rows), url,
    )
    return GSheetsResult(
        invoices_written=len(header_rows),
        lines_written=len(item_rows),
        spreadsheet_url=url,
    )
