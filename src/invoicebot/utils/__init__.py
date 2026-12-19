"""Utility helpers."""

from .comparison import (
    CONTRACT_CRITICAL_FIELDS,
    CRITICAL_FIELDS,
    aggregate_accuracy,
    compare_contract,
    compare_invoice,
    contract_critical_accuracy,
    critical_accuracy,
    overall_accuracy,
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
    "aggregate_accuracy",
    "overall_accuracy",
    "critical_accuracy",
    "CRITICAL_FIELDS",
    # comparison (contract)
    "compare_contract",
    "contract_critical_accuracy",
    "CONTRACT_CRITICAL_FIELDS",
]
