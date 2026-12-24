"""Tests for invoicebot.models.delivery_note."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from invoicebot.models import DeliveryNote, DNLine


def _base_kwargs() -> dict:
    return {
        "dn_number": "DN-2025-0001",
        "dn_date": "2025-03-15",
        "vendor_name": "Vendor Co.",
        "customer_name": "Customer Inc.",
    }


def test_minimal_dn():
    dn = DeliveryNote(**_base_kwargs())
    assert dn.dn_number == "DN-2025-0001"
    assert dn.dn_date == date(2025, 3, 15)
    assert dn.vendor_name == "Vendor Co."
    assert dn.customer_name == "Customer Inc."
    # Optional defaults
    assert dn.delivery_date is None
    assert dn.vendor_vat_id is None
    assert dn.vendor_address is None
    assert dn.customer_vat_id is None
    assert dn.customer_address is None
    assert dn.reference is None
    assert dn.lines == []
    assert dn.notes is None


def test_dn_has_no_amount_fields():
    """Delivery Note must NOT have any amount_* fields (logistics doc)."""
    dn = DeliveryNote(**_base_kwargs())
    assert not hasattr(dn, "amount_net")
    assert not hasattr(dn, "amount_vat")
    assert not hasattr(dn, "amount_gross")
    assert not hasattr(dn, "vat_rate")
    assert not hasattr(dn, "currency")


def test_dn_line_has_no_price_fields():
    """DNLine must NOT have unit_price or total (no prices)."""
    line = DNLine(description="Widget", quantity=Decimal("5"), unit="pcs")
    assert not hasattr(line, "unit_price")
    assert not hasattr(line, "total")


def test_missing_dn_number_raises():
    kw = _base_kwargs()
    del kw["dn_number"]
    with pytest.raises(ValidationError):
        DeliveryNote(**kw)


def test_missing_dn_date_raises():
    kw = _base_kwargs()
    del kw["dn_date"]
    with pytest.raises(ValidationError):
        DeliveryNote(**kw)


def test_missing_vendor_name_raises():
    kw = _base_kwargs()
    del kw["vendor_name"]
    with pytest.raises(ValidationError):
        DeliveryNote(**kw)


def test_missing_customer_name_raises():
    kw = _base_kwargs()
    del kw["customer_name"]
    with pytest.raises(ValidationError):
        DeliveryNote(**kw)


def test_full_dn_parses():
    dn = DeliveryNote(
        dn_number="DN-2025-0001",
        dn_date="2025-03-15",
        delivery_date="2025-03-16",
        vendor_name="Vendor Co.",
        vendor_vat_id="TI12345678",
        vendor_address="Slovenska 1, 1000 Ljubljana",
        customer_name="Customer Inc.",
        customer_vat_id="TI87654321",
        customer_address="Prešernova 5, 2000 Maribor",
        reference="PO-2025-0042",
        lines=[
            {"description": "Widget", "quantity": "5", "unit": "pcs"},
            {"description": "Gadget", "quantity": "2.5", "unit": "kg"},
        ],
        notes="Handle with care",
    )
    assert dn.delivery_date == date(2025, 3, 16)
    assert dn.reference == "PO-2025-0042"
    assert len(dn.lines) == 2
    assert all(isinstance(line, DNLine) for line in dn.lines)
    assert dn.lines[0].unit == "pcs"
    assert dn.lines[1].quantity == Decimal("2.5")
    assert dn.notes == "Handle with care"


def test_dn_line_accepts_missing_unit():
    """unit is optional."""
    line = DNLine(description="Item", quantity=Decimal("3"))
    assert line.unit is None


def test_dn_line_accepts_missing_quantity():
    """quantity is optional."""
    line = DNLine(description="Item", unit="pcs")
    assert line.quantity is None


def test_extra_fields_ignored():
    dn = DeliveryNote(**_base_kwargs(), unknown_field="ignored")
    assert not hasattr(dn, "unknown_field")