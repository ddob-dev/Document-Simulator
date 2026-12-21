"""Credit note data model."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field


class CreditLine(BaseModel):
    """A single line item on a credit note."""

    description: str
    quantity: Decimal | None = None
    unit_price: Decimal | None = None
    total: Decimal

    model_config = {"extra": "ignore"}


class CreditNote(BaseModel):
    """Structured credit note extracted from a PDF.

    Credit note = correction/reversal of an invoice. Similar to Invoice,
    with a reference to the original invoice, a reason, and a VAT rate.
    """

    # Identification
    credit_number: str
    credit_date: date

    # Vendor (issuer of the credit note)
    vendor_name: str
    vendor_vat_id: str | None = None
    vendor_address: str | None = None

    # Customer (recipient of the credit)
    customer_name: str
    customer_vat_id: str | None = None
    customer_address: str | None = None

    # Amounts
    amount_net: Decimal
    amount_vat: Decimal
    amount_gross: Decimal
    vat_rate: Decimal | None = None
    currency: str = "EUR"

    # Reference to the original invoice
    original_invoice_number: str | None = None

    # Reason
    reason: str | None = None   # return, discount, correction, other

    # Line items
    lines: list[CreditLine] = Field(default_factory=list)

    model_config = {"extra": "ignore"}