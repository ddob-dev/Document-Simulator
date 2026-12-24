"""Delivery Note (DN) data model – logistics document, NO prices."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field


class DNLine(BaseModel):
    """A single line item on a delivery note (no prices).

    Delivery notes describe WHAT was delivered (description, quantity,
    unit) but not how much it costs. Prices live on invoices/quotes/POs.
    """

    description: str
    quantity: Decimal | None = None
    unit: str | None = None    # pcs, kg, box, pallet, ...

    model_config = {"extra": "ignore"}


class DeliveryNote(BaseModel):
    """Structured delivery note extracted from a PDF.

    A delivery note is a **logistics document** confirming goods shipment.
    No monetary amounts – only what was delivered, how much, and in what
    units. There are no ``amount_*`` fields on purpose (design decision).
    """

    # Identification
    dn_number: str
    dn_date: date
    delivery_date: date | None = None

    # Vendor (ships the goods)
    vendor_name: str
    vendor_vat_id: str | None = None
    vendor_address: str | None = None

    # Customer (receives the goods)
    customer_name: str
    customer_vat_id: str | None = None
    customer_address: str | None = None

    # Reference to PO or invoice being delivered
    reference: str | None = None

    # Line items (description + quantity + unit ONLY – no prices!)
    lines: list[DNLine] = Field(default_factory=list)

    # Shipping notes
    notes: str | None = None

    model_config = {"extra": "ignore"}