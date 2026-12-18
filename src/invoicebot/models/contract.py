"""Contract data model."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field


class Contract(BaseModel):
    """Structured contract extracted from a PDF.

    Only ``party_a_name`` and ``party_b_name`` are strictly required –
    they are the essential identifiers. All other fields are nullable so
    the LLM never "invents" data: missing values stay None.
    """

    # Identification
    contract_number: str | None = None
    contract_date: date | None = None
    effective_date: date | None = None
    end_date: date | None = None

    # Party A (supplier / contractor)
    party_a_name: str
    party_a_vat_id: str | None = None
    party_a_address: str | None = None

    # Party B (customer / client)
    party_b_name: str
    party_b_vat_id: str | None = None
    party_b_address: str | None = None

    # Value
    contract_value: Decimal | None = None
    currency: str = "EUR"
    payment_terms: int | None = None    # days

    # Type & terms
    contract_type: str | None = None
    key_obligations: list[str] = Field(default_factory=list)
    termination_terms: str | None = None

    model_config = {"extra": "ignore"}