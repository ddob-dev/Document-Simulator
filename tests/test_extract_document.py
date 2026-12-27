"""Tests for unified extract_document() interface (v1.3 step 6)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from invoicebot.extractors import (
    ContractResult,
    DocumentResult,
    LLMExtractionError,
    LLMResult,
    extract_contract,
    extract_document,
    extract_invoice,
)
from invoicebot.extractors import llm_extractor
from invoicebot.models import (
    Contract,
    CreditNote,
    DeliveryNote,
    Invoice,
    ProformaInvoice,
    PurchaseOrder,
    Quote,
    Receipt,
)


# ---------------------------------------------------------------- sample data

VALID_INVOICE = {
    "invoice_number": "RAC-2025-0001",
    "invoice_date": "2025-03-15",
    "due_date": "2025-04-15",
    "vendor_name": "ACME Ltd.",
    "vendor_vat_id": "TI12345679",
    "vendor_address": "Slovenska 1, 1000 Ljubljana",
    "vendor_iban": "TI56200001234567891",
    "customer_name": "Customer Inc.",
    "customer_vat_id": "TI87654321",
    "amount_net": "100.00",
    "amount_vat": "22.00",
    "amount_gross": "122.00",
    "vat_rate": "22.0",
    "currency": "EUR",
    "lines": [
        {"description": "Service", "quantity": "1",
         "unit_price": "100.00", "total": "100.00"}
    ],
    "reference": "TI00 123456",
}

VALID_CONTRACT = {
    "contract_number": "CON-2025-0001",
    "contract_date": "2025-03-15",
    "effective_date": "2025-04-01",
    "end_date": "2026-03-31",
    "party_a_name": "ACME Ltd.",
    "party_b_name": "Customer Inc.",
    "contract_value": "12000.00",
    "currency": "EUR",
    "payment_terms": 30,
    "contract_type": "service",
    "key_obligations": ["Monthly reporting"],
    "termination_terms": "30 days written notice",
}

VALID_QUOTE = {
    "quote_number": "QTE-2025-0001",
    "quote_date": "2025-03-15",
    "valid_until": "2025-04-15",
    "vendor_name": "ACME Ltd.",
    "customer_name": "Customer Inc.",
    "amount_net": "100.00",
    "amount_vat": "22.00",
    "amount_gross": "122.00",
    "vat_rate": "22.0",
    "currency": "EUR",
    "lines": [
        {"description": "Service", "quantity": "1",
         "unit_price": "100.00", "total": "100.00"}
    ],
    "terms": "Payment within 30 days",
}

VALID_RECEIPT = {
    "receipt_number": "RCP-2025-0001",
    "receipt_date": "2025-03-15",
    "payer_name": "John Doe",
    "payee_name": "ACME Ltd.",
    "payee_vat_id": "TI12345679",
    "amount": "122.00",
    "currency": "EUR",
    "payment_method": "card",
    "reference": "RAC-2024-0042",
}

VALID_CREDIT_NOTE = {
    "credit_number": "CRN-2025-0001",
    "credit_date": "2025-03-15",
    "vendor_name": "ACME Ltd.",
    "customer_name": "Customer Inc.",
    "amount_net": "100.00",
    "amount_vat": "22.00",
    "amount_gross": "122.00",
    "vat_rate": "22.0",
    "currency": "EUR",
    "original_invoice_number": "RAC-2024-0042",
    "reason": "return",
    "lines": [
        {"description": "Returned goods", "quantity": "1",
         "unit_price": "100.00", "total": "100.00"}
    ],
}

VALID_PURCHASE_ORDER = {
    "po_number": "PO-2025-0001",
    "po_date": "2025-03-15",
    "delivery_date": "2025-04-15",
    "supplier_name": "Supplier Co.",
    "supplier_vat_id": "TI12345678",
    "supplier_address": "Slovenska 1, 1000 Ljubljana",
    "buyer_name": "Buyer Inc.",
    "buyer_vat_id": "TI87654321",
    "buyer_address": "Prešernova 5, 2000 Maribor",
    "amount_net": "100.00",
    "amount_vat": "22.00",
    "amount_gross": "122.00",
    "vat_rate": "22.0",
    "currency": "EUR",
    "lines": [
        {"description": "Widget", "quantity": "10",
         "unit_price": "10.00", "total": "100.00"}
    ],
    "terms": "Net 30",
    "reference": "RAC-2024-0042",
}

VALID_DELIVERY_NOTE = {
    "dn_number": "DN-2025-0001",
    "dn_date": "2025-03-15",
    "delivery_date": "2025-03-16",
    "vendor_name": "Vendor Co.",
    "vendor_vat_id": "TI12345678",
    "vendor_address": "Slovenska 1, 1000 Ljubljana",
    "customer_name": "Customer Inc.",
    "customer_vat_id": "TI87654321",
    "customer_address": "Prešernova 5, 2000 Maribor",
    "reference": "PO-2025-0042",
    "lines": [
        {"description": "Widget", "quantity": "5", "unit": "pcs"},
    ],
    "notes": "Handle with care",
}

VALID_PROFORMA_INVOICE = {
    "proforma_number": "PF-2025-0001",
    "proforma_date": "2025-03-15",
    "valid_until": "2025-04-15",
    "vendor_name": "Vendor Co.",
    "vendor_vat_id": "TI12345678",
    "vendor_address": "Slovenska 1, 1000 Ljubljana",
    "vendor_iban": "TI56200001234567891",
    "customer_name": "Customer Inc.",
    "customer_vat_id": "TI87654321",
    "customer_address": "Prešernova 5, 2000 Maribor",
    "amount_net": "100.00",
    "amount_vat": "22.00",
    "amount_gross": "122.00",
    "vat_rate": "22.0",
    "currency": "EUR",
    "lines": [
        {"description": "Service", "quantity": "1",
         "unit_price": "100.00", "total": "100.00"}
    ],
    "reference": "RAC-2024-0042",
    "payment_purpose": "Advance payment for order",
    "notes": "Pay before delivery",
}

SAMPLE_TEXT = (
    "Sample document text with enough characters to pass min_text_chars=50. "
    "Invoice or contract or quote, whatever."
)

PAYLOADS = {
    "invoice": (VALID_INVOICE, Invoice),
    "contract": (VALID_CONTRACT, Contract),
    "quote": (VALID_QUOTE, Quote),
    "receipt": (VALID_RECEIPT, Receipt),
    "credit_note": (VALID_CREDIT_NOTE, CreditNote),
    "purchase_order": (VALID_PURCHASE_ORDER, PurchaseOrder),
    "delivery_note": (VALID_DELIVERY_NOTE, DeliveryNote),
    "proforma_invoice": (VALID_PROFORMA_INVOICE, ProformaInvoice),
}


# ---------------------------------------------------------------- fixtures


@pytest.fixture()
def ollama_up(monkeypatch):
    monkeypatch.setattr(
        llm_extractor, "is_ollama_available", lambda *a, **kw: True
    )


@pytest.fixture()
def prompt_files(tmp_path: Path, monkeypatch):
    """Create minimal prompt files for all 5 doc types in tmp_path.

    Also monkeypatches cwd to tmp_path so relative prompt paths resolve here.
    """
    monkeypatch.chdir(tmp_path)
    prompts_dir = tmp_path / "config" / "prompts"
    prompts_dir.mkdir(parents=True)
    for dt in (
        "invoice", "contract", "quote", "receipt", "credit_note",
        "purchase_order", "delivery_note", "proforma_invoice",
        ):
        (prompts_dir / f"{dt}_v1.0.txt").write_text(
            f"Extract {dt} from: {{{dt}_text}}\nJSON:",
            encoding="utf-8",
        )
        (prompts_dir / f"{dt}_simple.txt").write_text(
            f"Simple {dt}: {{{dt}_text}}\nJSON:",
            encoding="utf-8",
        )
    return prompts_dir


# ---------------------------------------------------------------- unified interface – per type


@pytest.mark.parametrize("doc_type", list(PAYLOADS.keys()))
def test_extract_document_returns_correct_type(
    monkeypatch, ollama_up, prompt_files, doc_type,
):
    """extract_document(doc_type=X) returns DocumentResult with correct model."""
    payload, expected_model = PAYLOADS[doc_type]

    monkeypatch.setattr(
        llm_extractor, "_call_llm",
        lambda *a, **kw: json.dumps(payload),
    )

    result = extract_document(SAMPLE_TEXT, doc_type)

    assert isinstance(result, DocumentResult)
    assert result.doc_type == doc_type
    assert isinstance(result.document, expected_model)
    assert result.retries == 0
    assert result.fallback_used is False
    assert result.temperature == 0.0
    assert result.raw_response.startswith("{")


@pytest.mark.parametrize("doc_type", list(PAYLOADS.keys()))
def test_extract_document_default_prompt_paths(
    monkeypatch, ollama_up, prompt_files, doc_type,
):
    """Default prompt_path resolves to {doc_type}_v1.0.txt, fallback to _simple."""
    payload, _ = PAYLOADS[doc_type]

    loaded_paths: list[str] = []
    original_load = llm_extractor._load_prompt

    def spy_load(path: Path):
        loaded_paths.append(str(path))
        return original_load(path)

    monkeypatch.setattr(llm_extractor, "_load_prompt", spy_load)
    monkeypatch.setattr(
        llm_extractor, "_call_llm",
        lambda *a, **kw: json.dumps(payload),
    )

    result = extract_document(SAMPLE_TEXT, doc_type)

    # First load is main prompt, second is fallback
    assert any(f"{doc_type}_v1.0.txt" in p for p in loaded_paths), (
        f"Expected {doc_type}_v1.0.txt in {loaded_paths}"
    )
    assert any(f"{doc_type}_simple.txt" in p for p in loaded_paths), (
        f"Expected {doc_type}_simple.txt in {loaded_paths}"
    )


def test_unknown_doc_type_raises(ollama_up, prompt_files):
    with pytest.raises(LLMExtractionError, match="Unknown doc_type"):
        extract_document(SAMPLE_TEXT, "bogus_doc_type")  # type: ignore[arg-type]


def test_short_text_raises(ollama_up, prompt_files):
    with pytest.raises(LLMExtractionError, match="too short"):
        extract_document("hi", "invoice")


# ---------------------------------------------------------------- retry + fallback


def test_extract_document_retries_on_invalid_json(
    monkeypatch, ollama_up, prompt_files,
):
    calls = {"n": 0}

    def fake_call(*a, **kw):
        calls["n"] += 1
        if calls["n"] == 1:
            return "not json"
        return json.dumps(VALID_QUOTE)

    monkeypatch.setattr(llm_extractor, "_call_llm", fake_call)

    result = extract_document(SAMPLE_TEXT, "quote")
    assert calls["n"] == 2
    assert result.retries == 1
    assert result.temperature == 0.1


def test_extract_document_falls_back_to_simple_prompt(
    monkeypatch, ollama_up, prompt_files,
):
    calls = {"n": 0}

    def fake_call(llm, system_prompt, user_prompt):
        calls["n"] += 1
        if calls["n"] <= 2:
            return "still broken"
        assert "Simple" in user_prompt
        return json.dumps(VALID_RECEIPT)

    monkeypatch.setattr(llm_extractor, "_call_llm", fake_call)

    result = extract_document(SAMPLE_TEXT, "receipt")
    assert calls["n"] == 3
    assert result.fallback_used is True
    assert result.retries == 2


# ---------------------------------------------------------------- back-compat wrappers


def test_extract_invoice_wrapper_returns_LLMResult(
    monkeypatch, ollama_up, prompt_files,
):
    """extract_invoice still returns LLMResult (same shape as v1.2)."""
    monkeypatch.setattr(
        llm_extractor, "_call_llm",
        lambda *a, **kw: json.dumps(VALID_INVOICE),
    )

    result = extract_invoice(SAMPLE_TEXT)
    assert isinstance(result, LLMResult)
    assert result.invoice.invoice_number == "RAC-2025-0001"
    assert result.raw_response.startswith("{")


def test_extract_contract_wrapper_returns_ContractResult(
    monkeypatch, ollama_up, prompt_files,
):
    """extract_contract still returns ContractResult (same shape as v1.2)."""
    monkeypatch.setattr(
        llm_extractor, "_call_llm",
        lambda *a, **kw: json.dumps(VALID_CONTRACT),
    )

    result = extract_contract(SAMPLE_TEXT)
    assert isinstance(result, ContractResult)
    assert result.contract.contract_number == "CON-2025-0001"


def test_extract_invoice_wrapper_signature_unchanged():
    """The public signature of extract_invoice must still accept all v1.2 kwargs."""
    import inspect

    sig = inspect.signature(extract_invoice)
    params = sig.parameters
    # Must accept these kwargs
    for kw in (
        "base_url", "model", "temperature", "num_ctx", "timeout_s",
        "keep_alive", "prompt_path", "fallback_prompt_path",
        "min_text_chars", "llm",
    ):
        assert kw in params, f"extract_invoice missing kwarg: {kw}"


def test_extract_contract_wrapper_signature_unchanged():
    import inspect

    sig = inspect.signature(extract_contract)
    params = sig.parameters
    for kw in (
        "base_url", "model", "temperature", "num_ctx", "timeout_s",
        "keep_alive", "prompt_path", "fallback_prompt_path",
        "min_text_chars", "llm",
    ):
        assert kw in params, f"extract_contract missing kwarg: {kw}"


# ---------------------------------------------------------------- prompt override in wrapper


def test_extract_invoice_explicit_prompt_path_still_works(
    tmp_path: Path, monkeypatch, ollama_up,
):
    """Wrapper honors explicit prompt_path override (same as v1.2)."""
    monkeypatch.chdir(tmp_path)
    main = tmp_path / "invoice_v1.0.txt"
    main.write_text("Extract: {invoice_text}\nJSON:", encoding="utf-8")
    fb = tmp_path / "invoice_simple.txt"
    fb.write_text("Simple: {invoice_text}\nJSON:", encoding="utf-8")

    monkeypatch.setattr(
        llm_extractor, "_call_llm",
        lambda *a, **kw: json.dumps(VALID_INVOICE),
    )

    result = extract_invoice(
        SAMPLE_TEXT, prompt_path=main, fallback_prompt_path=fb,
    )
    assert result.invoice.invoice_number == "RAC-2025-0001"
    assert result.prompt_version == "invoice_v1.0"  # from main.stem


# ---------------------------------------------------------------- log message format


def test_extract_document_log_contains_doc_type(
    monkeypatch, ollama_up, prompt_files,
):
    """Log message includes doc_type (for debugging audit trail)."""
    log_messages: list[str] = []

    def capture(message):
        log_messages.append(str(message))

    # Capture logger.info calls
    original_info = llm_extractor.logger.info
    monkeypatch.setattr(
        llm_extractor.logger, "info",
        lambda fmt, *args, **kw: log_messages.append(fmt.format(*args)),
    )
    monkeypatch.setattr(
        llm_extractor, "_call_llm",
        lambda *a, **kw: json.dumps(VALID_QUOTE),
    )

    extract_document(SAMPLE_TEXT, "quote")

    assert any("quote" in m for m in log_messages), (
        f"Expected 'quote' in log messages: {log_messages}"
    )
    assert any("QTE-2025-0001" in m for m in log_messages), (
        f"Expected quote_number in log messages: {log_messages}"
    )
