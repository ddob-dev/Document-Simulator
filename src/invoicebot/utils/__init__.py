"""Utility helpers."""

from .comparison import (
    CONTRACT_CRITICAL_FIELDS,
    CREDIT_NOTE_CRITICAL_FIELDS,
    CRITICAL_FIELDS,
    DN_CRITICAL_FIELDS,
    PF_CRITICAL_FIELDS,
    PO_CRITICAL_FIELDS,
    QUOTE_CRITICAL_FIELDS,
    RECEIPT_CRITICAL_FIELDS,
    aggregate_accuracy,
    compare_contract,
    compare_credit_note,
    compare_custom,
    compare_delivery_note,
    compare_invoice,
    compare_proforma_invoice,
    compare_purchase_order,
    compare_quote,
    compare_receipt,
    contract_critical_accuracy,
    credit_note_critical_accuracy,
    critical_accuracy,
    custom_critical_accuracy,
    delivery_note_critical_accuracy,
    overall_accuracy,
    proforma_invoice_critical_accuracy,
    purchase_order_critical_accuracy,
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
    # comparison (all 8 built-in types)
    "compare_invoice", "critical_accuracy", "CRITICAL_FIELDS",
    "compare_contract", "contract_critical_accuracy", "CONTRACT_CRITICAL_FIELDS",
    "compare_quote", "quote_critical_accuracy", "QUOTE_CRITICAL_FIELDS",
    "compare_receipt", "receipt_critical_accuracy", "RECEIPT_CRITICAL_FIELDS",
    "compare_credit_note", "credit_note_critical_accuracy", "CREDIT_NOTE_CRITICAL_FIELDS",
    "compare_purchase_order", "purchase_order_critical_accuracy", "PO_CRITICAL_FIELDS",
    "compare_delivery_note", "delivery_note_critical_accuracy", "DN_CRITICAL_FIELDS",
    "compare_proforma_invoice", "proforma_invoice_critical_accuracy", "PF_CRITICAL_FIELDS",
    # comparison (custom types, v1.5)
    "compare_custom",
    "custom_critical_accuracy",
    # aggregation
    "aggregate_accuracy",
    "overall_accuracy",
]
