"""Business-rule validation for extracted invoices."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Iterable

from pydantic import BaseModel, Field

from invoicebot.models import Invoice

# Defaults (aligned with ADD §5.7)
DEFAULT_AMOUNT_TOLERANCE = Decimal("0.01")
DEFAULT_VAT_RATES: tuple[float, ...] = (0.0, 5.0, 9.5, 22.0)
DEFAULT_VAT_ID_PATTERN = r"^[A-Z]{2}\d{8,12}$"
DEFAULT_REVIEW_THRESHOLD = 0.70

# Penalties (subtracted from 1.0)
PENALTY_CRITICAL_MISSING = 0.30
PENALTY_AMOUNT_MISMATCH = 0.20
PENALTY_LINES_MISMATCH = 0.20
PENALTY_DATE_ORDER = 0.10
PENALTY_VAT_ID_FORMAT = 0.10
PENALTY_VAT_RATE = 0.05


class ValidationResult(BaseModel):
    """Outcome of validating one invoice."""

    confidence: float = Field(ge=0.0, le=1.0)
    warnings: list[str] = Field(default_factory=list)
    needs_review: bool = False
    critical_missing: list[str] = Field(default_factory=list)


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


def validate_invoice(
    invoice: Invoice,
    *,
    amount_tolerance: Decimal = DEFAULT_AMOUNT_TOLERANCE,
    allowed_vat_rates: Iterable[float] = DEFAULT_VAT_RATES,
    vat_id_pattern: str = DEFAULT_VAT_ID_PATTERN,
    review_threshold: float = DEFAULT_REVIEW_THRESHOLD,
) -> ValidationResult:
    """Apply business rules and compute a confidence score.

    Args:
        invoice: Pydantic ``Invoice`` (already structurally validated).
        amount_tolerance: Allowed absolute difference for amount sums.
        allowed_vat_rates: Recognised VAT rates for the target country.
        vat_id_pattern: Regex for a valid VAT ID (prefix + digits).
        review_threshold: Confidence below this → needs manual review.

    Returns:
        ValidationResult with warnings, confidence, needs_review and
        the list of critical fields that were empty.
    """
    warnings: list[str] = []
    critical_missing: list[str] = []
    penalty = 0.0

    allowed = tuple(float(r) for r in allowed_vat_rates)
    tol = _to_decimal(amount_tolerance) or DEFAULT_AMOUNT_TOLERANCE

    # ---------------------------------------------------------- 1. Critical fields
    if _is_blank(invoice.invoice_number):
        critical_missing.append("invoice_number")
    if _is_blank(invoice.vendor_name):
        critical_missing.append("vendor_name")

    net = _to_decimal(invoice.amount_net)
    vat = _to_decimal(invoice.amount_vat)
    gross = _to_decimal(invoice.amount_gross)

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
    if invoice.lines and net is not None:
        try:
            line_sum = sum(
                (_to_decimal(line.total) or Decimal("0")) for line in invoice.lines
            )
        except Exception:
            line_sum = Decimal("0")

        if abs(line_sum - net) > tol:
            warnings.append(
                f"Sum of lines ({line_sum}) does not match net ({net}); "
                f"difference {abs(line_sum - net)}"
            )
            penalty += PENALTY_LINES_MISMATCH

    # ---------------------------------------------------------- 4. Date ordering
    if invoice.due_date is not None and invoice.invoice_date is not None:
        if invoice.due_date < invoice.invoice_date:
            warnings.append(
                f"Due date ({invoice.due_date}) is before invoice date "
                f"({invoice.invoice_date})"
            )
            penalty += PENALTY_DATE_ORDER

    # ---------------------------------------------------------- 5. VAT ID format
    if not _is_blank(invoice.vendor_vat_id):
        if not re.match(vat_id_pattern, invoice.vendor_vat_id.strip()):
            warnings.append(
                f"Vendor VAT ID does not match expected format: "
                f"{invoice.vendor_vat_id}"
            )
            penalty += PENALTY_VAT_ID_FORMAT

    # ---------------------------------------------------------- 6. VAT rate
    if invoice.vat_rate is not None:
        try:
            rate = float(invoice.vat_rate)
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