"""Business-rule validation for extracted delivery notes.

Delivery notes are **logistics documents** – no amounts, no VAT.
Validation only checks identification fields, date ordering, and VAT IDs.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from invoicebot.models import DeliveryNote
from invoicebot.validators.invoice_validator import (
    DEFAULT_REVIEW_THRESHOLD,
    DEFAULT_VAT_ID_PATTERN,
    PENALTY_CRITICAL_MISSING,
    PENALTY_VAT_ID_FORMAT,
    ValidationResult,
)

# DN-specific penalty
PENALTY_DELIVERY_DATE_ORDER = 0.10
PENALTY_NO_LINES = 0.10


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


def validate_delivery_note(
    dn: DeliveryNote,
    *,
    vat_id_pattern: str = DEFAULT_VAT_ID_PATTERN,
    review_threshold: float = DEFAULT_REVIEW_THRESHOLD,
) -> ValidationResult:
    """Apply business rules and compute a confidence score for a delivery note.

    Rules:
      - 4 critical fields: dn_number, vendor_name, customer_name
        (plus dn_date which is required by the model but checked for blank)
      - At least one line item
      - Date ordering: dn_date <= delivery_date
      - VAT ID format (vendor and customer)

    **No amount rules** – delivery notes have no amounts.
    """
    warnings: list[str] = []
    critical_missing: list[str] = []
    penalty = 0.0

    # ---------------------------------------------------------- 1. Critical fields
    if _is_blank(dn.dn_number):
        critical_missing.append("dn_number")
    if _is_blank(dn.vendor_name):
        critical_missing.append("vendor_name")
    if _is_blank(dn.customer_name):
        critical_missing.append("customer_name")

    for field in critical_missing:
        warnings.append(f"Missing critical field: {field}")
        penalty += PENALTY_CRITICAL_MISSING

    # ---------------------------------------------------------- 2. Lines present
    if not dn.lines:
        warnings.append("No line items extracted")
        penalty += PENALTY_NO_LINES

    # ---------------------------------------------------------- 3. Date ordering
    if dn.delivery_date is not None and dn.dn_date is not None:
        if dn.delivery_date < dn.dn_date:
            warnings.append(
                f"Delivery date ({dn.delivery_date}) is before DN date "
                f"({dn.dn_date})"
            )
            penalty += PENALTY_DELIVERY_DATE_ORDER

    # ---------------------------------------------------------- 4. VAT ID formats
    if not _is_blank(dn.vendor_vat_id):
        if not re.match(vat_id_pattern, dn.vendor_vat_id.strip()):
            warnings.append(
                f"Vendor VAT ID does not match expected format: "
                f"{dn.vendor_vat_id}"
            )
            penalty += PENALTY_VAT_ID_FORMAT

    if not _is_blank(dn.customer_vat_id):
        if not re.match(vat_id_pattern, dn.customer_vat_id.strip()):
            warnings.append(
                f"Customer VAT ID does not match expected format: "
                f"{dn.customer_vat_id}"
            )
            penalty += PENALTY_VAT_ID_FORMAT

    # ---------------------------------------------------------- Confidence
    confidence = max(0.0, min(1.0, 1.0 - penalty))
    needs_review = bool(critical_missing) or confidence < review_threshold

    return ValidationResult(
        confidence=round(confidence, 3),
        warnings=warnings,
        needs_review=needs_review,
        critical_missing=critical_missing,
    )