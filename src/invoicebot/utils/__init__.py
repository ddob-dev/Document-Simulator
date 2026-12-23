"""Utility helpers."""

from .comparison import (
    CONTRACT_CRITICAL_FIELDS,
    CREDIT_NOTE_CRITICAL_FIELDS,
    CRITICAL_FIELDS,
    QUOTE_CRITICAL_FIELDS,
    RECEIPT_CRITICAL_FIELDS,
    aggregate_accuracy,
    compare_contract,
    compare_credit_note,
    compare_invoice,
    compare_quote,
    compare_receipt,
    contract_critical_accuracy,
    credit_note_critical_accuracy,
    critical_accuracy,
    overall_accuracy,
    quote_critical_accuracy,
    receipt_critical_accuracy,
)
from .files import ensure_dir, move_file
from .hashing import doc_id_from_path, sha256_file
from .text_clean import normalize_whitespace

__all__ = [
    # files
    "ensure_dir",
    "move_file",
    # hashing
    "doc_id_from_path",
    "sha256_file",
    # text
    "normalize_whitespace",
    # comparison (invoice)
    "compare_invoice",
    "critical_accuracy",
    "CRITICAL_FIELDS",
    # comparison (contract)
    "compare_contract",
    "contract_critical_accuracy",
    "CONTRACT_CRITICAL_FIELDS",
    # comparison (quote)
    "compare_quote",
    "quote_critical_accuracy",
    "QUOTE_CRITICAL_FIELDS",
    # comparison (receipt)
    "compare_receipt",
    "receipt_critical_accuracy",
    "RECEIPT_CRITICAL_FIELDS",
    # comparison (credit note)
    "compare_credit_note",
    "credit_note_critical_accuracy",
    "CREDIT_NOTE_CRITICAL_FIELDS",
    # aggregation
    "aggregate_accuracy",
    "overall_accuracy",
]
