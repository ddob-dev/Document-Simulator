"""Business-rule validation for extracted receipts."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from invoicebot.models import Receipt
from invoicebot.validators.invoice_validator import (
    DEFAULT_REVIEW_THRESHOLD,
    DEFAULT_VAT_ID_PATTERN,
    PENALTY_CRITICAL_MISSING,
    PENALTY_VAT_ID_FORMAT,
    ValidationResult,
)

# Known payment methods (info-only penalty)
KNOWN_PAYMENT_METHODS: frozenset[str] = frozenset({
    "cash", "card", "bank_transfer", "cheque", "other",
})
PENALTY_PAYMENT_METHOD = 0.05


# ---------------------------------------------------------------- helpers


def _to_decimal(value) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None


def _is_blank(value: str | None) -> bool:
    return value is None or not str(value).strip()


# ---------------------------------------------------------------- public API


def validate_receipt(
    receipt: Receipt,
    *,
    vat_id_pattern: str = DEFAULT_VAT_ID_PATTERN,
    review_threshold: float = DEFAULT_REVIEW_THRESHOLD,
) -> ValidationResult:
    """Apply business rules and compute a confidence score for a receipt.

    Rules:
      - 5 critical fields: receipt_number (legally required!), payer_name,
        payee_name, amount
      - Amount must be positive
      - Payee VAT ID format (if present)
      - Payment method in known set (info-only)

    Args:
        receipt: Pydantic ``Receipt`` (already structurally validated).
        vat_id_pattern: Regex for a valid VAT ID.
        review_threshold: Confidence below this → needs manual review.

    Returns:
        ValidationResult with warnings, confidence, needs_review, and
        the list of critical fields that were empty.
    """
    warnings: list[str] = []
    critical_missing: list[str] = []
    penalty = 0.0

    # ---------------------------------------------------------- 1. Critical fields
    if _is_blank(receipt.receipt_number):
        critical_missing.append("receipt_number")
    if _is_blank(receipt.payer_name):
        critical_missing.append("payer_name")
    if _is_blank(receipt.payee_name):
        critical_missing.append("payee_name")

    amount = _to_decimal(receipt.amount)
    if amount is None or amount <= Decimal("0"):
        critical_missing.append("amount")

    for field in critical_missing:
        warnings.append(f"Missing critical field: {field}")
        penalty += PENALTY_CRITICAL_MISSING

    # ---------------------------------------------------------- 2. VAT ID format
    if not _is_blank(receipt.payee_vat_id):
        if not re.match(vat_id_pattern, receipt.payee_vat_id.strip()):
            warnings.append(
                f"Payee VAT ID does not match expected format: "
                f"{receipt.payee_vat_id}"
            )
            penalty += PENALTY_VAT_ID_FORMAT

    # ---------------------------------------------------------- 3. Payment method (info)
    if receipt.payment_method is not None:
        pm = receipt.payment_method.strip().lower()
        if pm and pm not in KNOWN_PAYMENT_METHODS:
            warnings.append(
                f"Payment method {receipt.payment_method!r} is not one of "
                f"the known methods {sorted(KNOWN_PAYMENT_METHODS)}"
            )
            penalty += PENALTY_PAYMENT_METHOD

    # ---------------------------------------------------------- Confidence
    confidence = max(0.0, min(1.0, 1.0 - penalty))
    needs_review = bool(critical_missing) or confidence < review_threshold

    return ValidationResult(
        confidence=round(confidence, 3),
        warnings=warnings,
        needs_review=needs_review,
        critical_missing=critical_missing,
    )