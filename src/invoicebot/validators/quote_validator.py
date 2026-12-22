"""Business-rule validation for extracted quotes."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Iterable

from invoicebot.models import Quote
from invoicebot.validators.invoice_validator import (
    DEFAULT_AMOUNT_TOLERANCE,
    DEFAULT_REVIEW_THRESHOLD,
    DEFAULT_VAT_ID_PATTERN,
    DEFAULT_VAT_RATES,
    PENALTY_AMOUNT_MISMATCH,
    PENALTY_CRITICAL_MISSING,
    PENALTY_LINES_MISMATCH,
    PENALTY_VAT_ID_FORMAT,
    PENALTY_VAT_RATE,
    ValidationResult,
)

# Quote-specific penalty
PENALTY_VALID_UNTIL_ORDER = 0.10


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


def validate_quote(
    quote: Quote,
    *,
    amount_tolerance: Decimal = DEFAULT_AMOUNT_TOLERANCE,
    allowed_vat_rates: Iterable[float] = DEFAULT_VAT_RATES,
    vat_id_pattern: str = DEFAULT_VAT_ID_PATTERN,
    review_threshold: float = DEFAULT_REVIEW_THRESHOLD,
) -> ValidationResult:
    """Apply business rules and compute a confidence score for a quote.

    Rules:
      - 4 critical fields: quote_number, vendor_name, customer_name, amount_gross
      - Amount sums: net + vat = gross, sum(lines) = net
      - Date ordering: quote_date <= valid_until
      - VAT ID format, VAT rate check

    Args:
        quote: Pydantic ``Quote`` (already structurally validated).
        amount_tolerance: Allowed absolute difference for amount sums.
        allowed_vat_rates: Recognised VAT rates.
        vat_id_pattern: Regex for a valid VAT ID.
        review_threshold: Confidence below this → needs manual review.

    Returns:
        ValidationResult with warnings, confidence, needs_review, and
        the list of critical fields that were empty.
    """
    warnings: list[str] = []
    critical_missing: list[str] = []
    penalty = 0.0

    allowed = tuple(float(r) for r in allowed_vat_rates)
    tol = _to_decimal(amount_tolerance) or DEFAULT_AMOUNT_TOLERANCE

    # ---------------------------------------------------------- 1. Critical fields
    if _is_blank(quote.quote_number):
        critical_missing.append("quote_number")
    if _is_blank(quote.vendor_name):
        critical_missing.append("vendor_name")
    if _is_blank(quote.customer_name):
        critical_missing.append("customer_name")

    net = _to_decimal(quote.amount_net)
    vat = _to_decimal(quote.amount_vat)
    gross = _to_decimal(quote.amount_gross)

    if gross is None or gross <= Decimal("0"):
        critical_missing.append("amount_gross")

    for field in critical_missing:
        warnings.append(f"Missing critical field: {field}")
        penalty += PENALTY_CRITICAL_MISSING

    # ---------------------------------------------------------- 2. Amount sums
    if net is not None and vat is not None and gross is not None:
        diff = abs((net + vat) - gross)
        if diff > tol:
            warnings.append(
                f"Sum net+vat ({net + vat}) does not match gross ({gross}); "
                f"difference {diff}"
            )
            penalty += PENALTY_AMOUNT_MISMATCH

    # ---------------------------------------------------------- 3. Line totals
    if quote.lines and net is not None:
        try:
            line_sum = sum(
                (_to_decimal(line.total) or Decimal("0")) for line in quote.lines
            )
        except Exception:
            line_sum = Decimal("0")

        if abs(line_sum - net) > tol:
            warnings.append(
                f"Sum of lines ({line_sum}) does not match net ({net}); "
                f"difference {abs(line_sum - net)}"
            )
            penalty += PENALTY_LINES_MISMATCH

    # ---------------------------------------------------------- 4. valid_until ordering
    if quote.valid_until is not None and quote.quote_date is not None:
        if quote.valid_until < quote.quote_date:
            warnings.append(
                f"Valid-until date ({quote.valid_until}) is before quote date "
                f"({quote.quote_date})"
            )
            penalty += PENALTY_VALID_UNTIL_ORDER

    # ---------------------------------------------------------- 5. VAT ID format
    if not _is_blank(quote.vendor_vat_id):
        if not re.match(vat_id_pattern, quote.vendor_vat_id.strip()):
            warnings.append(
                f"Vendor VAT ID does not match expected format: "
                f"{quote.vendor_vat_id}"
            )
            penalty += PENALTY_VAT_ID_FORMAT

    # ---------------------------------------------------------- 6. VAT rate
    if quote.vat_rate is not None:
        try:
            rate = float(quote.vat_rate)
        except (TypeError, ValueError):
            rate = None
        if rate is not None and rate not in allowed:
            warnings.append(
                f"VAT rate {rate} is not among expected values ({list(allowed)})"
            )
            penalty += PENALTY_VAT_RATE

    # ---------------------------------------------------------- Confidence
    confidence = max(0.0, min(1.0, 1.0 - penalty))
    needs_review = bool(critical_missing) or confidence < review_threshold

    return ValidationResult(
        confidence=round(confidence, 3),
        warnings=warnings,
        needs_review=needs_review,
        critical_missing=critical_missing,
    )