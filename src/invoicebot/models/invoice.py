"""Invoice data model."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field


class InvoiceLine(BaseModel):
    """A single line item on an invoice."""

    description: str
    quantity: Decimal | None = None
    unit_price: Decimal | None = None
    total: Decimal

    model_config = {"extra": "ignore"}


class Invoice(BaseModel):
    """Structured invoice extracted from a PDF."""

    # Identification
    invoice_number: str
    invoice_date: date
    due_date: date | None = None

    # Vendor (supplier)
    vendor_name: str
    vendor_vat_id: str | None = None
    vendor_address: str | None = None
    vendor_iban: str | None = None

    # Customer (buyer)
    customer_name: str | None = None
    customer_vat_id: str | None = None

    # Amounts
    amount_net: Decimal
    amount_vat: Decimal
    amount_gross: Decimal
    vat_rate: Decimal | None = None
    currency: str = "EUR"

    # Line items
    lines: list[InvoiceLine] = Field(default_factory=list)

    # Other
    reference: str | None = None
    payment_purpose: str | None = None
    notes: str | None = None

    model_config = {"extra": "ignore"}