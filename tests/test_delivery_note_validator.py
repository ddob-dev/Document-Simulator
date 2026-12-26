"""Tests for invoicebot.validators.delivery_note_validator."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from invoicebot.models import DeliveryNote, DNLine
from invoicebot.validators import validate_delivery_note


def _make(**overrides) -> DeliveryNote:
    base = dict(
        dn_number="DN-2025-0001",
        dn_date=date(2025, 3, 15),
        delivery_date=date(2025, 3, 16),
        vendor_name="Vendor Co.",
        vendor_vat_id="TI12345679",
        vendor_address="Slovenska 1, 1000 Ljubljana",
        customer_name="Customer Inc.",
        customer_vat_id="TI87654321",
        customer_address="Prešernova 5, 2000 Maribor",
        reference="PO-2025-0042",
        lines=[
            DNLine(description="Widget", quantity=Decimal("5"), unit="pcs"),
            DNLine(description="Gadget", quantity=Decimal("2.5"), unit="kg"),
        ],
        notes="Handle with care",
    )
    base.update(overrides)
    return DeliveryNote(**base)


# ---------------------------------------------------------------- happy path


def test_valid_dn_passes():
    result = validate_delivery_note(_make())
    assert result.confidence == 1.0
    assert result.warnings == []
    assert result.needs_review is False
    assert result.critical_missing == []


def test_minimal_dn_passes():
    """All optional fields None – only critical + lines."""
    dn = DeliveryNote(
        dn_number="DN-1",
        dn_date=date(2025, 3, 15),
        vendor_name="V",
        customer_name="C",
        lines=[DNLine(description="X", quantity=Decimal("1"), unit="pcs")],
    )
    assert validate_delivery_note(dn).confidence == 1.0


def test_missing_delivery_date_not_penalised():
    assert validate_delivery_note(_make(delivery_date=None)).confidence == 1.0


# ---------------------------------------------------------------- rules


def test_no_lines_penalised():
    result = validate_delivery_note(_make(lines=[]))
    assert result.confidence == pytest.approx(0.90)
    assert any("line items" in w for w in result.warnings)


def test_delivery_date_before_dn_date_penalised():
    dn = _make(
        dn_date=date(2025, 4, 15),
        delivery_date=date(2025, 3, 15),
    )
    result = validate_delivery_note(dn)
    assert result.confidence == pytest.approx(0.90)
    assert any("Delivery date" in w for w in result.warnings)


def test_bad_vendor_vat_penalised():
    result = validate_delivery_note(_make(vendor_vat_id="12345"))
    assert result.confidence == pytest.approx(0.90)
    assert any("Vendor VAT ID" in w for w in result.warnings)


def test_bad_customer_vat_penalised():
    result = validate_delivery_note(_make(customer_vat_id="bad"))
    assert result.confidence == pytest.approx(0.90)
    assert any("Customer VAT ID" in w for w in result.warnings)


def test_both_bad_vats_cumulative():
    result = validate_delivery_note(_make(vendor_vat_id="x", customer_vat_id="y"))
    assert result.confidence == pytest.approx(0.80)


def test_missing_vat_ids_not_penalised():
    result = validate_delivery_note(
        _make(vendor_vat_id=None, customer_vat_id=None)
    )
    assert result.confidence == 1.0


# ---------------------------------------------------------------- critical fields


def test_empty_dn_number_flagged_critical():
    result = validate_delivery_note(_make(dn_number="   "))
    assert "dn_number" in result.critical_missing
    assert result.confidence == pytest.approx(0.70)
    assert result.needs_review is True


def test_empty_vendor_name_flagged_critical():
    result = validate_delivery_note(_make(vendor_name=""))
    assert "vendor_name" in result.critical_missing


def test_empty_customer_name_flagged_critical():
    result = validate_delivery_note(_make(customer_name="  "))
    assert "customer_name" in result.critical_missing


def test_multiple_critical_fields_cumulative():
    result = validate_delivery_note(_make(vendor_name="", dn_number=""))
    assert len(result.critical_missing) == 2
    assert result.confidence == pytest.approx(0.40)


# ---------------------------------------------------------------- no amount rules


def test_dn_has_no_amount_validation():
    """DN validator must not check amounts (DN has no amount fields)."""
    dn = _make()
    result = validate_delivery_note(dn)
    # No warnings about amounts
    assert not any("net+vat" in w for w in result.warnings)
    assert not any("Sum of lines" in w for w in result.warnings)
    assert not any("VAT rate" in w for w in result.warnings)


# ---------------------------------------------------------------- threshold


def test_review_threshold_override():
    dn = _make(lines=[])  # -0.10 → conf 0.90
    assert validate_delivery_note(dn).needs_review is False
    assert validate_delivery_note(dn, review_threshold=0.95).needs_review is True