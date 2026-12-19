"""Google Sheets export via gspread (invoices and contracts)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from loguru import logger

from ._common import (
    CONTRACT_HEADER_LABELS,
    CONTRACT_ITEM_FIELDS,
    HEADER_LABELS,
    LINE_FIELDS,
    build_contract_header_row,
    build_contract_item_rows,
    build_header_row,
    build_line_rows,
    to_gsheets_value,
)

try:
    import gspread
    from google.oauth2.service_account import Credentials as GSCredentials
except ImportError:  # pragma: no cover
    gspread = None  # type: ignore
    GSCredentials = None  # type: ignore


SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]

_VALID_DOC_TYPES = ("invoice", "contract")


class GSheetsError(Exception):
    """Raised on any Google Sheets export failure."""


@dataclass
class GSheetsResult:
    """Result of a gsheets export.

    Field names kept for backwards compatibility:
    - ``invoices_written``: number of header rows written
      (invoices or contracts depending on doc_type)
    - ``lines_written``: number of item rows written
      (line items or contract obligations)
    """

    invoices_written: int
    lines_written: int
    spreadsheet_url: str


# ---------------------------------------------------------------- public API


def export_to_gsheets(
    records: Iterable[dict],
    config,  # AppConfig
    *,
    dry_run: bool = False,
    append: bool = False,
    doc_type: str = "invoice",
) -> GSheetsResult:
    """Export records to two Google Sheets worksheets.

    Args:
        records: Iterable of record dicts.
        config: AppConfig (uses ``config.gsheets``).
        dry_run: Build rows and return summary; do not call Google API.
        append: If True, append rows to the bottom; else overwrite.
        doc_type: "invoice" → tabs "Invoices" + "Line Items";
            "contract" → tabs "Contracts" + "Contract Items".

    Raises:
        GSheetsError: on missing config, credentials, or API failure.
    """
    if doc_type not in _VALID_DOC_TYPES:
        raise GSheetsError(
            f"Invalid doc_type for gsheets: {doc_type!r}. "
            f"Use invoice or contract."
        )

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

    # ---------------------------------------------------------- build rows
    header_rows: list[list] = []
    item_rows: list[list] = []

    for record in records:
        if doc_type == "invoice":
            if not isinstance(record.get("invoice"), dict):
                continue
            header_rows.append(
                [to_gsheets_value(v) for v in build_header_row(record)]
            )
            for lr in build_line_rows(record):
                item_rows.append([to_gsheets_value(v) for v in lr])
        else:  # contract
            if not isinstance(record.get("contract"), dict):
                continue
            header_rows.append(
                [to_gsheets_value(v) for v in build_contract_header_row(record)]
            )
            for cr in build_contract_item_rows(record):
                item_rows.append([to_gsheets_value(v) for v in cr])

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
    if doc_type == "invoice":
        header_ws_name = gs_cfg.worksheet_invoices
        item_ws_name = gs_cfg.worksheet_lines
        header_labels = HEADER_LABELS
        item_fields = LINE_FIELDS
    else:
        header_ws_name = gs_cfg.worksheet_contracts
        item_ws_name = gs_cfg.worksheet_contract_items
        header_labels = CONTRACT_HEADER_LABELS
        item_fields = CONTRACT_ITEM_FIELDS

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
        item_ws = _get_or_create_worksheet(sh, item_ws_name)

        _write_sheet(header_ws, header_labels, header_rows, append)
        _write_sheet(item_ws, item_fields, item_rows, append)

        _freeze_first_row(header_ws)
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
