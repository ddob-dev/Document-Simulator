"""Tests for invoicebot.validators.quote_validator."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from invoicebot.models import Quote, QuoteLine
from invoicebot.validators import validate_quote


def _make(**overrides) -> Quote:
    base = dict(
        quote_number="QTE-2025-0001",
        quote_date=date(2025, 3, 15),
        valid_until=date(2025, 4, 15),
        vendor_name="ACME Ltd.",
        vendor_vat_id="TI12345679",
        vendor_address="Slovenska 1, 1000 Ljubljana",
        customer_name="Customer Inc.",
        customer_vat_id="TI87654321",
        customer_address="Prešernova 5, 2000 Maribor",
        amount_net=Decimal("100.00"),
        amount_vat=Decimal("22.00"),
        amount_gross=Decimal("122.00"),
        vat_rate=Decimal("22.0"),
        currency="EUR",
        lines=[
            QuoteLine(description="Consulting", quantity=Decimal("1"),
                      unit_price=Decimal("100.00"), total=Decimal("100.00")),
        ],
        terms="Payment within 30 days",
    )
    base.update(overrides)
    return Quote(**base)


# ---------------------------------------------------------------- happy path


def test_valid_quote_passes():
    result = validate_quote(_make())
    assert result.confidence == 1.0
    assert result.warnings == []
    assert result.needs_review is False
    assert result.critical_missing == []


def test_rounding_within_tolerance_passes():
    inv = _make(
        amount_net=Decimal("100.00"),
        amount_vat=Decimal("22.00"),
        amount_gross=Decimal("122.01"),  # within 0.01
    )
    result = validate_quote(inv)
    assert result.confidence == 1.0


def test_missing_valid_until_not_penalised():
    """valid_until is optional – missing must not penalize."""
    result = validate_quote(_make(valid_until=None))
    assert result.confidence == 1.0


# ---------------------------------------------------------------- each rule


def test_amount_mismatch_penalised():
    inv = _make(
        amount_net=Decimal("100.00"),
        amount_vat=Decimal("22.00"),
        amount_gross=Decimal("200.00"),
    )
    result = validate_quote(inv)
    assert result.confidence == pytest.approx(0.80)
    assert any("net+vat" in w for w in result.warnings)
    assert result.needs_review is False


def test_lines_mismatch_penalised():
    inv = _make(
        amount_net=Decimal("100.00"),
        amount_vat=Decimal("22.00"),
        amount_gross=Decimal("122.00"),
        lines=[
            QuoteLine(description="A", quantity=Decimal("1"),
                      unit_price=Decimal("50.00"), total=Decimal("50.00")),
        ],
    )
    result = validate_quote(inv)
    assert result.confidence == pytest.approx(0.80)
    assert any("Sum of lines" in w for w in result.warnings)


def test_both_amount_and_lines_mismatch_cumulative():
    inv = _make(
        amount_net=Decimal("100.00"),
        amount_vat=Decimal("22.00"),
        amount_gross=Decimal("200.00"),
        lines=[
            QuoteLine(description="A", quantity=Decimal("1"),
                      unit_price=Decimal("50.00"), total=Decimal("50.00")),
        ],
    )
    result = validate_quote(inv)
    assert result.confidence == pytest.approx(0.60)
    assert result.needs_review is True


def test_valid_until_before_quote_date_penalised():
    inv = _make(
        quote_date=date(2025, 4, 15),
        valid_until=date(2025, 3, 15),
    )
    result = validate_quote(inv)
    assert result.confidence == pytest.approx(0.90)
    assert any("Valid-until" in w for w in result.warnings)


def test_bad_vat_id_format_penalised():
    inv = _make(vendor_vat_id="12345")
    result = validate_quote(inv)
    assert result.confidence == pytest.approx(0.90)
    assert any("VAT ID" in w for w in result.warnings)


def test_missing_vat_id_not_penalised():
    result = validate_quote(_make(vendor_vat_id=None))
    assert result.confidence == 1.0


def test_non_standard_vat_rate_penalised():
    inv = _make(vat_rate=Decimal("20.0"))
    result = validate_quote(inv)
    assert result.confidence == pytest.approx(0.95)
    assert any("VAT rate" in w for w in result.warnings)


@pytest.mark.parametrize("rate", ["0.0", "5.0", "9.5", "22.0"])
def test_standard_vat_rates_pass(rate: str):
    result = validate_quote(_make(vat_rate=Decimal(rate)))
    assert result.confidence == 1.0


# ---------------------------------------------------------------- critical fields


def test_empty_quote_number_flagged_critical():
    result = validate_quote(_make(quote_number="   "))
    assert "quote_number" in result.critical_missing
    assert result.confidence == pytest.approx(0.70)
    assert result.needs_review is True


def test_empty_vendor_name_flagged_critical():
    result = validate_quote(_make(vendor_name=""))
    assert "vendor_name" in result.critical_missing
    assert result.needs_review is True


def test_empty_customer_name_flagged_critical():
    result = validate_quote(_make(customer_name="  "))
    assert "customer_name" in result.critical_missing
    assert result.needs_review is True


def test_zero_gross_flagged_critical():
    inv = _make(
        amount_net=Decimal("0.00"),
        amount_vat=Decimal("0.00"),
        amount_gross=Decimal("0.00"),
        lines=[],
    )
    result = validate_quote(inv)
    assert "amount_gross" in result.critical_missing
    assert result.needs_review is True


def test_multiple_critical_fields_cumulative():
    result = validate_quote(_make(vendor_name="", quote_number=""))
    assert len(result.critical_missing) == 2
    assert result.confidence == pytest.approx(0.40)
    assert result.needs_review is True


# ---------------------------------------------------------------- threshold


def test_review_threshold_override():
    inv = _make(
        amount_net=Decimal("100.00"),
        amount_vat=Decimal("22.00"),
        amount_gross=Decimal("200.00"),  # -0.20 → conf 0.80
    )
    assert validate_quote(inv).needs_review is False
    assert validate_quote(inv, review_threshold=0.85).needs_review is True