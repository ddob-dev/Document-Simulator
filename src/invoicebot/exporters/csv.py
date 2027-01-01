"""CSV export: single flat file per doc_type (v1.3 – 5 types)."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Iterable

from loguru import logger

from ._common import basename, join_warnings

# ---------------------------------------------------------------- invoice CSV

CSV_FIELDS: list[str] = [
    "doc_id", "source_file", "processed_at",
    "invoice_number", "invoice_date", "due_date",
    "vendor_name", "vendor_vat_id", "vendor_address", "vendor_iban",
    "customer_name", "customer_vat_id",
    "amount_net", "amount_vat", "amount_gross", "vat_rate",
    "currency", "lines_count", "lines_json",
    "confidence", "needs_review", "warnings", "model", "prompt_version",
]

# ---------------------------------------------------------------- contract CSV

CONTRACT_CSV_FIELDS: list[str] = [
    "doc_id", "source_file", "processed_at",
    "contract_number", "contract_date", "effective_date", "end_date",
    "party_a_name", "party_a_vat_id", "party_a_address",
    "party_b_name", "party_b_vat_id", "party_b_address",
    "contract_value", "currency", "payment_terms", "contract_type",
    "obligations_count", "obligations_json", "termination_terms",
    "confidence", "needs_review", "warnings", "model", "prompt_version",
]

# ---------------------------------------------------------------- quote CSV

QUOTE_CSV_FIELDS: list[str] = [
    "doc_id", "source_file", "processed_at",
    "quote_number", "quote_date", "valid_until",
    "vendor_name", "vendor_vat_id", "vendor_address",
    "customer_name", "customer_vat_id", "customer_address",
    "amount_net", "amount_vat", "amount_gross", "vat_rate",
    "currency", "lines_count", "lines_json", "terms",
    "confidence", "needs_review", "warnings", "model", "prompt_version",
]

# ---------------------------------------------------------------- receipt CSV (no lines)

RECEIPT_CSV_FIELDS: list[str] = [
    "doc_id", "source_file", "processed_at",
    "receipt_number", "receipt_date",
    "payer_name", "payee_name", "payee_vat_id",
    "amount", "currency", "payment_method", "reference",
    "confidence", "needs_review", "warnings", "model", "prompt_version",
]

# ---------------------------------------------------------------- credit note CSV

CREDIT_NOTE_CSV_FIELDS: list[str] = [
    "doc_id", "source_file", "processed_at",
    "credit_number", "credit_date",
    "vendor_name", "vendor_vat_id", "vendor_address",
    "customer_name", "customer_vat_id", "customer_address",
    "amount_net", "amount_vat", "amount_gross", "vat_rate",
    "currency", "original_invoice_number", "reason",
    "lines_count", "lines_json",
    "confidence", "needs_review", "warnings", "model", "prompt_version",
]

# ---------------------------------------------------------------- purchase order CSV

PURCHASE_ORDER_CSV_FIELDS: list[str] = [
    "doc_id", "source_file", "processed_at",
    "po_number", "po_date", "delivery_date",
    "supplier_name", "supplier_vat_id", "supplier_address",
    "buyer_name", "buyer_vat_id", "buyer_address",
    "amount_net", "amount_vat", "amount_gross", "vat_rate",
    "currency", "lines_count", "lines_json", "terms", "reference",
    "confidence", "needs_review", "warnings", "model", "prompt_version",
]

# ---------------------------------------------------------------- delivery note CSV

DELIVERY_NOTE_CSV_FIELDS: list[str] = [
    "doc_id", "source_file", "processed_at",
    "dn_number", "dn_date", "delivery_date",
    "vendor_name", "vendor_vat_id", "vendor_address",
    "customer_name", "customer_vat_id", "customer_address",
    "reference", "lines_count", "lines_json", "notes",
    "confidence", "needs_review", "warnings", "model", "prompt_version",
]

# ---------------------------------------------------------------- proforma invoice CSV

PROFORMA_INVOICE_CSV_FIELDS: list[str] = [
    "doc_id", "source_file", "processed_at",
    "proforma_number", "proforma_date", "valid_until",
    "vendor_name", "vendor_vat_id", "vendor_address", "vendor_iban",
    "customer_name", "customer_vat_id", "customer_address",
    "amount_net", "amount_vat", "amount_gross", "vat_rate",
    "currency", "lines_count", "lines_json",
    "reference", "payment_purpose", "notes",
    "confidence", "needs_review", "warnings", "model", "prompt_version",
]


# ---------------------------------------------------------------- row builders


def _common_meta(record: dict) -> dict:
    """Common metadata fields for all CSV row types."""
    validation = record.get("validation", {}) or {}
    llm = record.get("llm", {}) or {}
    return {
        "doc_id": record.get("doc_id", ""),
        "source_file": basename(record.get("source_path")),
        "processed_at": record.get("extracted_at", ""),
        "confidence": validation.get("confidence", ""),
        "needs_review": "true" if validation.get("needs_review") else "false",
        "warnings": join_warnings(validation.get("warnings")),
        "model": llm.get("model", ""),
        "prompt_version": llm.get("prompt_version", ""),
    }


def _invoice_row(record: dict) -> dict:
    inv = record.get("invoice", {}) or {}
    lines = inv.get("lines") or []
    row = _common_meta(record)
    row.update({
        "invoice_number": inv.get("invoice_number", ""),
        "invoice_date":   inv.get("invoice_date", ""),
        "due_date":       inv.get("due_date", "") or "",
        "vendor_name":    inv.get("vendor_name", ""),
        "vendor_vat_id":  inv.get("vendor_vat_id", "") or "",
        "vendor_address": inv.get("vendor_address", "") or "",
        "vendor_iban":    inv.get("vendor_iban", "") or "",
        "customer_name":  inv.get("customer_name", "") or "",
        "customer_vat_id": inv.get("customer_vat_id", "") or "",
        "amount_net":     inv.get("amount_net", ""),
        "amount_vat":     inv.get("amount_vat", ""),
        "amount_gross":   inv.get("amount_gross", ""),
        "vat_rate":       inv.get("vat_rate", "") if inv.get("vat_rate") is not None else "",
        "currency":       inv.get("currency", "EUR"),
        "lines_count":    len(lines),
        "lines_json":     json.dumps(lines, ensure_ascii=False, separators=(",", ":")),
    })
    return row


def _contract_row(record: dict) -> dict:
    c = record.get("contract", {}) or {}
    obligations = c.get("key_obligations") or []
    row = _common_meta(record)
    row.update({
        "contract_number":   c.get("contract_number", "") or "",
        "contract_date":     c.get("contract_date", "") or "",
        "effective_date":    c.get("effective_date", "") or "",
        "end_date":          c.get("end_date", "") or "",
        "party_a_name":      c.get("party_a_name", ""),
        "party_a_vat_id":    c.get("party_a_vat_id", "") or "",
        "party_a_address":   c.get("party_a_address", "") or "",
        "party_b_name":      c.get("party_b_name", ""),
        "party_b_vat_id":    c.get("party_b_vat_id", "") or "",
        "party_b_address":   c.get("party_b_address", "") or "",
        "contract_value":    c.get("contract_value", "") if c.get("contract_value") is not None else "",
        "currency":          c.get("currency", "EUR"),
        "payment_terms":     c.get("payment_terms", "") if c.get("payment_terms") is not None else "",
        "contract_type":     c.get("contract_type", "") or "",
        "obligations_count": len(obligations),
        "obligations_json":  json.dumps(obligations, ensure_ascii=False, separators=(",", ":")),
        "termination_terms": c.get("termination_terms", "") or "",
    })
    return row


def _quote_row(record: dict) -> dict:
    q = record.get("quote", {}) or {}
    lines = q.get("lines") or []
    row = _common_meta(record)
    row.update({
        "quote_number":     q.get("quote_number", ""),
        "quote_date":       q.get("quote_date", ""),
        "valid_until":      q.get("valid_until", "") or "",
        "vendor_name":      q.get("vendor_name", ""),
        "vendor_vat_id":    q.get("vendor_vat_id", "") or "",
        "vendor_address":   q.get("vendor_address", "") or "",
        "customer_name":    q.get("customer_name", ""),
        "customer_vat_id":  q.get("customer_vat_id", "") or "",
        "customer_address": q.get("customer_address", "") or "",
        "amount_net":       q.get("amount_net", ""),
        "amount_vat":       q.get("amount_vat", ""),
        "amount_gross":     q.get("amount_gross", ""),
        "vat_rate":         q.get("vat_rate", "") if q.get("vat_rate") is not None else "",
        "currency":         q.get("currency", "EUR"),
        "lines_count":      len(lines),
        "lines_json":       json.dumps(lines, ensure_ascii=False, separators=(",", ":")),
        "terms":            q.get("terms", "") or "",
    })
    return row


def _receipt_row(record: dict) -> dict:
    r = record.get("receipt", {}) or {}
    row = _common_meta(record)
    row.update({
        "receipt_number": r.get("receipt_number", ""),
        "receipt_date":   r.get("receipt_date", ""),
        "payer_name":     r.get("payer_name", ""),
        "payee_name":     r.get("payee_name", ""),
        "payee_vat_id":   r.get("payee_vat_id", "") or "",
        "amount":         r.get("amount", ""),
        "currency":       r.get("currency", "EUR"),
        "payment_method": r.get("payment_method", "") or "",
        "reference":      r.get("reference", "") or "",
    })
    return row


def _credit_note_row(record: dict) -> dict:
    cn = record.get("credit_note", {}) or {}
    lines = cn.get("lines") or []
    row = _common_meta(record)
    row.update({
        "credit_number":           cn.get("credit_number", ""),
        "credit_date":             cn.get("credit_date", ""),
        "vendor_name":             cn.get("vendor_name", ""),
        "vendor_vat_id":           cn.get("vendor_vat_id", "") or "",
        "vendor_address":          cn.get("vendor_address", "") or "",
        "customer_name":           cn.get("customer_name", ""),
        "customer_vat_id":         cn.get("customer_vat_id", "") or "",
        "customer_address":        cn.get("customer_address", "") or "",
        "amount_net":              cn.get("amount_net", ""),
        "amount_vat":              cn.get("amount_vat", ""),
        "amount_gross":            cn.get("amount_gross", ""),
        "vat_rate":                cn.get("vat_rate", "") if cn.get("vat_rate") is not None else "",
        "currency":                cn.get("currency", "EUR"),
        "original_invoice_number": cn.get("original_invoice_number", "") or "",
        "reason":                  cn.get("reason", "") or "",
        "lines_count":             len(lines),
        "lines_json":              json.dumps(lines, ensure_ascii=False, separators=(",", ":")),
    })
    return row



def _purchase_order_row(record: dict) -> dict:
    po = record.get("purchase_order", {}) or {}
    lines = po.get("lines") or []
    row = _common_meta(record)
    row.update({
        "po_number":        po.get("po_number", ""),
        "po_date":          po.get("po_date", ""),
        "delivery_date":    po.get("delivery_date", "") or "",
        "supplier_name":    po.get("supplier_name", ""),
        "supplier_vat_id":  po.get("supplier_vat_id", "") or "",
        "supplier_address": po.get("supplier_address", "") or "",
        "buyer_name":       po.get("buyer_name", ""),
        "buyer_vat_id":     po.get("buyer_vat_id", "") or "",
        "buyer_address":    po.get("buyer_address", "") or "",
        "amount_net":       po.get("amount_net", ""),
        "amount_vat":       po.get("amount_vat", ""),
        "amount_gross":     po.get("amount_gross", ""),
        "vat_rate":         po.get("vat_rate", "") if po.get("vat_rate") is not None else "",
        "currency":         po.get("currency", "EUR"),
        "lines_count":      len(lines),
        "lines_json":       json.dumps(lines, ensure_ascii=False, separators=(",", ":")),
        "terms":            po.get("terms", "") or "",
        "reference":        po.get("reference", "") or "",
    })
    return row


def _delivery_note_row(record: dict) -> dict:
    dn = record.get("delivery_note", {}) or {}
    lines = dn.get("lines") or []
    row = _common_meta(record)
    row.update({
        "dn_number":        dn.get("dn_number", ""),
        "dn_date":          dn.get("dn_date", ""),
        "delivery_date":    dn.get("delivery_date", "") or "",
        "vendor_name":      dn.get("vendor_name", ""),
        "vendor_vat_id":    dn.get("vendor_vat_id", "") or "",
        "vendor_address":   dn.get("vendor_address", "") or "",
        "customer_name":    dn.get("customer_name", ""),
        "customer_vat_id":  dn.get("customer_vat_id", "") or "",
        "customer_address": dn.get("customer_address", "") or "",
        "reference":        dn.get("reference", "") or "",
        "lines_count":      len(lines),
        "lines_json":       json.dumps(lines, ensure_ascii=False, separators=(",", ":")),
        "notes":            dn.get("notes", "") or "",
    })
    return row


def _proforma_invoice_row(record: dict) -> dict:
    pf = record.get("proforma_invoice", {}) or {}
    lines = pf.get("lines") or []
    row = _common_meta(record)
    row.update({
        "proforma_number":  pf.get("proforma_number", ""),
        "proforma_date":    pf.get("proforma_date", ""),
        "valid_until":      pf.get("valid_until", "") or "",
        "vendor_name":      pf.get("vendor_name", ""),
        "vendor_vat_id":    pf.get("vendor_vat_id", "") or "",
        "vendor_address":   pf.get("vendor_address", "") or "",
        "vendor_iban":      pf.get("vendor_iban", "") or "",
        "customer_name":    pf.get("customer_name", ""),
        "customer_vat_id":  pf.get("customer_vat_id", "") or "",
        "customer_address": pf.get("customer_address", "") or "",
        "amount_net":       pf.get("amount_net", ""),
        "amount_vat":       pf.get("amount_vat", ""),
        "amount_gross":     pf.get("amount_gross", ""),
        "vat_rate":         pf.get("vat_rate", "") if pf.get("vat_rate") is not None else "",
        "currency":         pf.get("currency", "EUR"),
        "lines_count":      len(lines),
        "lines_json":       json.dumps(lines, ensure_ascii=False, separators=(",", ":")),
        "reference":        pf.get("reference", "") or "",
        "payment_purpose":  pf.get("payment_purpose", "") or "",
        "notes":            pf.get("notes", "") or "",
    })
    return row

# ---------------------------------------------------------------- config

_CSV_CONFIG: dict[str, dict] = {
    "invoice":     {"fields": CSV_FIELDS,             "row_builder": _invoice_row,     "payload_key": "invoice"},
    "contract":    {"fields": CONTRACT_CSV_FIELDS,    "row_builder": _contract_row,    "payload_key": "contract"},
    "quote":       {"fields": QUOTE_CSV_FIELDS,       "row_builder": _quote_row,       "payload_key": "quote"},
    "receipt":     {"fields": RECEIPT_CSV_FIELDS,     "row_builder": _receipt_row,     "payload_key": "receipt"},
    "credit_note": {"fields": CREDIT_NOTE_CSV_FIELDS, "row_builder": _credit_note_row, "payload_key": "credit_note"},
    "purchase_order":   {"fields": PURCHASE_ORDER_CSV_FIELDS,   "row_builder": _purchase_order_row,   "payload_key": "purchase_order"},
    "delivery_note":    {"fields": DELIVERY_NOTE_CSV_FIELDS,    "row_builder": _delivery_note_row,    "payload_key": "delivery_note"},
    "proforma_invoice": {"fields": PROFORMA_INVOICE_CSV_FIELDS, "row_builder": _proforma_invoice_row, "payload_key": "proforma_invoice"},
}

_VALID_DOC_TYPES = tuple(_CSV_CONFIG.keys())


# ---------------------------------------------------------------- public API


def export_to_csv(
    records: Iterable[dict],
    output_path: Path,
    *,
    delimiter: str = ";",
    encoding: str = "utf-8-sig",
    doc_type: str = "invoice",
) -> Path:
    """Write records to a single flat CSV file.

    Supports built-in types (config-driven) and custom types (registry-driven).
    """
    if doc_type in _CSV_CONFIG:
        return _export_builtin_csv(
            records, output_path, doc_type, delimiter, encoding,
        )
    return _export_custom_csv(
        records, output_path, doc_type, delimiter, encoding,
    )


def _export_builtin_csv(
    records: Iterable[dict],
    output_path: Path,
    doc_type: str,
    delimiter: str,
    encoding: str,
) -> Path:
    """Export a built-in type (config-driven)."""
    cfg = _CSV_CONFIG[doc_type]
    fields = cfg["fields"]
    row_builder = cfg["row_builder"]
    payload_key = cfg["payload_key"]

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    written = 0
    with output_path.open("w", encoding=encoding, newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, delimiter=delimiter)
        writer.writeheader()
        for record in records:
            if not isinstance(record.get(payload_key), dict):
                continue
            writer.writerow(row_builder(record))
            written += 1

    logger.info(
        "CSV exported ({}): {} ({} rows)", doc_type, output_path, written
    )
    return output_path



# ---------------------------------------------------------------- custom types (v1.5)


def _export_custom_csv(
    records: Iterable[dict],
    output_path: Path,
    doc_type: str,
    delimiter: str,
    encoding: str,
) -> Path:
    """Export a custom type (registry-driven)."""
    from ._common import (
        _get_custom_spec,
        build_custom_csv_row,
        get_custom_csv_fields,
    )

    # Validate custom type
    _get_custom_spec(doc_type)

    fields = get_custom_csv_fields(doc_type)

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    written = 0
    with output_path.open("w", encoding=encoding, newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, delimiter=delimiter)
        writer.writeheader()
        for record in records:
            row = build_custom_csv_row(record, doc_type)
            if not row:
                continue
            writer.writerow(row)
            written += 1

    logger.info(
        "CSV exported ({}): {} ({} rows)", doc_type, output_path, written,
    )
    return output_path
