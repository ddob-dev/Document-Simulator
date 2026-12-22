"""Tests for invoicebot.validators.receipt_validator."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from invoicebot.models import Receipt
from invoicebot.validators import validate_receipt


def _make(**overrides) -> Receipt:
    base = dict(
        receipt_number="RCP-2025-0001",
        receipt_date=date(2025, 3, 15),
        payer_name="John Doe",
        payee_name="ACME Ltd.",
        payee_vat_id="TI12345678",
        amount=Decimal("122.00"),
        currency="EUR",
        payment_method="card",
        reference="RAC-2024-0042",
    )
    base.update(overrides)
    return Receipt(**base)


# ---------------------------------------------------------------- happy path


def test_valid_receipt_passes():
    result = validate_receipt(_make())
    assert result.confidence == 1.0
    assert result.warnings == []
    assert result.needs_review is False
    assert result.critical_missing == []


def test_minimal_receipt_passes():
    """All optional fields None."""
    r = Receipt(
        receipt_number="RCP-1",
        receipt_date=date(2025, 3, 15),
        payer_name="A",
        payee_name="B",
        amount=Decimal("100.00"),
    )
    result = validate_receipt(r)
    assert result.confidence == 1.0


# ---------------------------------------------------------------- critical fields


def test_empty_receipt_number_flagged_critical():
    """receipt_number is legally required – empty string → critical."""
    result = validate_receipt(_make(receipt_number="   "))
    assert "receipt_number" in result.critical_missing
    assert result.confidence == pytest.approx(0.70)
    assert result.needs_review is True


def test_empty_payer_name_flagged_critical():
    result = validate_receipt(_make(payer_name=""))
    assert "payer_name" in result.critical_missing
    assert result.needs_review is True


def test_empty_payee_name_flagged_critical():
    result = validate_receipt(_make(payee_name="  "))
    assert "payee_name" in result.critical_missing
    assert result.needs_review is True


def test_zero_amount_flagged_critical():
    result = validate_receipt(_make(amount=Decimal("0.00")))
    assert "amount" in result.critical_missing
    assert result.needs_review is True


def test_negative_amount_flagged_critical():
    result = validate_receipt(_make(amount=Decimal("-50.00")))
    assert "amount" in result.critical_missing
    assert result.needs_review is True


def test_multiple_critical_fields_cumulative():
    result = validate_receipt(_make(payer_name="", payee_name=""))
    assert len(result.critical_missing) == 2
    assert result.confidence == pytest.approx(0.40)


# ---------------------------------------------------------------- VAT ID format


def test_bad_payee_vat_id_format_penalised():
    result = validate_receipt(_make(payee_vat_id="12345"))
    assert result.confidence == pytest.approx(0.90)
    assert any("VAT ID" in w for w in result.warnings)


def test_missing_payee_vat_id_not_penalised():
    result = validate_receipt(_make(payee_vat_id=None))
    assert result.confidence == 1.0


# ---------------------------------------------------------------- payment method


@pytest.mark.parametrize("pm", ["cash", "card", "bank_transfer", "cheque", "other"])
def test_known_payment_methods_pass(pm: str):
    result = validate_receipt(_make(payment_method=pm))
    assert result.confidence == 1.0


def test_unknown_payment_method_small_penalty():
    result = validate_receipt(_make(payment_method="crypto"))
    assert result.confidence == pytest.approx(0.95)
    assert any("Payment method" in w for w in result.warnings)
    assert result.needs_review is False


def test_missing_payment_method_not_penalised():
    result = validate_receipt(_make(payment_method=None))
    assert result.confidence == 1.0


# ---------------------------------------------------------------- threshold


def test_review_threshold_override():
    result = validate_receipt(
        _make(payee_vat_id="12345"),  # -0.10 → conf 0.90
        review_threshold=0.95,
    )
    assert result.needs_review is True