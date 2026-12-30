"""Document validation rules (built-in + custom, v1.5)."""

from .contract_validator import validate_contract
from .credit_note_validator import validate_credit_note
from .custom_validator import validate_custom
from .delivery_note_validator import validate_delivery_note
from .invoice_validator import ValidationResult, validate_invoice
from .proforma_invoice_validator import validate_proforma_invoice
from .purchase_order_validator import validate_purchase_order
from .quote_validator import validate_quote
from .receipt_validator import validate_receipt

__all__ = [
    # Built-in validators (8)
    "validate_invoice",
    "validate_contract",
    "validate_quote",
    "validate_receipt",
    "validate_credit_note",
    "validate_purchase_order",
    "validate_delivery_note",
    "validate_proforma_invoice",
    # Custom type validator (v1.5)
    "validate_custom",
    # Shared result type
    "ValidationResult",
]
