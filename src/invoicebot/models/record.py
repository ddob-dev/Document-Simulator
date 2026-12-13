"""Extraction audit record – wraps an Invoice with pipeline metadata."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from .invoice import Invoice


class ExtractionRecord(BaseModel):
    """Full audit record for one processed document."""

    # Identity
    doc_id: str
    source_path: str
    processed_at: datetime

    # Pipeline info
    text_method: Literal["digital", "ocr"]
    text_length: int
    model: str
    prompt_version: str

    # Extracted data
    invoice: Invoice

    # Quality
    confidence: float = Field(ge=0.0, le=1.0)
    warnings: list[str] = Field(default_factory=list)
    needs_review: bool = False

    # Audit
    raw_llm_response: str = ""
    duration_ms: int = 0

    model_config = {"extra": "ignore"}