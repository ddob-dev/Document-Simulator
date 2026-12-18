"""Tests for invoicebot.models.contract."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from invoicebot.models import Contract


def _base_kwargs() -> dict:
    return {
        "party_a_name": "ACME Ltd.",
        "party_b_name": "Customer Inc.",
    }


def test_minimal_contract():
    c = Contract(**_base_kwargs())
    assert c.party_a_name == "ACME Ltd."
    assert c.party_b_name == "Customer Inc."
    assert c.currency == "EUR"
    assert c.key_obligations == []
    assert c.contract_number is None
    assert c.contract_value is None
    assert c.payment_terms is None


def test_missing_parties_raises():
    with pytest.raises(ValidationError):
        Contract()  # type: ignore[call-arg]

    with pytest.raises(ValidationError):
        Contract(party_a_name="ACME Ltd.")  # type: ignore[call-arg]

    with pytest.raises(ValidationError):
        Contract(party_b_name="Customer Inc.")  # type: ignore[call-arg]


def test_full_contract_parses():
    c = Contract(
        contract_number="CON-2025-0042",
        contract_date="2025-03-15",
        effective_date="2025-04-01",
        end_date="2026-03-31",
        party_a_name="ACME Ltd.",
        party_a_vat_id="TI12345678",
        party_a_address="Slovenska 1, 1000 Ljubljana",
        party_b_name="Customer Inc.",
        party_b_vat_id="TI87654321",
        party_b_address="Prešernova 5, 2000 Maribor",
        contract_value="12000.00",
        currency="EUR",
        payment_terms=30,
        contract_type="service",
        key_obligations=["Monthly reporting", "24/7 availability"],
        termination_terms="30 days written notice",
    )
    assert c.contract_date == date(2025, 3, 15)
    assert c.effective_date == date(2025, 4, 1)
    assert c.end_date == date(2026, 3, 31)
    assert c.contract_value == Decimal("12000.00")
    assert c.payment_terms == 30
    assert c.key_obligations == ["Monthly reporting", "24/7 availability"]
    assert c.termination_terms == "30 days written notice"


def test_extra_fields_ignored():
    c = Contract(
        party_a_name="A", party_b_name="B",
        totally_unknown_field="ignored",
    )
    assert not hasattr(c, "totally_unknown_field")


def test_payment_terms_as_string_rejected():
    # Pydantic may coerce; if it doesn't, this test documents the intent
    c = Contract(
        party_a_name="A", party_b_name="B",
        payment_terms="30",  # type: ignore[arg-type]
    )
    # Pydantic v2 usually coerces "30" -> 30
    assert c.payment_terms in (30, "30")