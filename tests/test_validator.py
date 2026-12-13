"""Tests for invoicebot.validators.invoice_validator."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from invoicebot.models import Invoice, InvoiceLine
from invoicebot.validators import validate_invoice


def _make_invoice(**overrides) -> Invoice:
    base = dict(
        invoice_number="RAC-2025-0001",
        invoice_date=date(2025, 3, 15),
        due_date=date(2025, 4, 15),
        vendor_name="ACME d.o.o.",
        vendor_vat_id="TI12345679",
        vendor_address="Slovenska cesta 1, 1000 Ljubljana",
        vendor_iban="TI56200001234567891",
        customer_name="Kupec d.d.",
        customer_vat_id="TI87654321",
        amount_net=Decimal("100.00"),
        amount_vat=Decimal("22.00"),
        amount_gross=Decimal("122.00"),
        vat_rate=Decimal("22.0"),
        currency="EUR",
        lines=[
            InvoiceLine(description="Service", quantity=Decimal("1"),
                        unit_price=Decimal("100.00"), total=Decimal("100.00")),
        ],
        reference="TI00 123456",
    )
    base.update(overrides)
    return Invoice(**base)


# ---------------------------------------------------------------- happy path


def test_valid_invoice_passes():
    result = validate_invoice(_make_invoice())
    assert result.confidence == 1.0
    assert result.warnings == []
    assert result.needs_review is False
    assert result.critical_missing == []


def test_rounding_within_tolerance_passes():
    # 99.995 + 22.00 != 122.00 exactly, but within 0.01
    inv = _make_invoice(
        amount_net=Decimal("100.00"),
        amount_vat=Decimal("22.00"),
        amount_gross=Decimal("122.01"),
    )
    result = validate_invoice(inv)
    assert result.confidence == 1.0


# ---------------------------------------------------------------- each rule


def test_amount_mismatch_penalised():
    inv = _make_invoice(
        amount_net=Decimal("100.00"),
        amount_vat=Decimal("22.00"),
        amount_gross=Decimal("200.00"),  # wrong
    )
    result = validate_invoice(inv)
    assert result.confidence == pytest.approx(0.80)
    assert any("net+vat" in w for w in result.warnings)
    assert result.needs_review is False  # 0.80 >= 0.7


def test_lines_mismatch_penalised():
    inv = _make_invoice(
        amount_net=Decimal("100.00"),
        amount_vat=Decimal("22.00"),
        amount_gross=Decimal("122.00"),
        lines=[
            InvoiceLine(description="A", quantity=Decimal("1"),
                        unit_price=Decimal("50.00"), total=Decimal("50.00")),
        ],
    )
    result = validate_invoice(inv)
    assert result.confidence == pytest.approx(0.80)
    assert any("Sum of lines" in w for w in result.warnings)


def test_both_amount_and_lines_mismatch_cumulative():
    inv = _make_invoice(
        amount_net=Decimal("100.00"),
        amount_vat=Decimal("22.00"),
        amount_gross=Decimal("200.00"),
        lines=[
            InvoiceLine(description="A", quantity=Decimal("1"),
                        unit_price=Decimal("50.00"), total=Decimal("50.00")),
        ],
    )
    result = validate_invoice(inv)
    assert result.confidence == pytest.approx(0.60)
    assert result.needs_review is True


def test_due_date_before_invoice_date_penalised():
    inv = _make_invoice(
        invoice_date=date(2025, 4, 15),
        due_date=date(2025, 3, 15),
    )
    result = validate_invoice(inv)
    assert result.confidence == pytest.approx(0.90)
    assert any("Due date" in w for w in result.warnings)


def test_bad_vat_id_format_penalised():
    inv = _make_invoice(vendor_vat_id="12345")
    result = validate_invoice(inv)
    assert result.confidence == pytest.approx(0.90)
    assert any("VAT ID" in w for w in result.warnings)


def test_missing_vat_id_is_not_penalised():
    # vendor_vat_id is optional; missing is fine
    inv = _make_invoice(vendor_vat_id=None)
    result = validate_invoice(inv)
    assert result.confidence == 1.0


def test_non_standard_vat_rate_penalised():
    inv = _make_invoice(vat_rate=Decimal("20.0"))
    result = validate_invoice(inv)
    assert result.confidence == pytest.approx(0.95)
    assert any("VAT rate" in w for w in result.warnings)


@pytest.mark.parametrize("rate", ["0.0", "5.0", "9.5", "22.0"])
def test_standard_vat_rates_pass(rate: str):
    inv = _make_invoice(vat_rate=Decimal(rate))
    result = validate_invoice(inv)
    assert result.confidence == 1.0


# ---------------------------------------------------------------- critical fields


def test_empty_vendor_name_flagged_critical():
    inv = _make_invoice(vendor_name="")
    result = validate_invoice(inv)
    assert "vendor_name" in result.critical_missing
    assert result.confidence == pytest.approx(0.70)
    assert result.needs_review is True


def test_empty_invoice_number_flagged_critical():
    inv = _make_invoice(invoice_number="   ")
    result = validate_invoice(inv)
    assert "invoice_number" in result.critical_missing
    assert result.needs_review is True


def test_zero_gross_flagged_critical():
    inv = _make_invoice(
        amount_net=Decimal("0.00"),
        amount_vat=Decimal("0.00"),
        amount_gross=Decimal("0.00"),
        lines=[],
    )
    result = validate_invoice(inv)
    assert "amount_gross" in result.critical_missing
    assert result.needs_review is True


def test_multiple_critical_fields_cumulative():
    inv = _make_invoice(vendor_name="", invoice_number="")
    result = validate_invoice(inv)
    assert len(result.critical_missing) == 2
    assert result.confidence == pytest.approx(0.40)
    assert result.needs_review is True


# ---------------------------------------------------------------- threshold


def test_review_threshold_override():
    inv = _make_invoice(
        amount_net=Decimal("100.00"),
        amount_vat=Decimal("22.00"),
        amount_gross=Decimal("200.00"),  # -0.20 → conf 0.80
    )
    # Default 0.7 → not review
    assert validate_invoice(inv).needs_review is False
    # Raise threshold to 0.85 → triggers review
    assert validate_invoice(inv, review_threshold=0.85).needs_review is True