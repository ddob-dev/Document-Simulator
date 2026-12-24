"""Tests for invoicebot.models.purchase_order."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from invoicebot.models import POLine, PurchaseOrder


def _base_kwargs() -> dict:
    return {
        "po_number": "PO-2025-0001",
        "po_date": "2025-03-15",
        "supplier_name": "Supplier Co.",
        "buyer_name": "Buyer Inc.",
        "amount_net": "100.00",
        "amount_vat": "22.00",
        "amount_gross": "122.00",
    }


def test_minimal_po():
    po = PurchaseOrder(**_base_kwargs())
    assert po.po_number == "PO-2025-0001"
    assert po.po_date == date(2025, 3, 15)
    assert po.supplier_name == "Supplier Co."
    assert po.buyer_name == "Buyer Inc."
    assert po.amount_net == Decimal("100.00")
    assert po.amount_vat == Decimal("22.00")
    assert po.amount_gross == Decimal("122.00")
    # Optional defaults
    assert po.delivery_date is None
    assert po.supplier_vat_id is None
    assert po.supplier_address is None
    assert po.buyer_vat_id is None
    assert po.buyer_address is None
    assert po.vat_rate is None
    assert po.currency == "EUR"
    assert po.lines == []
    assert po.terms is None
    assert po.reference is None


def test_missing_po_number_raises():
    kw = _base_kwargs()
    del kw["po_number"]
    with pytest.raises(ValidationError):
        PurchaseOrder(**kw)


def test_missing_po_date_raises():
    kw = _base_kwargs()
    del kw["po_date"]
    with pytest.raises(ValidationError):
        PurchaseOrder(**kw)


def test_missing_supplier_name_raises():
    kw = _base_kwargs()
    del kw["supplier_name"]
    with pytest.raises(ValidationError):
        PurchaseOrder(**kw)


def test_missing_buyer_name_raises():
    kw = _base_kwargs()
    del kw["buyer_name"]
    with pytest.raises(ValidationError):
        PurchaseOrder(**kw)


def test_missing_amounts_raises():
    for f in ("amount_net", "amount_vat", "amount_gross"):
        kw = _base_kwargs()
        del kw[f]
        with pytest.raises(ValidationError):
            PurchaseOrder(**kw)


def test_full_po_parses():
    po = PurchaseOrder(
        po_number="PO-2025-0001",
        po_date="2025-03-15",
        delivery_date="2025-04-15",
        supplier_name="Supplier Co.",
        supplier_vat_id="TI12345678",
        supplier_address="Slovenska 1, 1000 Ljubljana",
        buyer_name="Buyer Inc.",
        buyer_vat_id="TI87654321",
        buyer_address="Prešernova 5, 2000 Maribor",
        amount_net="100.00",
        amount_vat="22.00",
        amount_gross="122.00",
        vat_rate="22.0",
        currency="EUR",
        lines=[
            {
                "description": "Widget",
                "quantity": "10",
                "unit_price": "10.00",
                "total": "100.00",
            },
        ],
        terms="Net 30",
        reference="RAC-2024-0042",
    )
    assert po.delivery_date == date(2025, 4, 15)
    assert po.vat_rate == Decimal("22.0")
    assert len(po.lines) == 1
    assert isinstance(po.lines[0], POLine)
    assert po.lines[0].description == "Widget"
    assert po.terms == "Net 30"
    assert po.reference == "RAC-2024-0042"


def test_extra_fields_ignored():
    po = PurchaseOrder(**_base_kwargs(), unknown_field="ignored")
    assert not hasattr(po, "unknown_field")