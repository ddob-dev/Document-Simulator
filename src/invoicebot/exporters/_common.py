"""Shared helpers for Excel and Google Sheets exporters.

Keeping row-building logic here ensures Excel and GSheets always produce
identical column structures.
"""

from __future__ import annotations

import json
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



# ====================================================================
# Contract field definitions
# ====================================================================

# Column order for the "Contracts" sheet/worksheet
CONTRACT_HEADER_FIELDS: list[tuple[str, str]] = [
    ("doc_id",            "doc_id"),
    ("source_file",       "source_file"),
    ("processed_at",      "processed_at"),
    ("contract_number",   "contract_number"),
    ("contract_date",     "contract_date"),
    ("effective_date",    "effective_date"),
    ("end_date",          "end_date"),
    ("party_a_name",      "party_a_name"),
    ("party_a_vat_id",    "party_a_vat_id"),
    ("party_a_address",   "party_a_address"),
    ("party_b_name",      "party_b_name"),
    ("party_b_vat_id",    "party_b_vat_id"),
    ("party_b_address",   "party_b_address"),
    ("contract_value",    "contract_value"),
    ("currency",          "currency"),
    ("payment_terms",     "payment_terms"),
    ("contract_type",     "contract_type"),
    ("obligations_count", "obligations_count"),
    ("termination_terms", "termination_terms"),
    ("confidence",        "confidence"),
    ("needs_review",      "needs_review"),
    ("warnings",          "warnings"),
    ("model",             "model"),
    ("prompt_version",    "prompt_version"),
]

CONTRACT_HEADER_LABELS: list[str] = [label for _, label in CONTRACT_HEADER_FIELDS]

# Column order for the "Contract Items" sheet/worksheet
CONTRACT_ITEM_FIELDS: list[str] = [
    "doc_id", "contract_number", "item_no", "obligation",
]


def build_contract_header_row(record: dict) -> list[Any]:
    """Build one row for the Contracts sheet, in CONTRACT_HEADER_FIELDS order.

    Returns Python types (date/int/float/bool/str) suitable for Excel.
    GSheets callers should pass each value through `to_gsheets_value`.
    """
    contract = record.get("contract") or {}
    validation = record.get("validation") or {}
    llm = record.get("llm") or {}
    doc_id = record.get("doc_id", "")

    row: list[Any] = []
    for _, field in CONTRACT_HEADER_FIELDS:
        if field == "doc_id":
            row.append(doc_id)
        elif field == "source_file":
            row.append(basename(record.get("source_path")))
        elif field == "processed_at":
            row.append(to_datetime(record.get("extracted_at")))
        elif field in ("contract_date", "effective_date", "end_date"):
            row.append(to_date(contract.get(field)))
        elif field == "contract_value":
            row.append(to_float(contract.get("contract_value")))
        elif field == "payment_terms":
            pt = contract.get("payment_terms")
            if pt is None or pt == "":
                row.append(None)
            else:
                try:
                    row.append(int(pt))
                except (ValueError, TypeError):
                    row.append(None)
        elif field == "obligations_count":
            row.append(len(contract.get("key_obligations") or []))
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
            row.append(contract.get(field))
    return row


def build_contract_item_rows(record: dict) -> list[list[Any]]:
    """Build 0..N rows for the Contract Items sheet – one per obligation."""
    contract = record.get("contract") or {}
    doc_id = record.get("doc_id", "")
    contract_number = contract.get("contract_number", "")
    rows: list[list[Any]] = []
    for idx, obligation in enumerate(
        contract.get("key_obligations") or [], start=1
    ):
        rows.append([
            doc_id,
            contract_number,
            idx,
            obligation if isinstance(obligation, str) else str(obligation),
        ])
    return rows



# ====================================================================
# Quote field definitions (v1.3)
# ====================================================================

QUOTE_HEADER_FIELDS: list[tuple[str, str]] = [
    ("doc_id",           "doc_id"),
    ("source_file",      "source_file"),
    ("processed_at",     "processed_at"),
    ("quote_number",     "quote_number"),
    ("quote_date",       "quote_date"),
    ("valid_until",      "valid_until"),
    ("vendor_name",      "vendor_name"),
    ("vendor_vat_id",    "vendor_vat_id"),
    ("vendor_address",   "vendor_address"),
    ("customer_name",    "customer_name"),
    ("customer_vat_id",  "customer_vat_id"),
    ("customer_address", "customer_address"),
    ("amount_net",       "amount_net"),
    ("amount_vat",       "amount_vat"),
    ("amount_gross",     "amount_gross"),
    ("vat_rate",         "vat_rate"),
    ("currency",         "currency"),
    ("lines_count",      "lines_count"),
    ("terms",            "terms"),
    ("confidence",       "confidence"),
    ("needs_review",     "needs_review"),
    ("warnings",         "warnings"),
    ("model",            "model"),
    ("prompt_version",   "prompt_version"),
]

QUOTE_HEADER_LABELS: list[str] = [label for _, label in QUOTE_HEADER_FIELDS]

QUOTE_ITEM_FIELDS: list[str] = [
    "doc_id", "quote_number", "line_no",
    "description", "quantity", "unit_price", "total",
]


def build_quote_header_row(record: dict) -> list[Any]:
    """Build one row for the Quotes sheet."""
    quote = record.get("quote") or {}
    validation = record.get("validation") or {}
    llm = record.get("llm") or {}
    doc_id = record.get("doc_id", "")

    row: list[Any] = []
    for _, field in QUOTE_HEADER_FIELDS:
        if field == "doc_id":
            row.append(doc_id)
        elif field == "source_file":
            row.append(basename(record.get("source_path")))
        elif field == "processed_at":
            row.append(to_datetime(record.get("extracted_at")))
        elif field in ("quote_date", "valid_until"):
            row.append(to_date(quote.get(field)))
        elif field in ("amount_net", "amount_vat", "amount_gross", "vat_rate"):
            row.append(to_float(quote.get(field)))
        elif field == "lines_count":
            row.append(len(quote.get("lines") or []))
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
            row.append(quote.get(field))
    return row


def build_quote_item_rows(record: dict) -> list[list[Any]]:
    """Build 0..N rows for the Quote Items sheet."""
    quote = record.get("quote") or {}
    doc_id = record.get("doc_id", "")
    quote_number = quote.get("quote_number", "")
    rows: list[list[Any]] = []
    for idx, line in enumerate(quote.get("lines") or [], start=1):
        rows.append([
            doc_id,
            quote_number,
            idx,
            line.get("description", ""),
            to_float(line.get("quantity")),
            to_float(line.get("unit_price")),
            to_float(line.get("total")),
        ])
    return rows


# ====================================================================
# Receipt field definitions (v1.3 – single sheet, no items)
# ====================================================================

RECEIPT_HEADER_FIELDS: list[tuple[str, str]] = [
    ("doc_id",         "doc_id"),
    ("source_file",    "source_file"),
    ("processed_at",   "processed_at"),
    ("receipt_number", "receipt_number"),
    ("receipt_date",   "receipt_date"),
    ("payer_name",     "payer_name"),
    ("payee_name",     "payee_name"),
    ("payee_vat_id",   "payee_vat_id"),
    ("amount",         "amount"),
    ("currency",       "currency"),
    ("payment_method", "payment_method"),
    ("reference",      "reference"),
    ("confidence",     "confidence"),
    ("needs_review",   "needs_review"),
    ("warnings",       "warnings"),
    ("model",          "model"),
    ("prompt_version", "prompt_version"),
]

RECEIPT_HEADER_LABELS: list[str] = [label for _, label in RECEIPT_HEADER_FIELDS]


def build_receipt_header_row(record: dict) -> list[Any]:
    """Build one row for the Receipts sheet (single, no items)."""
    receipt = record.get("receipt") or {}
    validation = record.get("validation") or {}
    llm = record.get("llm") or {}
    doc_id = record.get("doc_id", "")

    row: list[Any] = []
    for _, field in RECEIPT_HEADER_FIELDS:
        if field == "doc_id":
            row.append(doc_id)
        elif field == "source_file":
            row.append(basename(record.get("source_path")))
        elif field == "processed_at":
            row.append(to_datetime(record.get("extracted_at")))
        elif field == "receipt_date":
            row.append(to_date(receipt.get(field)))
        elif field == "amount":
            row.append(to_float(receipt.get(field)))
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
            row.append(receipt.get(field))
    return row


# ====================================================================
# Credit Note field definitions (v1.3)
# ====================================================================

CREDIT_NOTE_HEADER_FIELDS: list[tuple[str, str]] = [
    ("doc_id",                  "doc_id"),
    ("source_file",             "source_file"),
    ("processed_at",            "processed_at"),
    ("credit_number",           "credit_number"),
    ("credit_date",             "credit_date"),
    ("vendor_name",             "vendor_name"),
    ("vendor_vat_id",           "vendor_vat_id"),
    ("vendor_address",          "vendor_address"),
    ("customer_name",           "customer_name"),
    ("customer_vat_id",         "customer_vat_id"),
    ("customer_address",        "customer_address"),
    ("amount_net",              "amount_net"),
    ("amount_vat",              "amount_vat"),
    ("amount_gross",            "amount_gross"),
    ("vat_rate",                "vat_rate"),
    ("currency",                "currency"),
    ("original_invoice_number", "original_invoice_number"),
    ("reason",                  "reason"),
    ("lines_count",             "lines_count"),
    ("confidence",              "confidence"),
    ("needs_review",            "needs_review"),
    ("warnings",                "warnings"),
    ("model",                   "model"),
    ("prompt_version",          "prompt_version"),
]

CREDIT_NOTE_HEADER_LABELS: list[str] = [
    label for _, label in CREDIT_NOTE_HEADER_FIELDS
]

CREDIT_NOTE_ITEM_FIELDS: list[str] = [
    "doc_id", "credit_number", "line_no",
    "description", "quantity", "unit_price", "total",
]


def build_credit_note_header_row(record: dict) -> list[Any]:
    """Build one row for the Credit Notes sheet."""
    cn = record.get("credit_note") or {}
    validation = record.get("validation") or {}
    llm = record.get("llm") or {}
    doc_id = record.get("doc_id", "")

    row: list[Any] = []
    for _, field in CREDIT_NOTE_HEADER_FIELDS:
        if field == "doc_id":
            row.append(doc_id)
        elif field == "source_file":
            row.append(basename(record.get("source_path")))
        elif field == "processed_at":
            row.append(to_datetime(record.get("extracted_at")))
        elif field == "credit_date":
            row.append(to_date(cn.get(field)))
        elif field in ("amount_net", "amount_vat", "amount_gross", "vat_rate"):
            row.append(to_float(cn.get(field)))
        elif field == "lines_count":
            row.append(len(cn.get("lines") or []))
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
            row.append(cn.get(field))
    return row


def build_credit_note_item_rows(record: dict) -> list[list[Any]]:
    """Build 0..N rows for the Credit Note Items sheet."""
    cn = record.get("credit_note") or {}
    doc_id = record.get("doc_id", "")
    credit_number = cn.get("credit_number", "")
    rows: list[list[Any]] = []
    for idx, line in enumerate(cn.get("lines") or [], start=1):
        rows.append([
            doc_id,
            credit_number,
            idx,
            line.get("description", ""),
            to_float(line.get("quantity")),
            to_float(line.get("unit_price")),
            to_float(line.get("total")),
        ])
    return rows



# ====================================================================
# Purchase Order field definitions (v1.4)
# ====================================================================

PURCHASE_ORDER_HEADER_FIELDS: list[tuple[str, str]] = [
    ("doc_id", "doc_id"),
    ("source_file", "source_file"),
    ("processed_at", "processed_at"),
    ("po_number", "po_number"),
    ("po_date", "po_date"),
    ("delivery_date", "delivery_date"),
    ("supplier_name", "supplier_name"),
    ("supplier_vat_id", "supplier_vat_id"),
    ("supplier_address", "supplier_address"),
    ("buyer_name", "buyer_name"),
    ("buyer_vat_id", "buyer_vat_id"),
    ("buyer_address", "buyer_address"),
    ("amount_net", "amount_net"),
    ("amount_vat", "amount_vat"),
    ("amount_gross", "amount_gross"),
    ("vat_rate", "vat_rate"),
    ("currency", "currency"),
    ("lines_count", "lines_count"),
    ("terms", "terms"),
    ("reference", "reference"),
    ("confidence", "confidence"),
    ("needs_review", "needs_review"),
    ("warnings", "warnings"),
    ("model", "model"),
    ("prompt_version", "prompt_version"),
]

PURCHASE_ORDER_HEADER_LABELS: list[str] = [
    label for _, label in PURCHASE_ORDER_HEADER_FIELDS
]

PURCHASE_ORDER_ITEM_FIELDS: list[str] = [
    "doc_id", "po_number", "line_no",
    "description", "quantity", "unit_price", "total",
]


def build_purchase_order_header_row(record: dict) -> list[Any]:
    """Build one row for the Purchase Orders sheet."""
    po = record.get("purchase_order") or {}
    validation = record.get("validation") or {}
    llm = record.get("llm") or {}
    doc_id = record.get("doc_id", "")

    row: list[Any] = []
    for _, field in PURCHASE_ORDER_HEADER_FIELDS:
        if field == "doc_id":
            row.append(doc_id)
        elif field == "source_file":
            row.append(basename(record.get("source_path")))
        elif field == "processed_at":
            row.append(to_datetime(record.get("extracted_at")))
        elif field in ("po_date", "delivery_date"):
            row.append(to_date(po.get(field)))
        elif field in ("amount_net", "amount_vat", "amount_gross", "vat_rate"):
            row.append(to_float(po.get(field)))
        elif field == "lines_count":
            row.append(len(po.get("lines") or []))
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
            row.append(po.get(field))
    return row


def build_purchase_order_item_rows(record: dict) -> list[list[Any]]:
    """Build 0..N rows for the PO Items sheet."""
    po = record.get("purchase_order") or {}
    doc_id = record.get("doc_id", "")
    po_number = po.get("po_number", "")
    rows: list[list[Any]] = []
    for idx, line in enumerate(po.get("lines") or [], start=1):
        rows.append([
            doc_id,
            po_number,
            idx,
            line.get("description", ""),
            to_float(line.get("quantity")),
            to_float(line.get("unit_price")),
            to_float(line.get("total")),
        ])
    return rows


# ====================================================================
# Delivery Note field definitions (v1.4 – NO AMOUNTS)
# ====================================================================

DELIVERY_NOTE_HEADER_FIELDS: list[tuple[str, str]] = [
    ("doc_id", "doc_id"),
    ("source_file", "source_file"),
    ("processed_at", "processed_at"),
    ("dn_number", "dn_number"),
    ("dn_date", "dn_date"),
    ("delivery_date", "delivery_date"),
    ("vendor_name", "vendor_name"),
    ("vendor_vat_id", "vendor_vat_id"),
    ("vendor_address", "vendor_address"),
    ("customer_name", "customer_name"),
    ("customer_vat_id", "customer_vat_id"),
    ("customer_address", "customer_address"),
    ("reference", "reference"),
    ("lines_count", "lines_count"),
    ("notes", "notes"),
    ("confidence", "confidence"),
    ("needs_review", "needs_review"),
    ("warnings", "warnings"),
    ("model", "model"),
    ("prompt_version", "prompt_version"),
]

DELIVERY_NOTE_HEADER_LABELS: list[str] = [
    label for _, label in DELIVERY_NOTE_HEADER_FIELDS
]

# DN items have NO PRICES – only description, quantity, unit
DELIVERY_NOTE_ITEM_FIELDS: list[str] = [
    "doc_id", "dn_number", "line_no",
    "description", "quantity", "unit",
]


def build_delivery_note_header_row(record: dict) -> list[Any]:
    """Build one row for the Delivery Notes sheet (NO amount columns)."""
    dn = record.get("delivery_note") or {}
    validation = record.get("validation") or {}
    llm = record.get("llm") or {}
    doc_id = record.get("doc_id", "")

    row: list[Any] = []
    for _, field in DELIVERY_NOTE_HEADER_FIELDS:
        if field == "doc_id":
            row.append(doc_id)
        elif field == "source_file":
            row.append(basename(record.get("source_path")))
        elif field == "processed_at":
            row.append(to_datetime(record.get("extracted_at")))
        elif field in ("dn_date", "delivery_date"):
            row.append(to_date(dn.get(field)))
        elif field == "lines_count":
            row.append(len(dn.get("lines") or []))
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
            row.append(dn.get(field))
    return row


def build_delivery_note_item_rows(record: dict) -> list[list[Any]]:
    """Build 0..N rows for the DN Items sheet (NO prices)."""
    dn = record.get("delivery_note") or {}
    doc_id = record.get("doc_id", "")
    dn_number = dn.get("dn_number", "")
    rows: list[list[Any]] = []
    for idx, line in enumerate(dn.get("lines") or [], start=1):
        rows.append([
            doc_id,
            dn_number,
            idx,
            line.get("description", ""),
            to_float(line.get("quantity")),
            line.get("unit") or "",
        ])
    return rows


# ====================================================================
# Pro-forma Invoice field definitions (v1.4)
# ====================================================================

PROFORMA_INVOICE_HEADER_FIELDS: list[tuple[str, str]] = [
    ("doc_id", "doc_id"),
    ("source_file", "source_file"),
    ("processed_at", "processed_at"),
    ("proforma_number", "proforma_number"),
    ("proforma_date", "proforma_date"),
    ("valid_until", "valid_until"),
    ("vendor_name", "vendor_name"),
    ("vendor_vat_id", "vendor_vat_id"),
    ("vendor_address", "vendor_address"),
    ("vendor_iban", "vendor_iban"),
    ("customer_name", "customer_name"),
    ("customer_vat_id", "customer_vat_id"),
    ("customer_address", "customer_address"),
    ("amount_net", "amount_net"),
    ("amount_vat", "amount_vat"),
    ("amount_gross", "amount_gross"),
    ("vat_rate", "vat_rate"),
    ("currency", "currency"),
    ("lines_count", "lines_count"),
    ("reference", "reference"),
    ("payment_purpose", "payment_purpose"),
    ("notes", "notes"),
    ("confidence", "confidence"),
    ("needs_review", "needs_review"),
    ("warnings", "warnings"),
    ("model", "model"),
    ("prompt_version", "prompt_version"),
]

PROFORMA_INVOICE_HEADER_LABELS: list[str] = [
    label for _, label in PROFORMA_INVOICE_HEADER_FIELDS
]

PROFORMA_INVOICE_ITEM_FIELDS: list[str] = [
    "doc_id", "proforma_number", "line_no",
    "description", "quantity", "unit_price", "total",
]


def build_proforma_invoice_header_row(record: dict) -> list[Any]:
    """Build one row for the Pro-forma Invoices sheet."""
    pf = record.get("proforma_invoice") or {}
    validation = record.get("validation") or {}
    llm = record.get("llm") or {}
    doc_id = record.get("doc_id", "")

    row: list[Any] = []
    for _, field in PROFORMA_INVOICE_HEADER_FIELDS:
        if field == "doc_id":
            row.append(doc_id)
        elif field == "source_file":
            row.append(basename(record.get("source_path")))
        elif field == "processed_at":
            row.append(to_datetime(record.get("extracted_at")))
        elif field in ("proforma_date", "valid_until"):
            row.append(to_date(pf.get(field)))
        elif field in ("amount_net", "amount_vat", "amount_gross", "vat_rate"):
            row.append(to_float(pf.get(field)))
        elif field == "lines_count":
            row.append(len(pf.get("lines") or []))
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
            row.append(pf.get(field))
    return row


def build_proforma_invoice_item_rows(record: dict) -> list[list[Any]]:
    """Build 0..N rows for the PF Items sheet."""
    pf = record.get("proforma_invoice") or {}
    doc_id = record.get("doc_id", "")
    pf_number = pf.get("proforma_number", "")
    rows: list[list[Any]] = []
    for idx, line in enumerate(pf.get("lines") or [], start=1):
        rows.append([
            doc_id,
            pf_number,
            idx,
            line.get("description", ""),
            to_float(line.get("quantity")),
            to_float(line.get("unit_price")),
            to_float(line.get("total")),
        ])
    return rows



# ====================================================================
# Custom type helpers (v1.5)
# ====================================================================

# Standard metadata columns added to every custom type header sheet
STANDARD_META_FIELDS: list[tuple[str, str]] = [
    ("doc_id",         "doc_id"),
    ("source_file",    "source_file"),
    ("processed_at",   "processed_at"),
    ("confidence",     "confidence"),
    ("needs_review",   "needs_review"),
    ("warnings",       "warnings"),
    ("model",          "model"),
    ("prompt_version", "prompt_version"),
]

# Known numeric / date item field names (heuristic for formatting)
_CUSTOM_NUMERIC_ITEM_NAMES: frozenset[str] = frozenset({
    "amount", "unit_price", "total", "hours", "quantity",
})

_CUSTOM_DATE_ITEM_NAMES: frozenset[str] = frozenset({"date"})


def _get_custom_spec(doc_type: str):
    """Get custom type spec from registry. Raises ValueError if not custom."""
    from invoicebot.models.registry import get_registry

    registry = get_registry()
    if not registry.has(doc_type):
        raise ValueError(
            f"Unknown doc_type: {doc_type!r}. "
            f"Known: {sorted(registry.known_types())}"
        )
    spec = registry.get(doc_type)
    if spec.is_builtin:
        raise ValueError(
            f"doc_type {doc_type!r} is a built-in type, not custom. "
            f"Use the built-in exporter path."
        )
    return spec


def _get_custom_payload(record: dict, doc_type: str) -> dict:
    """Extract custom payload from record (v1.5 canonical or v1.4 fallback).

    - v1.5 canonical: ``record["custom"] = {...}``
    - v1.4 compat: ``record[doc_type] = {...}`` (e.g. record["expense_report"])
    """
    if isinstance(record.get("custom"), dict):
        return record["custom"]
    if isinstance(record.get(doc_type), dict):
        return record[doc_type]
    return {}


def get_custom_display_name(doc_type: str) -> str:
    """Return display_name for custom type (used for sheet/tab names)."""
    return _get_custom_spec(doc_type).display_name


def get_custom_header_fields(doc_type: str) -> list[tuple[str, str]]:
    """Return (key, label) for custom type header sheet.

    - Non-list fields: ``(name, name)``
    - List field: replaced by ``(<name>_count, <name>_count)``
    - Appends ``STANDARD_META_FIELDS``
    """
    spec = _get_custom_spec(doc_type)
    fields: list[tuple[str, str]] = []
    for f in spec.fields:
        if f.type == "list":
            count_key = f"{f.name}_count"
            fields.append((count_key, count_key))
        else:
            fields.append((f.name, f.name))
    return fields + list(STANDARD_META_FIELDS)


def get_custom_item_fields(doc_type: str) -> list[str] | None:
    """Return item field names for custom type, or None if no list field.

    Prefix: ``doc_id``, ``<number_field>``, ``line_no``, then item_fields.
    """
    spec = _get_custom_spec(doc_type)
    for f in spec.fields:
        if f.type == "list":
            return ["doc_id", spec.number_field, "line_no"] + list(f.item_fields)
    return None


def build_custom_header_row(record: dict, doc_type: str) -> list:
    """Build one header row for a custom type record."""
    spec = _get_custom_spec(doc_type)
    doc = _get_custom_payload(record, doc_type)
    validation = record.get("validation") or {}
    llm = record.get("llm") or {}
    doc_id = record.get("doc_id", "")

    row: list = []
    for f in spec.fields:
        if f.type == "list":
            row.append(len(doc.get(f.name) or []))
            continue
        val = doc.get(f.name)
        if f.type == "date" and val:
            val = to_date(val)
        elif f.type == "decimal" and val is not None:
            val = to_float(val)
        row.append(val)

    row.extend([
        doc_id,
        basename(record.get("source_path")),
        to_datetime(record.get("extracted_at")),
        to_float(validation.get("confidence")),
        bool(validation.get("needs_review", False)),
        join_warnings(validation.get("warnings")),
        llm.get("model", ""),
        llm.get("prompt_version", ""),
    ])
    return row


def build_custom_item_rows(record: dict, doc_type: str) -> list[list]:
    """Build 0..N item rows for a custom type record."""
    spec = _get_custom_spec(doc_type)
    doc = _get_custom_payload(record, doc_type)
    doc_id = record.get("doc_id", "")
    number = doc.get(spec.number_field, "")

    rows: list[list] = []
    for f in spec.fields:
        if f.type != "list":
            continue
        for idx, line in enumerate(doc.get(f.name) or [], start=1):
            row: list = [doc_id, number, idx]
            for ifname in f.item_fields:
                val = (
                    line.get(ifname) if isinstance(line, dict)
                    else getattr(line, ifname, None)
                )
                lower = ifname.lower()
                if lower in _CUSTOM_DATE_ITEM_NAMES and val:
                    val = to_date(val)
                elif lower in _CUSTOM_NUMERIC_ITEM_NAMES and val is not None:
                    val = to_float(val)
                row.append(val)
            rows.append(row)
        break  # only one list field supported in v1.5
    return rows


def get_custom_csv_fields(doc_type: str) -> list[str]:
    """Return CSV field names (keys) for custom type.

    List fields expand to ``<field>_count`` + ``<field>_json``.
    """
    spec = _get_custom_spec(doc_type)
    fields: list[str] = []
    for f in spec.fields:
        if f.type == "list":
            fields.append(f"{f.name}_count")
            fields.append(f"{f.name}_json")
        else:
            fields.append(f.name)
    fields.extend(k for k, _ in STANDARD_META_FIELDS)
    return fields


def build_custom_csv_row(record: dict, doc_type: str) -> dict:
    """Build CSV row dict for custom type. Empty dict if no payload."""
    spec = _get_custom_spec(doc_type)
    doc = _get_custom_payload(record, doc_type)
    if not doc:
        return {}

    validation = record.get("validation") or {}
    llm = record.get("llm") or {}
    doc_id = record.get("doc_id", "")

    row: dict = {}
    for f in spec.fields:
        if f.type == "list":
            lines = doc.get(f.name) or []
            row[f"{f.name}_count"] = len(lines)
            row[f"{f.name}_json"] = json.dumps(
                lines, ensure_ascii=False, separators=(",", ":"), default=str,
            )
        else:
            val = doc.get(f.name)
            if f.type == "date" and val:
                # ISO date string
                if hasattr(val, "isoformat"):
                    val = val.isoformat()
                else:
                    val = str(val)
            elif f.type == "decimal" and val is not None:
                val = str(val)
            row[f.name] = val

    row["doc_id"] = doc_id
    row["source_file"] = basename(record.get("source_path"))
    row["processed_at"] = record.get("extracted_at", "")
    row["confidence"] = validation.get("confidence", "")
    row["needs_review"] = "true" if validation.get("needs_review") else "false"
    row["warnings"] = join_warnings(validation.get("warnings"))
    row["model"] = llm.get("model", "")
    row["prompt_version"] = llm.get("prompt_version", "")

    return row
