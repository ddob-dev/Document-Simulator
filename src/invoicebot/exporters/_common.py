"""Shared helpers for Excel and Google Sheets exporters.

Keeping row-building logic here ensures Excel and GSheets always produce
identical column structures.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any


# Column order for the "Invoices" sheet/worksheet
HEADER_FIELDS: list[tuple[str, str]] = [
    ("doc_id",          "doc_id"),
    ("source_file",     "source_file"),
    ("processed_at",    "processed_at"),
    ("invoice_number",  "invoice_number"),
    ("invoice_date",    "invoice_date"),
    ("due_date",        "due_date"),
    ("vendor_name",     "vendor_name"),
    ("vendor_vat_id",   "vendor_vat_id"),
    ("vendor_address",  "vendor_address"),
    ("vendor_iban",     "vendor_iban"),
    ("customer_name",   "customer_name"),
    ("customer_vat_id", "customer_vat_id"),
    ("amount_net",      "amount_net"),
    ("amount_vat",      "amount_vat"),
    ("amount_gross",    "amount_gross"),
    ("vat_rate",        "vat_rate"),
    ("currency",        "currency"),
    ("lines_count",     "lines_count"),
    ("confidence",      "confidence"),
    ("needs_review",    "needs_review"),
    ("warnings",        "warnings"),
    ("model",           "model"),
    ("prompt_version",  "prompt_version"),
]

# Column order for the "Line Items" sheet/worksheet
LINE_FIELDS: list[str] = [
    "doc_id", "invoice_number", "line_no",
    "description", "quantity", "unit_price", "total",
]

HEADER_LABELS: list[str] = [label for _, label in HEADER_FIELDS]


# ---------------------------------------------------------------- converters


def to_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(Decimal(str(value)))
    except (InvalidOperation, ValueError, TypeError):
        return None


def to_date(value: Any) -> date | None:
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


def to_datetime(value: Any) -> datetime | None:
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


def basename(path_str: str | None) -> str:
    if not path_str:
        return ""
    try:
        return Path(path_str).name
    except Exception:
        return str(path_str)


def join_warnings(warnings: Any) -> str:
    if not warnings:
        return ""
    if isinstance(warnings, str):
        return warnings
    return "; ".join(str(w) for w in warnings)


# ---------------------------------------------------------------- row builders


def build_header_row(record: dict) -> list[Any]:
    """Build one row for the Invoices sheet, in HEADER_FIELDS order.

    Returns Python types (date/float/bool/str) suitable for Excel.
    GSheets callers should pass each value through `to_gsheets_value`.
    """
    invoice = record.get("invoice") or {}
    validation = record.get("validation") or {}
    llm = record.get("llm") or {}
    doc_id = record.get("doc_id", "")

    row: list[Any] = []
    for _, field in HEADER_FIELDS:
        if field == "doc_id":
            row.append(doc_id)
        elif field == "source_file":
            row.append(basename(record.get("source_path")))
        elif field == "processed_at":
            row.append(to_datetime(record.get("extracted_at")))
        elif field == "invoice_date":
            row.append(to_date(invoice.get("invoice_date")))
        elif field == "due_date":
            row.append(to_date(invoice.get("due_date")))
        elif field in ("amount_net", "amount_vat", "amount_gross", "vat_rate"):
            row.append(to_float(invoice.get(field)))
        elif field == "lines_count":
            row.append(len(invoice.get("lines") or []))
        elif field == "confidence":
            row.append(to_float(validation.get("confidence")))
        elif field == "needs_review":
            row.append(bool(validation.get("needs_review", False)))
        elif field == "warnings":
            row.append(join_warnings(validation.get("warnings")))
        elif field == "model":
            row.append(llm.get("model", ""))
        elif field == "prompt_version":
            row.append(llm.get("prompt_version", ""))
        else:
            row.append(invoice.get(field))
    return row


def build_line_rows(record: dict) -> list[list[Any]]:
    """Build 0..N rows for the Line Items sheet."""
    invoice = record.get("invoice") or {}
    doc_id = record.get("doc_id", "")
    invoice_number = invoice.get("invoice_number", "")
    rows: list[list[Any]] = []
    for idx, line in enumerate(invoice.get("lines") or [], start=1):
        rows.append([
            doc_id,
            invoice_number,
            idx,
            line.get("description", ""),
            to_float(line.get("quantity")),
            to_float(line.get("unit_price")),
            to_float(line.get("total")),
        ])
    return rows


def to_gsheets_value(value: Any) -> Any:
    """Convert Python types to values gspread can serialise (JSON-safe)."""
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return value