"""Tests for invoicebot.models.proforma_invoice."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from invoicebot.models import PFLine, ProformaInvoice


def _base_kwargs() -> dict:
    return {
        "proforma_number": "PF-2025-0001",
        "proforma_date": "2025-03-15",
        "vendor_name": "Vendor Co.",
        "customer_name": "Customer Inc.",
        "amount_net": "100.00",
        "amount_vat": "22.00",
        "amount_gross": "122.00",
    }


def test_minimal_pf():
    pf = ProformaInvoice(**_base_kwargs())
    assert pf.proforma_number == "PF-2025-0001"
    assert pf.proforma_date == date(2025, 3, 15)
    assert pf.vendor_name == "Vendor Co."
    assert pf.customer_name == "Customer Inc."
    assert pf.amount_net == Decimal("100.00")
    assert pf.amount_vat == Decimal("22.00")
    assert pf.amount_gross == Decimal("122.00")
    # Optional defaults
    assert pf.valid_until is None
    assert pf.vendor_vat_id is None
    assert pf.vendor_address is None
    assert pf.vendor_iban is None
    assert pf.customer_vat_id is None
    assert pf.customer_address is None
    assert pf.vat_rate is None
    assert pf.currency == "EUR"
    assert pf.lines == []
    assert pf.reference is None
    assert pf.payment_purpose is None
    assert pf.notes is None


def test_missing_proforma_number_raises():
    kw = _base_kwargs()
    del kw["proforma_number"]
    with pytest.raises(ValidationError):
        ProformaInvoice(**kw)


def test_missing_proforma_date_raises():
    kw = _base_kwargs()
    del kw["proforma_date"]
    with pytest.raises(ValidationError):
        ProformaInvoice(**kw)


def test_missing_vendor_name_raises():
    kw = _base_kwargs()
    del kw["vendor_name"]
    with pytest.raises(ValidationError):
        ProformaInvoice(**kw)


def test_missing_customer_name_raises():
    kw = _base_kwargs()
    del kw["customer_name"]
    with pytest.raises(ValidationError):
        ProformaInvoice(**kw)


def test_missing_amounts_raises():
    for f in ("amount_net", "amount_vat", "amount_gross"):
        kw = _base_kwargs()
        del kw[f]
        with pytest.raises(ValidationError):
            ProformaInvoice(**kw)


def test_full_pf_parses():
    pf = ProformaInvoice(
        proforma_number="PF-2025-0001",
        proforma_date="2025-03-15",
        valid_until="2025-04-15",
        vendor_name="Vendor Co.",
        vendor_vat_id="TI12345678",
        vendor_address="Slovenska 1, 1000 Ljubljana",
        vendor_iban="TI56200001234567891",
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
                "description": "Service",
                "quantity": "1",
                "unit_price": "100.00",
                "total": "100.00",
            },
        ],
        reference="RAC-2024-0042",
        payment_purpose="Advance payment for order",
        notes="Pay before delivery",
    )
    assert pf.valid_until == date(2025, 4, 15)
    assert pf.vendor_iban == "TI56200001234567891"
    assert pf.vat_rate == Decimal("22.0")
    assert len(pf.lines) == 1
    assert isinstance(pf.lines[0], PFLine)
    assert pf.payment_purpose == "Advance payment for order"
    assert pf.notes == "Pay before delivery"
    assert pf.reference == "RAC-2024-0042"


def test_extra_fields_ignored():
    pf = ProformaInvoice(**_base_kwargs(), unknown_field="ignored")
    assert not hasattr(pf, "unknown_field")