"""Tests for invoicebot.validators.credit_note_validator."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from invoicebot.models import CreditLine, CreditNote
from invoicebot.validators import validate_credit_note


def _make(**overrides) -> CreditNote:
    base = dict(
        credit_number="CRN-2025-0001",
        credit_date=date(2025, 3, 15),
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
        original_invoice_number="RAC-2024-0042",
        reason="return",
        lines=[
            CreditLine(description="Returned goods", quantity=Decimal("1"),
                       unit_price=Decimal("100.00"), total=Decimal("100.00")),
        ],
    )
    base.update(overrides)
    return CreditNote(**base)


# ---------------------------------------------------------------- happy path


def test_valid_credit_note_passes():
    result = validate_credit_note(_make())
    assert result.confidence == 1.0
    assert result.warnings == []
    assert result.needs_review is False
    assert result.critical_missing == []


def test_rounding_within_tolerance_passes():
    cn = _make(amount_gross=Decimal("122.01"))
    result = validate_credit_note(cn)
    assert result.confidence == 1.0


def test_missing_optional_fields_not_penalised():
    """original_invoice_number, reason, vat_rate are all optional."""
    result = validate_credit_note(_make(
        original_invoice_number=None,
        reason=None,
        vat_rate=None,
    ))
    assert result.confidence == 1.0


# ---------------------------------------------------------------- each rule


def test_amount_mismatch_penalised():
    cn = _make(
        amount_net=Decimal("100.00"),
        amount_vat=Decimal("22.00"),
        amount_gross=Decimal("200.00"),
    )
    result = validate_credit_note(cn)
    assert result.confidence == pytest.approx(0.80)
    assert any("net+vat" in w for w in result.warnings)


def test_lines_mismatch_penalised():
    cn = _make(
        amount_net=Decimal("100.00"),
        amount_vat=Decimal("22.00"),
        amount_gross=Decimal("122.00"),
        lines=[
            CreditLine(description="A", quantity=Decimal("1"),
                       unit_price=Decimal("50.00"), total=Decimal("50.00")),
        ],
    )
    result = validate_credit_note(cn)
    assert result.confidence == pytest.approx(0.80)
    assert any("Sum of lines" in w for w in result.warnings)


def test_both_amount_and_lines_mismatch_cumulative():
    cn = _make(
        amount_net=Decimal("100.00"),
        amount_vat=Decimal("22.00"),
        amount_gross=Decimal("200.00"),
        lines=[
            CreditLine(description="A", quantity=Decimal("1"),
                       unit_price=Decimal("50.00"), total=Decimal("50.00")),
        ],
    )
    result = validate_credit_note(cn)
    assert result.confidence == pytest.approx(0.60)
    assert result.needs_review is True


def test_bad_vat_id_format_penalised():
    cn = _make(vendor_vat_id="12345")
    result = validate_credit_note(cn)
    assert result.confidence == pytest.approx(0.90)
    assert any("VAT ID" in w for w in result.warnings)


def test_missing_vat_id_not_penalised():
    result = validate_credit_note(_make(vendor_vat_id=None))
    assert result.confidence == 1.0


def test_non_standard_vat_rate_penalised():
    cn = _make(vat_rate=Decimal("20.0"))
    result = validate_credit_note(cn)
    assert result.confidence == pytest.approx(0.95)
    assert any("VAT rate" in w for w in result.warnings)


@pytest.mark.parametrize("rate", ["0.0", "5.0", "9.5", "22.0"])
def test_standard_vat_rates_pass(rate: str):
    result = validate_credit_note(_make(vat_rate=Decimal(rate)))
    assert result.confidence == 1.0


# ---------------------------------------------------------------- reason


@pytest.mark.parametrize("reason", ["return", "discount", "correction", "other"])
def test_known_reasons_pass(reason: str):
    result = validate_credit_note(_make(reason=reason))
    assert result.confidence == 1.0


def test_unknown_reason_small_penalty():
    result = validate_credit_note(_make(reason="warranty"))
    assert result.confidence == pytest.approx(0.95)
    assert any("Reason" in w for w in result.warnings)
    assert result.needs_review is False


# ---------------------------------------------------------------- critical fields


def test_empty_credit_number_flagged_critical():
    result = validate_credit_note(_make(credit_number="   "))
    assert "credit_number" in result.critical_missing
    assert result.confidence == pytest.approx(0.70)
    assert result.needs_review is True


def test_empty_vendor_name_flagged_critical():
    result = validate_credit_note(_make(vendor_name=""))
    assert "vendor_name" in result.critical_missing


def test_empty_customer_name_flagged_critical():
    result = validate_credit_note(_make(customer_name="  "))
    assert "customer_name" in result.critical_missing


def test_zero_gross_flagged_critical():
    cn = _make(
        amount_net=Decimal("0.00"),
        amount_vat=Decimal("0.00"),
        amount_gross=Decimal("0.00"),
        lines=[],
    )
    result = validate_credit_note(cn)
    assert "amount_gross" in result.critical_missing
    assert result.needs_review is True


def test_multiple_critical_fields_cumulative():
    result = validate_credit_note(_make(vendor_name="", credit_number=""))
    assert len(result.critical_missing) == 2
    assert result.confidence == pytest.approx(0.40)


# ---------------------------------------------------------------- threshold


def test_review_threshold_override():
    cn = _make(
        amount_net=Decimal("100.00"),
        amount_vat=Decimal("22.00"),
        amount_gross=Decimal("200.00"),  # -0.20 → conf 0.80
    )
    assert validate_credit_note(cn).needs_review is False
    assert validate_credit_note(cn, review_threshold=0.85).needs_review is True