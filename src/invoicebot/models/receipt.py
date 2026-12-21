"""Receipt (proof of payment) data model."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel


class Receipt(BaseModel):
    """Structured receipt extracted from a PDF.

    Receipt = simple proof of payment. No line items.
    ``receipt_number`` is REQUIRED – legally mandated on real receipts.
    """

    # Identification (both required)
    receipt_number: str
    receipt_date: date

    # Parties
    payer_name: str
    payee_name: str
    payee_vat_id: str | None = None

    # Amount
    amount: Decimal
    currency: str = "EUR"

    # Payment info
    payment_method: str | None = None    # cash, card, bank_transfer, ...
    reference: str | None = None         # invoice number being paid

    model_config = {"extra": "ignore"}