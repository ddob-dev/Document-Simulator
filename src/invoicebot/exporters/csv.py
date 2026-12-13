"""CSV export: single flat file with UTF-8-BOM, semicolon delimiter."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Iterable

from loguru import logger

# Column order
CSV_FIELDS: list[str] = [
    "doc_id",
    "source_file",
    "processed_at",
    "invoice_number",
    "invoice_date",
    "due_date",
    "vendor_name",
    "vendor_vat_id",
    "vendor_address",
    "vendor_iban",
    "customer_name",
    "customer_vat_id",
    "amount_net",
    "amount_vat",
    "amount_gross",
    "vat_rate",
    "currency",
    "lines_count",
    "lines_json",
    "confidence",
    "needs_review",
    "warnings",
    "model",
    "prompt_version",
]


# ---------------------------------------------------------------- helpers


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


def _row_from_record(record: dict) -> dict:
    invoice = record.get("invoice", {}) or {}
    validation = record.get("validation", {}) or {}
    llm = record.get("llm", {}) or {}

    lines = invoice.get("lines") or []
    # Serialize lines as compact JSON so they fit in one cell
    lines_json = json.dumps(lines, ensure_ascii=False, separators=(",", ":"))

    return {
        "doc_id":         record.get("doc_id", ""),
        "source_file":    _basename(record.get("source_path")),
        "processed_at":   record.get("extracted_at", ""),
        "invoice_number": invoice.get("invoice_number", ""),
        "invoice_date":   invoice.get("invoice_date", ""),
        "due_date":       invoice.get("due_date", "") or "",
        "vendor_name":    invoice.get("vendor_name", ""),
        "vendor_vat_id":  invoice.get("vendor_vat_id", "") or "",
        "vendor_address": invoice.get("vendor_address", "") or "",
        "vendor_iban":    invoice.get("vendor_iban", "") or "",
        "customer_name":  invoice.get("customer_name", "") or "",
        "customer_vat_id": invoice.get("customer_vat_id", "") or "",
        "amount_net":     invoice.get("amount_net", ""),
        "amount_vat":     invoice.get("amount_vat", ""),
        "amount_gross":   invoice.get("amount_gross", ""),
        "vat_rate":       invoice.get("vat_rate", "") if invoice.get("vat_rate") is not None else "",
        "currency":       invoice.get("currency", "EUR"),
        "lines_count":    len(lines),
        "lines_json":     lines_json,
        "confidence":     validation.get("confidence", ""),
        "needs_review":   "true" if validation.get("needs_review") else "false",
        "warnings":       _join_warnings(validation.get("warnings")),
        "model":          llm.get("model", ""),
        "prompt_version": llm.get("prompt_version", ""),
    }


# ---------------------------------------------------------------- public API


def export_to_csv(
    records: Iterable[dict],
    output_path: Path,
    *,
    delimiter: str = ";",
    encoding: str = "utf-8-sig",
) -> Path:
    """Write records to a single flat CSV file.

    Args:
        records: Iterable of raw record dicts (each must contain ``invoice``).
        output_path: Destination ``.csv`` path.
        delimiter: Field delimiter (``;`` for Slovene Excel).
        encoding: File encoding (``utf-8-sig`` writes BOM for Windows Excel).

    Returns:
        The output path.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    written = 0
    with output_path.open("w", encoding=encoding, newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS, delimiter=delimiter)
        writer.writeheader()
        for record in records:
            if not isinstance(record.get("invoice"), dict):
                continue
            writer.writerow(_row_from_record(record))
            written += 1

    logger.info("CSV exported: {} ({} rows)", output_path, written)
    return output_path