"""Pro-forma Invoice (PF) data model."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field


class PFLine(BaseModel):
    """A single line item on a pro-forma invoice."""

    description: str
    quantity: Decimal | None = None
    unit_price: Decimal | None = None
    total: Decimal

    model_config = {"extra": "ignore"}


class ProformaInvoice(BaseModel):
    """Structured pro-forma invoice extracted from a PDF.

    A pro-forma invoice is a **request for payment before goods/services
    are delivered**. Similar to a regular invoice with a validity date,
    but issued before the actual invoice.

    Unlike a regular invoice, pro-forma does not create tax liability in
    most jurisdictions – it's a pre-invoice payment request.
    """

    # Identification
    proforma_number: str
    proforma_date: date
    valid_until: date | None = None

    # Vendor (issuer)
    vendor_name: str
    vendor_vat_id: str | None = None
    vendor_address: str | None = None
    vendor_iban: str | None = None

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
    lines: list[PFLine] = Field(default_factory=list)

    # Other
    reference: str | None = None
    payment_purpose: str | None = None
    notes: str | None = None

    model_config = {"extra": "ignore"}