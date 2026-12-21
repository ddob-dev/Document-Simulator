"""Quote (quotation, proposal) data model."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field


class QuoteLine(BaseModel):
    """A single line item on a quote."""

    description: str
    quantity: Decimal | None = None
    unit_price: Decimal | None = None
    total: Decimal

    model_config = {"extra": "ignore"}


class Quote(BaseModel):
    """Structured quote extracted from a PDF.

    Quote = pre-invoice document. Similar to Invoice, with validity date
    and terms. All fields except the critical ones are nullable.
    """

    # Identification
    quote_number: str
    quote_date: date
    valid_until: date | None = None

    # Vendor (issuer)
    vendor_name: str
    vendor_vat_id: str | None = None
    vendor_address: str | None = None

    # Customer (recipient)
    customer_name: str
    customer_vat_id: str | None = None
    customer_address: str | None = None

    # Amounts
    amount_net: Decimal
    amount_vat: Decimal
    amount_gross: Decimal
    vat_rate: Decimal | None = None
    currency: str = "EUR"

    # Line items
    lines: list[QuoteLine] = Field(default_factory=list)

    # Terms
    terms: str | None = None

    model_config = {"extra": "ignore"}