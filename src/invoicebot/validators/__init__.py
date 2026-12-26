"""Document validation rules (all 8 doc types)."""

from .contract_validator import validate_contract
from .credit_note_validator import validate_credit_note
from .delivery_note_validator import validate_delivery_note
from .invoice_validator import ValidationResult, validate_invoice
from .proforma_invoice_validator import validate_proforma_invoice
from .purchase_order_validator import validate_purchase_order
from .quote_validator import validate_quote
from .receipt_validator import validate_receipt

__all__ = [
    "validate_invoice",
    "validate_contract",
    "validate_quote",
    "validate_receipt",
    "validate_credit_note",
    "validate_purchase_order",
    "validate_delivery_note",
    "validate_proforma_invoice",
    "ValidationResult",
]
