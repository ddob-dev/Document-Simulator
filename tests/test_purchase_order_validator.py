"""Tests for invoicebot.validators.purchase_order_validator."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from invoicebot.models import POLine, PurchaseOrder
from invoicebot.validators import validate_purchase_order


def _make(**overrides) -> PurchaseOrder:
    base = dict(
        po_number="PO-2025-0001",
        po_date=date(2025, 3, 15),
        delivery_date=date(2025, 4, 15),
        supplier_name="Supplier Co.",
        supplier_vat_id="TI12345679",
        supplier_address="Slovenska 1, 1000 Ljubljana",
        buyer_name="Buyer Inc.",
        buyer_vat_id="TI87654321",
        buyer_address="Prešernova 5, 2000 Maribor",
        amount_net=Decimal("100.00"),
        amount_vat=Decimal("22.00"),
        amount_gross=Decimal("122.00"),
        vat_rate=Decimal("22.0"),
        currency="EUR",
        lines=[
            POLine(description="Widget", quantity=Decimal("10"),
                   unit_price=Decimal("10.00"), total=Decimal("100.00")),
        ],
        terms="Net 30",
        reference="RAC-2024-0042",
    )
    base.update(overrides)
    return PurchaseOrder(**base)


# ---------------------------------------------------------------- happy path


def test_valid_po_passes():
    result = validate_purchase_order(_make())
    assert result.confidence == 1.0
    assert result.warnings == []
    assert result.needs_review is False
    assert result.critical_missing == []


def test_rounding_within_tolerance_passes():
    po = _make(amount_gross=Decimal("122.01"))
    assert validate_purchase_order(po).confidence == 1.0


def test_missing_delivery_date_not_penalised():
    result = validate_purchase_order(_make(delivery_date=None))
    assert result.confidence == 1.0


# ---------------------------------------------------------------- each rule


def test_amount_mismatch_penalised():
    po = _make(amount_gross=Decimal("200.00"))
    result = validate_purchase_order(po)
    assert result.confidence == pytest.approx(0.80)
    assert any("net+vat" in w for w in result.warnings)


def test_lines_mismatch_penalised():
    po = _make(lines=[
        POLine(description="A", quantity=Decimal("1"),
               unit_price=Decimal("50.00"), total=Decimal("50.00")),
    ])
    result = validate_purchase_order(po)
    assert result.confidence == pytest.approx(0.80)
    assert any("Sum of lines" in w for w in result.warnings)


def test_delivery_date_before_po_date_penalised():
    po = _make(
        po_date=date(2025, 4, 15),
        delivery_date=date(2025, 3, 15),
    )
    result = validate_purchase_order(po)
    assert result.confidence == pytest.approx(0.90)
    assert any("Delivery date" in w for w in result.warnings)


def test_bad_supplier_vat_penalised():
    po = _make(supplier_vat_id="12345")
    result = validate_purchase_order(po)
    assert result.confidence == pytest.approx(0.90)
    assert any("Supplier VAT ID" in w for w in result.warnings)


def test_bad_buyer_vat_penalised():
    po = _make(buyer_vat_id="not-valid")
    result = validate_purchase_order(po)
    assert result.confidence == pytest.approx(0.90)
    assert any("Buyer VAT ID" in w for w in result.warnings)


def test_both_bad_vats_cumulative():
    po = _make(supplier_vat_id="bad", buyer_vat_id="bad")
    result = validate_purchase_order(po)
    assert result.confidence == pytest.approx(0.80)


def test_missing_vat_ids_not_penalised():
    result = validate_purchase_order(
        _make(supplier_vat_id=None, buyer_vat_id=None)
    )
    assert result.confidence == 1.0


def test_non_standard_vat_rate_penalised():
    po = _make(vat_rate=Decimal("20.0"))
    result = validate_purchase_order(po)
    assert result.confidence == pytest.approx(0.95)
    assert any("VAT rate" in w for w in result.warnings)


@pytest.mark.parametrize("rate", ["0.0", "5.0", "9.5", "22.0"])
def test_standard_vat_rates_pass(rate: str):
    assert validate_purchase_order(_make(vat_rate=Decimal(rate))).confidence == 1.0


# ---------------------------------------------------------------- critical fields


def test_empty_po_number_flagged_critical():
    result = validate_purchase_order(_make(po_number="   "))
    assert "po_number" in result.critical_missing
    assert result.confidence == pytest.approx(0.70)
    assert result.needs_review is True


def test_empty_supplier_name_flagged_critical():
    result = validate_purchase_order(_make(supplier_name=""))
    assert "supplier_name" in result.critical_missing


def test_empty_buyer_name_flagged_critical():
    result = validate_purchase_order(_make(buyer_name="  "))
    assert "buyer_name" in result.critical_missing


def test_zero_gross_flagged_critical():
    po = _make(
        amount_net=Decimal("0.00"),
        amount_vat=Decimal("0.00"),
        amount_gross=Decimal("0.00"),
        lines=[],
    )
    result = validate_purchase_order(po)
    assert "amount_gross" in result.critical_missing


def test_multiple_critical_fields_cumulative():
    result = validate_purchase_order(_make(supplier_name="", po_number=""))
    assert len(result.critical_missing) == 2
    assert result.confidence == pytest.approx(0.40)


# ---------------------------------------------------------------- threshold


def test_review_threshold_override():
    po = _make(amount_gross=Decimal("200.00"))  # -0.20 → conf 0.80
    assert validate_purchase_order(po).needs_review is False
    assert validate_purchase_order(po, review_threshold=0.85).needs_review is True