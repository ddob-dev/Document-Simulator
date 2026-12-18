"""Extraction audit record – wraps an Invoice or Contract with pipeline metadata."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from .contract import Contract
from .invoice import Invoice


class ExtractionRecord(BaseModel):
    """Full audit record for one processed document.

    For invoices: ``doc_type="invoice"``, ``invoice`` set, ``contract=None``.
    For contracts: ``doc_type="contract"``, ``contract`` set, ``invoice=None``.

    Backwards compat: v1.1 records without ``doc_type`` are treated as
    ``doc_type="invoice"`` (Pydantic default).
    """

    # Identity
    doc_id: str
    source_path: str
    processed_at: datetime

    # Document type (v1.2+) – additive, defaults to invoice for old records
    doc_type: Literal["invoice", "contract"] = "invoice"

    # Pipeline info
    text_method: Literal["digital", "ocr"]
    text_length: int
    model: str
    prompt_version: str

    # Extracted data – exactly one is populated
    invoice: Invoice | None = None
    contract: Contract | None = None

    # Quality
    confidence: float = Field(ge=0.0, le=1.0)
    warnings: list[str] = Field(default_factory=list)
    needs_review: bool = False

    # Audit
    raw_llm_response: str = ""
    duration_ms: int = 0

    model_config = {"extra": "ignore"}
