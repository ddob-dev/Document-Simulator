"""Tests for invoicebot.models."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from invoicebot.models import ExtractionRecord, Invoice, InvoiceLine


def _invoice_dict() -> dict:
    return {
        "invoice_number": "RAC-2025-0001",
        "invoice_date": "2025-03-15",
        "due_date": "2025-04-15",
        "vendor_name": "ACME d.o.o.",
        "vendor_vat_id": "SI12345679",
        "vendor_iban": "SI56200001234567891",
        "customer_name": "Kupec d.d.",
        "amount_net": "100.00",
        "amount_vat": "22.00",
        "amount_gross": "122.00",
        "vat_rate": "22.00",
        "currency": "EUR",
        "lines": [
            {"description": "Storitev", "quantity": "1", "unit_price": "100.00", "total": "100.00"},
        ],
    }


def test_invoice_parses_from_dict():
    inv = Invoice(**_invoice_dict())
    assert isinstance(inv.invoice_date, date)
    assert inv.invoice_date == date(2025, 3, 15)
    assert inv.amount_gross == Decimal("122.00")
    assert len(inv.lines) == 1
    assert inv.lines[0].total == Decimal("100.00")
    assert inv.currency == "EUR"


def test_invoice_requires_critical_fields():
    with pytest.raises(ValidationError):
        Invoice()  # type: ignore[call-arg]


def test_extraction_record_validates_confidence():
    payload = {
        "doc_id": "abc123",
        "source_path": "inbox/x.pdf",
        "processed_at": datetime(2025, 3, 15, 10, 0),
        "text_method": "digital",
        "text_length": 500,
        "model": "qwen2.5:7b",
        "prompt_version": "v1.0",
        "invoice": _invoice_dict(),
        "confidence": 0.92,
        "warnings": [],
        "needs_review": False,
        "raw_llm_response": "{}",
        "duration_ms": 1234,
    }
    rec = ExtractionRecord(**payload)
    assert rec.confidence == 0.92
    assert rec.invoice.invoice_number == "RAC-2025-0001"


def test_extraction_record_confidence_out_of_range():
    payload = {
        "doc_id": "a", "source_path": "b", "processed_at": datetime.now(),
        "text_method": "ocr", "text_length": 100, "model": "m",
        "prompt_version": "v1", "invoice": _invoice_dict(),
        "confidence": 1.5,
    }
    with pytest.raises(ValidationError):
        ExtractionRecord(**payload)