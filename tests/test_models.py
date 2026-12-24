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



# ====================================================================
# v1.3 – ExtractionRecord extension (multi-type support)
# ====================================================================


def test_extraction_record_v1_1_record_still_loads():
    """Old v1.1 record without doc_type defaults to 'invoice'."""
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
    }
    rec = ExtractionRecord(**payload)
    assert rec.doc_type == "invoice"  # default
    assert rec.invoice is not None
    assert rec.contract is None
    assert rec.quote is None
    assert rec.receipt is None
    assert rec.credit_note is None


def test_extraction_record_new_fields_optional():
    """v1.3 fields (quote/receipt/credit_note) all default to None."""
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
    }
    rec = ExtractionRecord(**payload)
    assert rec.quote is None
    assert rec.receipt is None
    assert rec.credit_note is None


def test_extraction_record_accepts_new_doc_types():
    """doc_type Literal accepts all 5 types."""
    for dt in ("invoice", "contract", "quote", "receipt", "credit_note"):
        payload = {
            "doc_id": "abc123",
            "source_path": "inbox/x.pdf",
            "processed_at": datetime(2025, 3, 15, 10, 0),
            "doc_type": dt,
            "text_method": "digital",
            "text_length": 500,
            "model": "qwen2.5:7b",
            "prompt_version": "v1.0",
            "confidence": 0.92,
        }
        rec = ExtractionRecord(**payload)
        assert rec.doc_type == dt


def test_extraction_record_rejects_unknown_doc_type():
    """doc_type Literal rejects unknown types."""
    payload = {
        "doc_id": "abc123",
        "source_path": "inbox/x.pdf",
        "processed_at": datetime(2025, 3, 15, 10, 0),
        "doc_type": "purchase_order",  # not in Literal
        "text_method": "digital",
        "text_length": 500,
        "model": "qwen2.5:7b",
        "prompt_version": "v1.0",
        "confidence": 0.92,
    }
    with pytest.raises(ValidationError):
        ExtractionRecord(**payload)



# ====================================================================
# v1.4 – ExtractionRecord extension (8 types)
# ====================================================================


def test_extraction_record_v1_3_record_still_loads():
    """v1.3 record without new fields defaults them to None."""
    payload = {
        "doc_id": "abc123",
        "source_path": "inbox/x.pdf",
        "processed_at": datetime(2025, 3, 15, 10, 0),
        "doc_type": "invoice",
        "text_method": "digital",
        "text_length": 500,
        "model": "qwen2.5:7b",
        "prompt_version": "v1.0",
        "invoice": _invoice_dict(),
        "confidence": 0.92,
    }
    rec = ExtractionRecord(**payload)
    assert rec.purchase_order is None
    assert rec.delivery_note is None
    assert rec.proforma_invoice is None


def test_extraction_record_accepts_8_doc_types():
    """DocType Literal accepts all 8 types."""
    for dt in (
        "invoice", "contract", "quote", "receipt", "credit_note",
        "purchase_order", "delivery_note", "proforma_invoice",
    ):
        payload = {
            "doc_id": "abc123",
            "source_path": "inbox/x.pdf",
            "processed_at": datetime(2025, 3, 15, 10, 0),
            "doc_type": dt,
            "text_method": "digital",
            "text_length": 500,
            "model": "qwen2.5:7b",
            "prompt_version": "v1.0",
            "confidence": 0.92,
        }
        rec = ExtractionRecord(**payload)
        assert rec.doc_type == dt


def test_extraction_record_rejects_unknown_doc_type():
    """DocType Literal rejects unknown types."""
    payload = {
        "doc_id": "abc123",
        "source_path": "inbox/x.pdf",
        "processed_at": datetime(2025, 3, 15, 10, 0),
        "doc_type": "custom_type_not_in_literal",
        "text_method": "digital",
        "text_length": 500,
        "model": "qwen2.5:7b",
        "prompt_version": "v1.0",
        "confidence": 0.92,
    }
    with pytest.raises(ValidationError):
        ExtractionRecord(**payload)


def test_extraction_record_new_v1_4_fields_optional():
    """New v1.4 fields all default to None."""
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
    }
    rec = ExtractionRecord(**payload)
    assert rec.purchase_order is None
    assert rec.delivery_note is None
    assert rec.proforma_invoice is None
