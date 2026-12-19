"""CSV export: single flat file per doc_type, UTF-8-BOM, semicolon delimiter."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Iterable

from loguru import logger

from ._common import basename, join_warnings

# ---------------------------------------------------------------- invoice CSV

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

# ---------------------------------------------------------------- contract CSV

CONTRACT_CSV_FIELDS: list[str] = [
    "doc_id",
    "source_file",
    "processed_at",
    "contract_number",
    "contract_date",
    "effective_date",
    "end_date",
    "party_a_name",
    "party_a_vat_id",
    "party_a_address",
    "party_b_name",
    "party_b_vat_id",
    "party_b_address",
    "contract_value",
    "currency",
    "payment_terms",
    "contract_type",
    "obligations_count",
    "obligations_json",
    "termination_terms",
    "confidence",
    "needs_review",
    "warnings",
    "model",
    "prompt_version",
]

_VALID_DOC_TYPES = ("invoice", "contract")


# ---------------------------------------------------------------- row builders


def _row_from_record(record: dict) -> dict:
    invoice = record.get("invoice", {}) or {}
    validation = record.get("validation", {}) or {}
    llm = record.get("llm", {}) or {}

    lines = invoice.get("lines") or []
    lines_json = json.dumps(lines, ensure_ascii=False, separators=(",", ":"))

    return {
        "doc_id":         record.get("doc_id", ""),
        "source_file":    basename(record.get("source_path")),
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
        "warnings":       join_warnings(validation.get("warnings")),
        "model":          llm.get("model", ""),
        "prompt_version": llm.get("prompt_version", ""),
    }


def _contract_row_from_record(record: dict) -> dict:
    contract = record.get("contract", {}) or {}
    validation = record.get("validation", {}) or {}
    llm = record.get("llm", {}) or {}

    obligations = contract.get("key_obligations") or []
    obligations_json = json.dumps(
        obligations, ensure_ascii=False, separators=(",", ":")
    )

    return {
        "doc_id":            record.get("doc_id", ""),
        "source_file":       basename(record.get("source_path")),
        "processed_at":      record.get("extracted_at", ""),
        "contract_number":   contract.get("contract_number", "") or "",
        "contract_date":     contract.get("contract_date", "") or "",
        "effective_date":    contract.get("effective_date", "") or "",
        "end_date":          contract.get("end_date", "") or "",
        "party_a_name":      contract.get("party_a_name", ""),
        "party_a_vat_id":    contract.get("party_a_vat_id", "") or "",
        "party_a_address":   contract.get("party_a_address", "") or "",
        "party_b_name":      contract.get("party_b_name", ""),
        "party_b_vat_id":    contract.get("party_b_vat_id", "") or "",
        "party_b_address":   contract.get("party_b_address", "") or "",
        "contract_value":    contract.get("contract_value", "") if contract.get("contract_value") is not None else "",
        "currency":          contract.get("currency", "EUR"),
        "payment_terms":     contract.get("payment_terms", "") if contract.get("payment_terms") is not None else "",
        "contract_type":     contract.get("contract_type", "") or "",
        "obligations_count": len(obligations),
        "obligations_json":  obligations_json,
        "termination_terms": contract.get("termination_terms", "") or "",
        "confidence":        validation.get("confidence", ""),
        "needs_review":      "true" if validation.get("needs_review") else "false",
        "warnings":          join_warnings(validation.get("warnings")),
        "model":             llm.get("model", ""),
        "prompt_version":    llm.get("prompt_version", ""),
    }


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

    Args:
        records: Iterable of raw record dicts.
        output_path: Destination ``.csv`` path.
        delimiter: Field delimiter (``;`` for Slovenian Excel).
        encoding: File encoding (``utf-8-sig`` writes BOM for Windows Excel).
        doc_type: "invoice" or "contract" – determines column set and
            which key to validate on each record.

    Returns:
        The output path.
    """
    if doc_type not in _VALID_DOC_TYPES:
        raise ValueError(
            f"Invalid doc_type: {doc_type!r}. Use invoice or contract."
        )

    fields = CSV_FIELDS if doc_type == "invoice" else CONTRACT_CSV_FIELDS
    row_builder = (
        _row_from_record if doc_type == "invoice" else _contract_row_from_record
    )
    key_check = "invoice" if doc_type == "invoice" else "contract"

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    written = 0
    with output_path.open("w", encoding=encoding, newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, delimiter=delimiter)
        writer.writeheader()
        for record in records:
            if not isinstance(record.get(key_check), dict):
                continue
            writer.writerow(row_builder(record))
            written += 1

    logger.info(
        "CSV exported ({}): {} ({} rows)", doc_type, output_path, written
    )
    return output_path
