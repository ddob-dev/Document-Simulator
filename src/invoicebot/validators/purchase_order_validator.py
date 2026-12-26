"""Business-rule validation for extracted purchase orders."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Iterable

from invoicebot.models import PurchaseOrder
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

# PO-specific penalty
PENALTY_DELIVERY_DATE_ORDER = 0.10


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


def validate_purchase_order(
    po: PurchaseOrder,
    *,
    amount_tolerance: Decimal = DEFAULT_AMOUNT_TOLERANCE,
    allowed_vat_rates: Iterable[float] = DEFAULT_VAT_RATES,
    vat_id_pattern: str = DEFAULT_VAT_ID_PATTERN,
    review_threshold: float = DEFAULT_REVIEW_THRESHOLD,
) -> ValidationResult:
    """Apply business rules and compute a confidence score for a PO.

    Rules:
      - 4 critical fields: po_number, supplier_name, buyer_name, amount_gross
      - Amount sums: net + vat = gross, sum(lines) = net
      - Date ordering: po_date <= delivery_date
      - VAT ID format (supplier and buyer)
      - VAT rate check
    """
    warnings: list[str] = []
    critical_missing: list[str] = []
    penalty = 0.0

    allowed = tuple(float(r) for r in allowed_vat_rates)
    tol = _to_decimal(amount_tolerance) or DEFAULT_AMOUNT_TOLERANCE

    # ---------------------------------------------------------- 1. Critical fields
    if _is_blank(po.po_number):
        critical_missing.append("po_number")
    if _is_blank(po.supplier_name):
        critical_missing.append("supplier_name")
    if _is_blank(po.buyer_name):
        critical_missing.append("buyer_name")

    net = _to_decimal(po.amount_net)
    vat = _to_decimal(po.amount_vat)
    gross = _to_decimal(po.amount_gross)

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
    if po.lines and net is not None:
        try:
            line_sum = sum(
                (_to_decimal(line.total) or Decimal("0")) for line in po.lines
            )
        except Exception:
            line_sum = Decimal("0")

        if abs(line_sum - net) > tol:
            warnings.append(
                f"Sum of lines ({line_sum}) does not match net ({net}); "
                f"difference {abs(line_sum - net)}"
            )
            penalty += PENALTY_LINES_MISMATCH

    # ---------------------------------------------------------- 4. delivery_date ordering
    if po.delivery_date is not None and po.po_date is not None:
        if po.delivery_date < po.po_date:
            warnings.append(
                f"Delivery date ({po.delivery_date}) is before PO date "
                f"({po.po_date})"
            )
            penalty += PENALTY_DELIVERY_DATE_ORDER

    # ---------------------------------------------------------- 5. VAT ID formats
    if not _is_blank(po.supplier_vat_id):
        if not re.match(vat_id_pattern, po.supplier_vat_id.strip()):
            warnings.append(
                f"Supplier VAT ID does not match expected format: "
                f"{po.supplier_vat_id}"
            )
            penalty += PENALTY_VAT_ID_FORMAT

    if not _is_blank(po.buyer_vat_id):
        if not re.match(vat_id_pattern, po.buyer_vat_id.strip()):
            warnings.append(
                f"Buyer VAT ID does not match expected format: "
                f"{po.buyer_vat_id}"
            )
            penalty += PENALTY_VAT_ID_FORMAT

    # ---------------------------------------------------------- 6. VAT rate
    if po.vat_rate is not None:
        try:
            rate = float(po.vat_rate)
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