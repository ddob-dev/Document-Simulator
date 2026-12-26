"""Tests for invoicebot.validators.proforma_invoice_validator."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from invoicebot.models import PFLine, ProformaInvoice
from invoicebot.validators import validate_proforma_invoice


def _make(**overrides) -> ProformaInvoice:
    base = dict(
        proforma_number="PF-2025-0001",
        proforma_date=date(2025, 3, 15),
        valid_until=date(2025, 4, 15),
        vendor_name="Vendor Co.",
        vendor_vat_id="TI12345679",
        vendor_address="Slovenska 1, 1000 Ljubljana",
        vendor_iban="TI56200001234567891",
        customer_name="Customer Inc.",
        customer_vat_id="TI87654321",
        customer_address="Prešernova 5, 2000 Maribor",
        amount_net=Decimal("100.00"),
        amount_vat=Decimal("22.00"),
        amount_gross=Decimal("122.00"),
        vat_rate=Decimal("22.0"),
        currency="EUR",
        lines=[
            PFLine(description="Service", quantity=Decimal("1"),
                   unit_price=Decimal("100.00"), total=Decimal("100.00")),
        ],
        reference="RAC-2024-0042",
        payment_purpose="Advance payment for order",
        notes="Pay before delivery",
    )
    base.update(overrides)
    return ProformaInvoice(**base)


# ---------------------------------------------------------------- happy path


def test_valid_pf_passes():
    result = validate_proforma_invoice(_make())
    assert result.confidence == 1.0
    assert result.warnings == []
    assert result.needs_review is False
    assert result.critical_missing == []


def test_rounding_within_tolerance_passes():
    pf = _make(amount_gross=Decimal("122.01"))
    assert validate_proforma_invoice(pf).confidence == 1.0


def test_missing_valid_until_not_penalised():
    assert validate_proforma_invoice(_make(valid_until=None)).confidence == 1.0


# ---------------------------------------------------------------- each rule


def test_amount_mismatch_penalised():
    pf = _make(amount_gross=Decimal("200.00"))
    result = validate_proforma_invoice(pf)
    assert result.confidence == pytest.approx(0.80)
    assert any("net+vat" in w for w in result.warnings)


def test_lines_mismatch_penalised():
    pf = _make(lines=[
        PFLine(description="X", quantity=Decimal("1"),
               unit_price=Decimal("50.00"), total=Decimal("50.00")),
    ])
    result = validate_proforma_invoice(pf)
    assert result.confidence == pytest.approx(0.80)


def test_valid_until_before_proforma_date_penalised():
    pf = _make(
        proforma_date=date(2025, 4, 15),
        valid_until=date(2025, 3, 15),
    )
    result = validate_proforma_invoice(pf)
    assert result.confidence == pytest.approx(0.90)
    assert any("Valid-until" in w for w in result.warnings)


def test_bad_vendor_vat_penalised():
    result = validate_proforma_invoice(_make(vendor_vat_id="12345"))
    assert result.confidence == pytest.approx(0.90)
    assert any("VAT ID" in w for w in result.warnings)


def test_missing_vendor_vat_not_penalised():
    assert validate_proforma_invoice(_make(vendor_vat_id=None)).confidence == 1.0


def test_non_standard_vat_rate_penalised():
    pf = _make(vat_rate=Decimal("20.0"))
    result = validate_proforma_invoice(pf)
    assert result.confidence == pytest.approx(0.95)
    assert any("VAT rate" in w for w in result.warnings)


@pytest.mark.parametrize("rate", ["0.0", "5.0", "9.5", "22.0"])
def test_standard_vat_rates_pass(rate: str):
    assert validate_proforma_invoice(_make(vat_rate=Decimal(rate))).confidence == 1.0


# ---------------------------------------------------------------- critical fields


def test_empty_proforma_number_flagged_critical():
    result = validate_proforma_invoice(_make(proforma_number="   "))
    assert "proforma_number" in result.critical_missing
    assert result.confidence == pytest.approx(0.70)
    assert result.needs_review is True


def test_empty_vendor_name_flagged_critical():
    result = validate_proforma_invoice(_make(vendor_name=""))
    assert "vendor_name" in result.critical_missing


def test_empty_customer_name_flagged_critical():
    result = validate_proforma_invoice(_make(customer_name="  "))
    assert "customer_name" in result.critical_missing


def test_zero_gross_flagged_critical():
    pf = _make(
        amount_net=Decimal("0.00"),
        amount_vat=Decimal("0.00"),
        amount_gross=Decimal("0.00"),
        lines=[],
    )
    result = validate_proforma_invoice(pf)
    assert "amount_gross" in result.critical_missing


def test_multiple_critical_fields_cumulative():
    result = validate_proforma_invoice(_make(vendor_name="", proforma_number=""))
    assert len(result.critical_missing) == 2
    assert result.confidence == pytest.approx(0.40)


# ---------------------------------------------------------------- threshold


def test_review_threshold_override():
    pf = _make(amount_gross=Decimal("200.00"))
    assert validate_proforma_invoice(pf).needs_review is False
    assert validate_proforma_invoice(pf, review_threshold=0.85).needs_review is True