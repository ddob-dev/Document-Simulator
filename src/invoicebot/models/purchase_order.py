"""Purchase Order (PO) data model."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field


class POLine(BaseModel):
    """A single line item on a purchase order."""

    description: str
    quantity: Decimal | None = None
    unit_price: Decimal | None = None
    total: Decimal

    model_config = {"extra": "ignore"}


class PurchaseOrder(BaseModel):
    """Structured purchase order extracted from a PDF.

    A B2B purchase order is issued by a **buyer** to a **supplier**.
    Similar to Quote but roles are reversed: buyer issues, supplier receives.
    """

    # Identification
    po_number: str
    po_date: date
    delivery_date: date | None = None

    # Supplier (receives the PO – the vendor)
    supplier_name: str
    supplier_vat_id: str | None = None
    supplier_address: str | None = None

    # Buyer (issuer of the PO – our customer)
    buyer_name: str
    buyer_vat_id: str | None = None
    buyer_address: str | None = None

    # Amounts
    amount_net: Decimal
    amount_vat: Decimal
    amount_gross: Decimal
    vat_rate: Decimal | None = None
    currency: str = "EUR"

    # Line items
    lines: list[POLine] = Field(default_factory=list)

    # Terms
    terms: str | None = None
    reference: str | None = None

    model_config = {"extra": "ignore"}