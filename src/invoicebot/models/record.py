"""Extraction audit record – wraps any document type with pipeline metadata."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from .contract import Contract
from .credit_note import CreditNote
from .delivery_note import DeliveryNote
from .invoice import Invoice
from .proforma_invoice import ProformaInvoice
from .purchase_order import PurchaseOrder
from .quote import Quote
from .receipt import Receipt


DocType = Literal[
    "invoice",
    "contract",
    "quote",
    "receipt",
    "credit_note",
    "purchase_order",
    "delivery_note",
    "proforma_invoice",
]


class ExtractionRecord(BaseModel):
    """Full audit record for one processed document.

    Exactly one of the payload fields is populated, matching ``doc_type``.

    Backwards compat: v1.1 records without ``doc_type`` are treated as
    ``doc_type="invoice"``. Records without the new fields (``quote``,
    ``receipt``, ``credit_note``, ``purchase_order``, ``delivery_note``,
    ``proforma_invoice``) default to ``None``.
    """

    # Identity
    doc_id: str
    source_path: str
    processed_at: datetime

    # Document type (v1.2+; extended in v1.3 to 5 types, v1.4 to 8)
    doc_type: DocType = "invoice"

    # Pipeline info
    text_method: Literal["digital", "ocr"]
    text_length: int
    model: str
    prompt_version: str

    # Extracted data – exactly one is populated
    invoice: Invoice | None = None
    contract: Contract | None = None
    quote: Quote | None = None
    receipt: Receipt | None = None
    credit_note: CreditNote | None = None
    purchase_order: PurchaseOrder | None = None    # v1.4
    delivery_note: DeliveryNote | None = None      # v1.4
    proforma_invoice: ProformaInvoice | None = None  # v1.4

    # Quality
    confidence: float = Field(ge=0.0, le=1.0)
    warnings: list[str] = Field(default_factory=list)
    needs_review: bool = False

    # Audit
    raw_llm_response: str = ""
    duration_ms: int = 0

    model_config = {"extra": "ignore"}
