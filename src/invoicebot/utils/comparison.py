"""Compare predicted invoices against ground truth for benchmark metrics."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

# Tolerances
AMOUNT_TOLERANCE = Decimal("0.01")

# Fields compared as exact strings
STRING_FIELDS: tuple[str, ...] = (
    "invoice_number",
    "invoice_date",
    "due_date",
    "vendor_name",
    "vendor_vat_id",
    "vendor_address",
    "vendor_iban",
    "customer_name",
    "customer_vat_id",
    "currency",
    "reference",
)

# Fields compared as numbers (Decimal with tolerance)
AMOUNT_FIELDS: tuple[str, ...] = (
    "amount_net",
    "amount_vat",
    "amount_gross",
    "vat_rate",
)

# Critical fields – used by benchmark to decide pass/fail
CRITICAL_FIELDS: tuple[str, ...] = (
    "invoice_number",
    "invoice_date",
    "vendor_name",
    "amount_gross",
)


# ---------------------------------------------------------------- helpers


def _to_decimal(value: Any) -> Decimal | None:
    """Coerce a value to Decimal. Returns None for empty/invalid."""
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None


def _amounts_equal(a: Any, b: Any, tol: Decimal = AMOUNT_TOLERANCE) -> bool:
    """Compare two numeric values with tolerance. Both None → True."""
    da, db = _to_decimal(a), _to_decimal(b)
    if da is None and db is None:
        return True
    if da is None or db is None:
        return False
    return abs(da - db) <= tol


def _strings_equal(a: Any, b: Any) -> bool:
    """Compare strings, treating None and '' as equal."""
    sa = "" if a is None else str(a).strip()
    sb = "" if b is None else str(b).strip()
    return sa == sb


# ---------------------------------------------------------------- public API


def compare_invoice(
    predicted: dict,
    expected: dict,
    *,
    amount_tolerance: Decimal = AMOUNT_TOLERANCE,
) -> dict[str, float]:
    """Compare one predicted invoice to its ground truth.

    Args:
        predicted: Predicted invoice dict (from ``Invoice.model_dump(mode="json")``).
        expected: Ground-truth invoice dict (from simulator).
        amount_tolerance: Absolute tolerance for numeric fields.

    Returns:
        Dictionary ``{field_name: accuracy}`` where accuracy is:
        - ``1.0`` (match) or ``0.0`` (no match) for scalar fields
        - partial fraction in ``[0.0, 1.0]`` for line-level aggregate fields
    """
    results: dict[str, float] = {}

    # --- scalar strings
    for field in STRING_FIELDS:
        results[field] = 1.0 if _strings_equal(predicted.get(field), expected.get(field)) else 0.0

    # --- scalar amounts
    for field in AMOUNT_FIELDS:
        results[field] = 1.0 if _amounts_equal(predicted.get(field), expected.get(field), amount_tolerance) else 0.0

    # --- lines count
    plines = predicted.get("lines") or []
    elines = expected.get("lines") or []
    results["lines_count"] = 1.0 if len(plines) == len(elines) else 0.0

    # --- line-level partial accuracy (against expected line count)
    if elines:
        n = len(elines)
        desc_matches = 0
        total_matches = 0
        for i in range(min(len(plines), n)):
            pl, el = plines[i], elines[i]
            if _strings_equal(pl.get("description"), el.get("description")):
                desc_matches += 1
            if _amounts_equal(pl.get("total"), el.get("total"), amount_tolerance):
                total_matches += 1
        results["line_description"] = desc_matches / n
        results["line_total"] = total_matches / n
    else:
        # Both empty → perfect
        results["line_description"] = 1.0
        results["line_total"] = 1.0

    return results


def aggregate_accuracy(
    per_record: list[dict[str, float]],
) -> dict[str, float]:
    """Aggregate per-record field accuracies into mean per field.

    Args:
        per_record: List of dicts returned by ``compare_invoice``.

    Returns:
        Dictionary ``{field_name: mean_accuracy}`` (0.0–1.0). Empty if no records.
    """
    if not per_record:
        return {}

    fields = per_record[0].keys()
    return {
        field: sum(r.get(field, 0.0) for r in per_record) / len(per_record)
        for field in fields
    }


def overall_accuracy(aggregated: dict[str, float]) -> float:
    """Mean of all per-field accuracies."""
    if not aggregated:
        return 0.0
    return sum(aggregated.values()) / len(aggregated)


def critical_accuracy(aggregated: dict[str, float]) -> dict[str, float]:
    """Subset of aggregated accuracies for critical fields."""
    return {f: aggregated.get(f, 0.0) for f in CRITICAL_FIELDS}