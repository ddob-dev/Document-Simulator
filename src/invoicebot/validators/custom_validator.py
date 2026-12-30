"""Declarative validator for custom document types (v1.5)."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any

from invoicebot.models.registry import DocumentTypeSpec
from invoicebot.validators.invoice_validator import (
    DEFAULT_AMOUNT_TOLERANCE,
    DEFAULT_REVIEW_THRESHOLD,
    DEFAULT_VAT_ID_PATTERN,
    PENALTY_AMOUNT_MISMATCH,
    PENALTY_CRITICAL_MISSING,
    PENALTY_LINES_MISMATCH,
    PENALTY_VAT_ID_FORMAT,
    ValidationResult,
)

# Rule-specific penalties
PENALTY_DATE_ORDER = 0.10
PENALTY_DATE_GAP = 0.10
PENALTY_NON_NEGATIVE = 0.20
PENALTY_VALUE_IN = 0.05
PENALTY_UNKNOWN_RULE = 0.10


# ---------------------------------------------------------------- helpers


def _to_decimal(value: Any) -> Decimal | None:
    """Coerce a value to Decimal. Returns None for None/empty/invalid."""
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None


def _is_blank(value: Any) -> bool:
    """True if value is None, empty string, or whitespace-only."""
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    return False


# ---------------------------------------------------------------- public API


def validate_custom(
    document,  # dynamically-generated Pydantic model instance
    spec: DocumentTypeSpec,
    *,
    amount_tolerance: Decimal = DEFAULT_AMOUNT_TOLERANCE,
    vat_id_pattern: str = DEFAULT_VAT_ID_PATTERN,
    review_threshold: float = DEFAULT_REVIEW_THRESHOLD,
) -> ValidationResult:
    """Validate a custom-type document using declarative rules from spec.

    Args:
        document: Pydantic model instance (from models/dynamic.py).
        spec: DocumentTypeSpec from registry (has critical_fields + rules).
        amount_tolerance: Tolerance for amount_sum / line_sum checks.
        vat_id_pattern: Regex for vat_id_format rule.
        review_threshold: Confidence below this → needs_review.

    Returns:
        ValidationResult (same type as built-in validators).
    """
    warnings: list[str] = []
    critical_missing: list[str] = []
    penalty = 0.0

    tol = _to_decimal(amount_tolerance) or DEFAULT_AMOUNT_TOLERANCE

    # ---------------------------------------------------------- 1. Critical fields
    for field in spec.critical_fields:
        if not hasattr(document, field):
            critical_missing.append(field)
            continue
        value = getattr(document, field, None)
        if _is_blank(value):
            critical_missing.append(field)

    for field in critical_missing:
        warnings.append(f"Missing critical field: {field}")
        penalty += PENALTY_CRITICAL_MISSING

    # ---------------------------------------------------------- 2. Rules from YAML
    for rule in spec.rules:
        rule_type = rule.get("type", "<unknown>")
        try:
            if rule_type == "amount_sum":
                penalty += _check_amount_sum(document, rule, tol, warnings)
            elif rule_type == "line_sum":
                penalty += _check_line_sum(document, rule, tol, warnings)
            elif rule_type == "date_order":
                penalty += _check_date_order(document, rule, warnings)
            elif rule_type == "date_gap_max":
                penalty += _check_date_gap(document, rule, warnings)
            elif rule_type == "non_negative":
                penalty += _check_non_negative(document, rule, warnings)
            elif rule_type == "value_in":
                penalty += _check_value_in(document, rule, warnings)
            elif rule_type == "vat_id_format":
                penalty += _check_vat_id_format(
                    document, rule, vat_id_pattern, warnings,
                )
            else:
                warnings.append(f"Unknown rule type: {rule_type!r}")
                penalty += PENALTY_UNKNOWN_RULE
        except Exception as exc:
            warnings.append(
                f"Rule {rule_type!r} failed: {type(exc).__name__}: {exc}"
            )

    # ---------------------------------------------------------- 3. Confidence
    confidence = max(0.0, min(1.0, 1.0 - penalty))
    needs_review = bool(critical_missing) or confidence < review_threshold

    return ValidationResult(
        confidence=round(confidence, 3),
        warnings=warnings,
        needs_review=needs_review,
        critical_missing=critical_missing,
    )


# ---------------------------------------------------------------- rule checkers


def _check_amount_sum(
    doc, rule: dict, tol: Decimal, warnings: list[str],
) -> float:
    """Check field1 + field2 == field3 (± tol)."""
    f1 = _to_decimal(getattr(doc, rule["field1"], None))
    f2 = _to_decimal(getattr(doc, rule["field2"], None))
    f3 = _to_decimal(getattr(doc, rule["field3"], None))
    if f1 is None or f2 is None or f3 is None:
        return 0.0
    if abs((f1 + f2) - f3) > tol:
        warnings.append(
            f"{rule['field1']} + {rule['field2']} = {f1 + f2} does not match "
            f"{rule['field3']} ({f3}); difference {abs((f1 + f2) - f3)}"
        )
        return PENALTY_AMOUNT_MISMATCH
    return 0.0


def _check_line_sum(
    doc, rule: dict, tol: Decimal, warnings: list[str],
) -> float:
    """Check sum(lines.<amount_field>) == target_field (± tol)."""
    lines = getattr(doc, rule["lines_field"], None) or []
    target = _to_decimal(getattr(doc, rule["target_field"], None))
    if target is None:
        return 0.0
    amount_attr = rule["lines_amount_field"]
    try:
        line_sum = sum(
            (_to_decimal(getattr(line, amount_attr, None)) or Decimal("0"))
            for line in lines
        )
    except Exception:
        line_sum = Decimal("0")

    if abs(line_sum - target) > tol:
        warnings.append(
            f"Sum of {rule['lines_field']}.{amount_attr} ({line_sum}) does "
            f"not match {rule['target_field']} ({target}); "
            f"difference {abs(line_sum - target)}"
        )
        return PENALTY_LINES_MISMATCH
    return 0.0


def _check_date_order(doc, rule: dict, warnings: list[str]) -> float:
    """Check earlier <= later."""
    earlier = getattr(doc, rule["earlier"], None)
    later = getattr(doc, rule["later"], None)
    if earlier is None or later is None:
        return 0.0
    if later < earlier:
        warnings.append(
            f"{rule['later']} ({later}) is before {rule['earlier']} ({earlier})"
        )
        return PENALTY_DATE_ORDER
    return 0.0


def _check_date_gap(doc, rule: dict, warnings: list[str]) -> float:
    """Check (later - earlier).days <= max_days."""
    earlier = getattr(doc, rule["earlier"], None)
    later = getattr(doc, rule["later"], None)
    if earlier is None or later is None:
        return 0.0
    max_days = rule.get("max_days", 30)
    gap = (later - earlier).days
    if gap > max_days:
        warnings.append(
            f"{rule['later']} is more than {max_days} days after "
            f"{rule['earlier']} (gap: {gap} days)"
        )
        return PENALTY_DATE_GAP
    return 0.0


def _check_non_negative(doc, rule: dict, warnings: list[str]) -> float:
    """Check each field in `fields` >= 0."""
    penalty = 0.0
    for field in rule.get("fields", []):
        val = _to_decimal(getattr(doc, field, None))
        if val is not None and val < 0:
            warnings.append(f"{field} is negative ({val})")
            penalty += PENALTY_NON_NEGATIVE
    return penalty


def _check_value_in(doc, rule: dict, warnings: list[str]) -> float:
    """Check field value is in `allowed` list."""
    val = getattr(doc, rule["field"], None)
    if val is None:
        return 0.0
    allowed = [str(a) for a in rule.get("allowed", [])]
    if str(val) not in allowed:
        warnings.append(
            f"{rule['field']} = {val!r} not in allowed values {allowed}"
        )
        return PENALTY_VALUE_IN
    return 0.0


def _check_vat_id_format(
    doc, rule: dict, pattern: str, warnings: list[str],
) -> float:
    """Check field matches VAT ID regex."""
    val = getattr(doc, rule["field"], None)
    if _is_blank(val):
        return 0.0
    if not re.match(pattern, str(val).strip()):
        warnings.append(
            f"{rule['field']} does not match expected format: {val!r}"
        )
        return PENALTY_VAT_ID_FORMAT
    return 0.0