"""Tests for invoicebot.models.quote."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from invoicebot.models import Quote, QuoteLine


def _base_kwargs() -> dict:
    """Minimal valid quote (all critical fields set)."""
    return {
        "quote_number": "QTE-2025-0001",
        "quote_date": "2025-03-15",
        "vendor_name": "ACME Ltd.",
        "customer_name": "Customer Inc.",
        "amount_net": "100.00",
        "amount_vat": "22.00",
        "amount_gross": "122.00",
    }


def test_minimal_quote():
    q = Quote(**_base_kwargs())
    assert q.quote_number == "QTE-2025-0001"
    assert q.quote_date == date(2025, 3, 15)
    assert q.vendor_name == "ACME Ltd."
    assert q.customer_name == "Customer Inc."
    assert q.amount_net == Decimal("100.00")
    assert q.amount_vat == Decimal("22.00")
    assert q.amount_gross == Decimal("122.00")
    # Optional fields default to None / empty
    assert q.valid_until is None
    assert q.vendor_vat_id is None
    assert q.vendor_address is None
    assert q.customer_vat_id is None
    assert q.customer_address is None
    assert q.vat_rate is None
    assert q.currency == "EUR"
    assert q.lines == []
    assert q.terms is None


def test_missing_quote_number_raises():
    kw = _base_kwargs()
    del kw["quote_number"]
    with pytest.raises(ValidationError):
        Quote(**kw)


def test_missing_quote_date_raises():
    kw = _base_kwargs()
    del kw["quote_date"]
    with pytest.raises(ValidationError):
        Quote(**kw)


def test_missing_vendor_name_raises():
    kw = _base_kwargs()
    del kw["vendor_name"]
    with pytest.raises(ValidationError):
        Quote(**kw)


def test_missing_customer_name_raises():
    kw = _base_kwargs()
    del kw["customer_name"]
    with pytest.raises(ValidationError):
        Quote(**kw)


def test_missing_amounts_raises():
    kw = _base_kwargs()
    del kw["amount_net"]
    with pytest.raises(ValidationError):
        Quote(**kw)

    kw = _base_kwargs()
    del kw["amount_vat"]
    with pytest.raises(ValidationError):
        Quote(**kw)

    kw = _base_kwargs()
    del kw["amount_gross"]
    with pytest.raises(ValidationError):
        Quote(**kw)


def test_full_quote_parses():
    q = Quote(
        quote_number="QTE-2025-0001",
        quote_date="2025-03-15",
        valid_until="2025-04-15",
        vendor_name="ACME Ltd.",
        vendor_vat_id="TI12345678",
        vendor_address="Slovenska 1, 1000 Ljubljana",
        customer_name="Customer Inc.",
        customer_vat_id="TI87654321",
        customer_address="Prešernova 5, 2000 Maribor",
        amount_net="100.00",
        amount_vat="22.00",
        amount_gross="122.00",
        vat_rate="22.0",
        currency="EUR",
        lines=[
            {
                "description": "Consulting",
                "quantity": "1",
                "unit_price": "100.00",
                "total": "100.00",
            },
        ],
        terms="Payment within 30 days of invoice",
    )
    assert q.valid_until == date(2025, 4, 15)
    assert q.vat_rate == Decimal("22.0")
    assert len(q.lines) == 1
    assert isinstance(q.lines[0], QuoteLine)
    assert q.lines[0].description == "Consulting"
    assert q.terms == "Payment within 30 days of invoice"


def test_extra_fields_ignored():
    q = Quote(**_base_kwargs(), totally_unknown_field="ignored")
    assert not hasattr(q, "totally_unknown_field")


def test_quote_number_int_rejected():
    """Numeric quote_number is rejected – pydantic v2 does NOT coerce int→str."""
    kw = _base_kwargs()
    kw["quote_number"] = 12345
    with pytest.raises(ValidationError):
        Quote(**kw)
