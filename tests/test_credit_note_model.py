"""Tests for invoicebot.models.credit_note."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from invoicebot.models import CreditLine, CreditNote


def _base_kwargs() -> dict:
    """Minimal valid credit note."""
    return {
        "credit_number": "CRN-2025-0001",
        "credit_date": "2025-03-15",
        "vendor_name": "ACME Ltd.",
        "customer_name": "Customer Inc.",
        "amount_net": "100.00",
        "amount_vat": "22.00",
        "amount_gross": "122.00",
    }


def test_minimal_credit_note():
    cn = CreditNote(**_base_kwargs())
    assert cn.credit_number == "CRN-2025-0001"
    assert cn.credit_date == date(2025, 3, 15)
    assert cn.vendor_name == "ACME Ltd."
    assert cn.customer_name == "Customer Inc."
    assert cn.amount_net == Decimal("100.00")
    assert cn.amount_vat == Decimal("22.00")
    assert cn.amount_gross == Decimal("122.00")
    # Optional defaults
    assert cn.vendor_vat_id is None
    assert cn.vendor_address is None
    assert cn.customer_vat_id is None
    assert cn.customer_address is None
    assert cn.vat_rate is None
    assert cn.currency == "EUR"
    assert cn.original_invoice_number is None
    assert cn.reason is None
    assert cn.lines == []


def test_missing_credit_number_raises():
    kw = _base_kwargs()
    del kw["credit_number"]
    with pytest.raises(ValidationError):
        CreditNote(**kw)


def test_missing_credit_date_raises():
    kw = _base_kwargs()
    del kw["credit_date"]
    with pytest.raises(ValidationError):
        CreditNote(**kw)


def test_missing_vendor_name_raises():
    kw = _base_kwargs()
    del kw["vendor_name"]
    with pytest.raises(ValidationError):
        CreditNote(**kw)


def test_missing_customer_name_raises():
    kw = _base_kwargs()
    del kw["customer_name"]
    with pytest.raises(ValidationError):
        CreditNote(**kw)


def test_missing_amounts_raises():
    for field in ("amount_net", "amount_vat", "amount_gross"):
        kw = _base_kwargs()
        del kw[field]
        with pytest.raises(ValidationError):
            CreditNote(**kw)


def test_full_credit_note_parses():
    cn = CreditNote(
        credit_number="CRN-2025-0001",
        credit_date="2025-03-15",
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
        original_invoice_number="RAC-2024-0042",
        reason="return",
        lines=[
            {
                "description": "Returned goods",
                "quantity": "1",
                "unit_price": "100.00",
                "total": "100.00",
            },
        ],
    )
    assert cn.vat_rate == Decimal("22.0")
    assert cn.original_invoice_number == "RAC-2024-0042"
    assert cn.reason == "return"
    assert len(cn.lines) == 1
    assert isinstance(cn.lines[0], CreditLine)


def test_reason_variants_accepted():
    """reason is free-form (validator will check against known set)."""
    for reason in ("return", "discount", "correction", "other", "custom reason"):
        cn = CreditNote(**_base_kwargs(), reason=reason)
        assert cn.reason == reason


def test_extra_fields_ignored():
    cn = CreditNote(**_base_kwargs(), unknown_field="ignored")
    assert not hasattr(cn, "unknown_field")