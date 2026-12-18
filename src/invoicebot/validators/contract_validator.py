"""Business-rule validation for extracted contracts."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Iterable

from pydantic import BaseModel, Field

from invoicebot.models import Contract
from invoicebot.validators.invoice_validator import ValidationResult

# Defaults
DEFAULT_VAT_ID_PATTERN = r"^[A-Z]{2}\d{8,12}$"
DEFAULT_REVIEW_THRESHOLD = 0.70
MAX_EFFECTIVE_GAP_DAYS = 30
PAYMENT_TERMS_MIN = 0
PAYMENT_TERMS_MAX = 365

# Penalties (subtracted from 1.0)
PENALTY_CRITICAL_MISSING = 0.30
PENALTY_DATE_ORDER = 0.20
PENALTY_EFFECTIVE_GAP = 0.10
PENALTY_NEGATIVE_VALUE = 0.20
PENALTY_PAYMENT_TERMS_RANGE = 0.05
PENALTY_VAT_ID_FORMAT = 0.10
PENALTY_NO_OBLIGATIONS = 0.05

""" Unused
class ValidationResult(BaseModel):
    #Outcome of validating one contract.

    #Same shape as invoice validator so downstream code handles both
    #identically.
    

    confidence: float = Field(ge=0.0, le=1.0)
    warnings: list[str] = Field(default_factory=list)
    needs_review: bool = False
    critical_missing: list[str] = Field(default_factory=list)
"""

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


def validate_contract(
    contract: Contract,
    *,
    vat_id_pattern: str = DEFAULT_VAT_ID_PATTERN,
    review_threshold: float = DEFAULT_REVIEW_THRESHOLD,
) -> ValidationResult:
    """Apply business rules and compute a confidence score.

    Args:
        contract: Pydantic ``Contract`` (already structurally validated).
        vat_id_pattern: Regex for a valid VAT ID (prefix + digits).
        review_threshold: Confidence below this → needs manual review.

    Returns:
        ValidationResult with warnings, confidence, needs_review and
        the list of critical fields that were empty.
    """
    warnings: list[str] = []
    critical_missing: list[str] = []
    penalty = 0.0

    # ---------------------------------------------------------- 1. Critical fields
    if _is_blank(contract.party_a_name):
        critical_missing.append("party_a_name")
    if _is_blank(contract.party_b_name):
        critical_missing.append("party_b_name")

    for field in critical_missing:
        warnings.append(f"Missing critical field: {field}")
        penalty += PENALTY_CRITICAL_MISSING

    # ---------------------------------------------------------- 2. Date ordering
    if (
        contract.effective_date is not None
        and contract.end_date is not None
        and contract.effective_date > contract.end_date
    ):
        warnings.append(
            f"Effective date ({contract.effective_date}) is after "
            f"end date ({contract.end_date})"
        )
        penalty += PENALTY_DATE_ORDER

    # ---------------------------------------------------------- 3. Effective gap
    if (
        contract.contract_date is not None
        and contract.effective_date is not None
    ):
        gap = (contract.effective_date - contract.contract_date).days
        if gap > MAX_EFFECTIVE_GAP_DAYS:
            warnings.append(
                f"Effective date is more than {MAX_EFFECTIVE_GAP_DAYS} days "
                f"after contract date (gap: {gap} days)"
            )
            penalty += PENALTY_EFFECTIVE_GAP

    # ---------------------------------------------------------- 4. Value sign
    value = _to_decimal(contract.contract_value)
    if value is not None and value < Decimal("0"):
        warnings.append(f"Contract value is negative: {value}")
        penalty += PENALTY_NEGATIVE_VALUE

    # ---------------------------------------------------------- 5. Payment terms
    if contract.payment_terms is not None:
        pt = contract.payment_terms
        if pt < PAYMENT_TERMS_MIN or pt > PAYMENT_TERMS_MAX:
            warnings.append(
                f"Payment terms {pt} days is out of range "
                f"({PAYMENT_TERMS_MIN}–{PAYMENT_TERMS_MAX})"
            )
            penalty += PENALTY_PAYMENT_TERMS_RANGE

    # ---------------------------------------------------------- 6. VAT ID formats
    if not _is_blank(contract.party_a_vat_id):
        if not re.match(vat_id_pattern, contract.party_a_vat_id.strip()):
            warnings.append(
                f"Party A VAT ID does not match expected format: "
                f"{contract.party_a_vat_id}"
            )
            penalty += PENALTY_VAT_ID_FORMAT

    if not _is_blank(contract.party_b_vat_id):
        if not re.match(vat_id_pattern, contract.party_b_vat_id.strip()):
            warnings.append(
                f"Party B VAT ID does not match expected format: "
                f"{contract.party_b_vat_id}"
            )
            penalty += PENALTY_VAT_ID_FORMAT

    # ---------------------------------------------------------- 7. Obligations (info only)
    if not contract.key_obligations:
        warnings.append("No key obligations extracted")
        penalty += PENALTY_NO_OBLIGATIONS

    # ---------------------------------------------------------- Confidence
    confidence = max(0.0, min(1.0, 1.0 - penalty))
    needs_review = bool(critical_missing) or confidence < review_threshold

    return ValidationResult(
        confidence=round(confidence, 3),
        warnings=warnings,
        needs_review=needs_review,
        critical_missing=critical_missing,
    )