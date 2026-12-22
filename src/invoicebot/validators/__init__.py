"""Document validation rules (all 5 doc types)."""

from .contract_validator import validate_contract
from .credit_note_validator import validate_credit_note
from .invoice_validator import ValidationResult, validate_invoice
from .quote_validator import validate_quote
from .receipt_validator import validate_receipt

__all__ = [
    "validate_invoice",
    "validate_contract",
    "validate_quote",
    "validate_receipt",
    "validate_credit_note",
    "ValidationResult",
]
