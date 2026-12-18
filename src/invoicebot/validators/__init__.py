"""Document validation rules (invoices and contracts)."""

from .contract_validator import validate_contract
from .invoice_validator import ValidationResult, validate_invoice

__all__ = ["validate_invoice", "validate_contract", "ValidationResult"]
