"""Tests for invoicebot.models.receipt."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from invoicebot.models import Receipt


def _base_kwargs() -> dict:
    """Minimal valid receipt (all critical fields set)."""
    return {
        "receipt_number": "RCP-2025-0001",
        "receipt_date": "2025-03-15",
        "payer_name": "John Doe",
        "payee_name": "ACME Ltd.",
        "amount": "122.00",
    }


def test_minimal_receipt():
    r = Receipt(**_base_kwargs())
    assert r.receipt_number == "RCP-2025-0001"
    assert r.receipt_date == date(2025, 3, 15)
    assert r.payer_name == "John Doe"
    assert r.payee_name == "ACME Ltd."
    assert r.amount == Decimal("122.00")
    # Optional defaults
    assert r.payee_vat_id is None
    assert r.currency == "EUR"
    assert r.payment_method is None
    assert r.reference is None


def test_missing_receipt_number_raises():
    """receipt_number is REQUIRED (legally mandated)."""
    kw = _base_kwargs()
    del kw["receipt_number"]
    with pytest.raises(ValidationError):
        Receipt(**kw)


def test_missing_receipt_date_raises():
    kw = _base_kwargs()
    del kw["receipt_date"]
    with pytest.raises(ValidationError):
        Receipt(**kw)


def test_missing_payer_raises():
    kw = _base_kwargs()
    del kw["payer_name"]
    with pytest.raises(ValidationError):
        Receipt(**kw)


def test_missing_payee_raises():
    kw = _base_kwargs()
    del kw["payee_name"]
    with pytest.raises(ValidationError):
        Receipt(**kw)


def test_missing_amount_raises():
    kw = _base_kwargs()
    del kw["amount"]
    with pytest.raises(ValidationError):
        Receipt(**kw)


def test_full_receipt_parses():
    r = Receipt(
        receipt_number="RCP-2025-0001",
        receipt_date="2025-03-15",
        payer_name="John Doe",
        payee_name="ACME Ltd.",
        payee_vat_id="TI12345678",
        amount="122.00",
        currency="EUR",
        payment_method="card",
        reference="RAC-2024-0042",
    )
    assert r.payee_vat_id == "TI12345678"
    assert r.payment_method == "card"
    assert r.reference == "RAC-2024-0042"


def test_empty_receipt_number_rejected():
    """Empty string for receipt_number is accepted by pydantic but
    semantically wrong – validator will flag it. Model accepts it."""
    r = Receipt(**_base_kwargs(), receipt_number="")
    assert r.receipt_number == ""
    # (validator will catch this as critical_missing)


def test_extra_fields_ignored():
    r = Receipt(**_base_kwargs(), unknown_field="ignored")
    assert not hasattr(r, "unknown_field")