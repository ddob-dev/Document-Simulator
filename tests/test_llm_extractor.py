"""Tests for invoicebot.extractors.llm_extractor."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from invoicebot.extractors import (
    LLMExtractionError,
    OllamaUnavailableError,
    extract_invoice,
    has_model,
    is_ollama_available,
)
from invoicebot.extractors import llm_extractor


# ---------------------------------------------------------------- fixtures


VALID_INVOICE = {
    "invoice_number": "RAC-2025-0001",
    "invoice_date": "2025-03-15",
    "due_date": "2025-04-15",
    "vendor_name": "ACME d.o.o.",
    "vendor_vat_id": "TI12345679",
    "vendor_address": "Slovenska cesta 1, 1000 Ljubljana",
    "vendor_iban": "TI56200001234567891",
    "customer_name": "Kupec d.d.",
    "customer_vat_id": "TI87654321",
    "amount_net": "100.00",
    "amount_vat": "22.00",
    "amount_gross": "122.00",
    "vat_rate": "22.0",
    "currency": "EUR",
    "lines": [
        {"description": "Svetovanje", "quantity": "1", "unit_price": "100.00", "total": "100.00"}
    ],
    "reference": "SI00 123456",
    "payment_purpose": "Plačilo računa RAC-2025-0001",
    "notes": None,
}

SAMPLE_TEXT = (
    "RAČUN RAC-2025-0001\n"
    "Datum: 15. 3. 2025\n"
    "Dobavitelj: ACME d.o.o., SI12345679\n"
    "Kupec: Kupec d.d.\n"
    "Neto: 100,00 EUR\nDDV 22%: 22,00 EUR\nSkupaj: 122,00 EUR\n"
)


@pytest.fixture()
def prompts(tmp_path: Path) -> tuple[Path, Path]:
    main = tmp_path / "invoice_v1.0.txt"
    main.write_text("Ekstrahiraj: {invoice_text}\nJSON:", encoding="utf-8")
    fb = tmp_path / "invoice_simple.txt"
    fb.write_text("Simple: {invoice_text}\nJSON:", encoding="utf-8")
    return main, fb


@pytest.fixture()
def ollama_up(monkeypatch):
    """Pretend Ollama is running and model exists."""
    monkeypatch.setattr(llm_extractor, "is_ollama_available", lambda *a, **kw: True)


# ---------------------------------------------------------------- unit tests (no real Ollama)


def test_short_text_raises():
    with pytest.raises(LLMExtractionError, match="too short"):
        extract_invoice("hi", min_text_chars=50)


def test_ollama_unavailable_raises(monkeypatch, prompts):
    monkeypatch.setattr(llm_extractor, "is_ollama_available", lambda *a, **kw: False)
    main, fb = prompts
    with pytest.raises(OllamaUnavailableError):
        extract_invoice(
            SAMPLE_TEXT, prompt_path=main, fallback_prompt_path=fb,
        )


def test_missing_prompt_raises(monkeypatch, prompts, tmp_path):
    monkeypatch.setattr(llm_extractor, "is_ollama_available", lambda *a, **kw: True)
    _, fb = prompts
    missing = tmp_path / "nope.txt"
    with pytest.raises(LLMExtractionError, match="not found"):
        extract_invoice(SAMPLE_TEXT, prompt_path=missing, fallback_prompt_path=fb)


def test_successful_extraction(monkeypatch, prompts, ollama_up):
    main, fb = prompts

    monkeypatch.setattr(
        llm_extractor, "_call_llm",
        lambda *args, **kw: json.dumps(VALID_INVOICE),
    )

    result = extract_invoice(
        SAMPLE_TEXT, prompt_path=main, fallback_prompt_path=fb,
    )
    assert result.invoice.invoice_number == "RAC-2025-0001"
    assert str(result.invoice.amount_gross) == "122.00"
    assert result.retries == 0
    assert result.fallback_used is False
    assert result.raw_response.startswith("{")


def test_markdown_fence_stripped(monkeypatch, prompts, ollama_up):
    main, fb = prompts
    fenced = "```json\n" + json.dumps(VALID_INVOICE) + "\n```"
    monkeypatch.setattr(llm_extractor, "_call_llm", lambda *a, **kw: fenced)

    result = extract_invoice(SAMPLE_TEXT, prompt_path=main, fallback_prompt_path=fb)
    assert result.invoice.invoice_number == "RAC-2025-0001"


def test_retry_on_invalid_json(monkeypatch, prompts, ollama_up):
    """First call returns garbage, second returns valid JSON."""
    main, fb = prompts
    calls = {"n": 0}

    def fake_call(*args, **kw):
        calls["n"] += 1
        if calls["n"] == 1:
            return "not json at all"
        return json.dumps(VALID_INVOICE)

    monkeypatch.setattr(llm_extractor, "_call_llm", fake_call)

    result = extract_invoice(SAMPLE_TEXT, prompt_path=main, fallback_prompt_path=fb)
    assert calls["n"] == 2
    assert result.retries == 1
    assert result.temperature == 0.1


def test_fallback_prompt_used(monkeypatch, prompts, ollama_up):
    """Both main attempts fail; fallback prompt succeeds."""
    main, fb = prompts
    calls = {"n": 0}

    def fake_call(llm, system_prompt, user_prompt):
        calls["n"] += 1
        if calls["n"] <= 2:
            return "still broken"
        assert "Simple" in user_prompt  # fallback prompt marker
        return json.dumps(VALID_INVOICE)

    monkeypatch.setattr(llm_extractor, "_call_llm", fake_call)

    result = extract_invoice(SAMPLE_TEXT, prompt_path=main, fallback_prompt_path=fb)
    assert calls["n"] == 3
    assert result.fallback_used is True
    assert result.retries == 2


def test_all_attempts_fail(monkeypatch, prompts, ollama_up):
    main, fb = prompts
    monkeypatch.setattr(llm_extractor, "_call_llm", lambda *a, **kw: "not json")

    with pytest.raises(LLMExtractionError, match="failed after"):
        extract_invoice(SAMPLE_TEXT, prompt_path=main, fallback_prompt_path=fb)


def test_invalid_invoice_fields_trigger_retry(monkeypatch, prompts, ollama_up):
    """JSON parses but is missing required fields → retry."""
    main, fb = prompts
    bad_invoice = {"invoice_number": "X"}  # missing invoice_date, vendor_name, amounts
    calls = {"n": 0}

    def fake_call(*a, **kw):
        calls["n"] += 1
        return json.dumps(VALID_INVOICE if calls["n"] >= 2 else bad_invoice)

    monkeypatch.setattr(llm_extractor, "_call_llm", fake_call)

    result = extract_invoice(SAMPLE_TEXT, prompt_path=main, fallback_prompt_path=fb)
    assert calls["n"] == 2
    assert result.retries == 1


# ---------------------------------------------------------------- integration (requires Ollama)


def _ollama_ready() -> bool:
    return is_ollama_available() and has_model("qwen2.5:7b")


requires_ollama = pytest.mark.skipif(
    not _ollama_ready(),
    reason="Ollama + qwen2.5:7b not available",
)


@requires_ollama
def test_real_extraction_with_ollama():
    """End-to-end: real Ollama + real prompt files from project config."""
    from invoicebot.simulator import generate
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        generate(count=1, out_dir=tmp_path / "sim", seed=42)
        gt = json.loads(
            next((tmp_path / "sim" / "ground_truth").glob("*.json")).read_text(encoding="utf-8")
        )

        # Use project config prompts
        result = extract_invoice(
            SAMPLE_TEXT,
            prompt_path=Path("config/prompts/invoice_v1.0.txt"),
            fallback_prompt_path=Path("config/prompts/invoice_simple.txt"),
            timeout_s=180,
        )
        assert result.invoice.invoice_number
        assert result.invoice.amount_gross > 0
        assert result.duration_ms > 100
        assert result.model == "qwen2.5:7b"



# ---------------------------------------------------------------- contract extraction (A3)


VALID_CONTRACT = {
    "contract_number": "CON-2025-0042",
    "contract_date": "2025-03-15",
    "effective_date": "2025-04-01",
    "end_date": "2026-03-31",
    "party_a_name": "ACME Ltd.",
    "party_a_vat_id": "TI12345678",
    "party_a_address": "Slovenska 1, 1000 Ljubljana",
    "party_b_name": "Customer Inc.",
    "party_b_vat_id": "TI87654321",
    "party_b_address": "Prešernova 5, 2000 Maribor",
    "contract_value": "12000.00",
    "currency": "EUR",
    "payment_terms": 30,
    "contract_type": "service",
    "key_obligations": ["Monthly reporting", "24/7 availability"],
    "termination_terms": "30 days written notice",
}

SAMPLE_CONTRACT_TEXT = (
    "CONTRACT CON-2025-0042\n"
    "Party A: ACME Ltd.\n"
    "Party B: Customer Inc.\n"
    "Value: 12,000.00 EUR\n"
)


def test_extract_contract_success(monkeypatch, prompts, ollama_up, tmp_path):
    """extract_contract parses valid JSON into a Contract."""
    from invoicebot.extractors.llm_extractor import extract_contract

    monkeypatch.setattr(
        llm_extractor, "_call_llm",
        lambda *a, **kw: json.dumps(VALID_CONTRACT),
    )

    # Need contract prompt files (create simple ones in tmp_path)
    main = tmp_path / "contract_v1.0.txt"
    main.write_text("Extract: {contract_text}\nJSON:", encoding="utf-8")
    fb = tmp_path / "contract_simple.txt"
    fb.write_text("Simple: {contract_text}\nJSON:", encoding="utf-8")

    result = extract_contract(
        SAMPLE_CONTRACT_TEXT,
        prompt_path=main,
        fallback_prompt_path=fb,
    )

    assert result.contract.contract_number == "CON-2025-0042"
    assert result.contract.party_a_name == "ACME Ltd."
    assert result.contract.party_b_name == "Customer Inc."
    assert result.contract.payment_terms == 30
    assert result.retries == 0
    assert result.fallback_used is False


def test_extract_contract_retry_on_invalid_json(monkeypatch, ollama_up, tmp_path):
    from invoicebot.extractors.llm_extractor import extract_contract

    main = tmp_path / "contract_v1.0.txt"
    main.write_text("Extract: {contract_text}", encoding="utf-8")
    fb = tmp_path / "contract_simple.txt"
    fb.write_text("Simple: {contract_text}", encoding="utf-8")

    calls = {"n": 0}

    def fake_call(*a, **kw):
        calls["n"] += 1
        if calls["n"] == 1:
            return "not valid json"
        return json.dumps(VALID_CONTRACT)

    monkeypatch.setattr(llm_extractor, "_call_llm", fake_call)

    result = extract_contract(
        SAMPLE_CONTRACT_TEXT, prompt_path=main, fallback_prompt_path=fb,
    )
    assert calls["n"] == 2
    assert result.retries == 1


def test_extract_contract_short_text_raises(tmp_path):
    from invoicebot.extractors import llm_extractor
    from invoicebot.extractors.llm_extractor import extract_contract

    with pytest.raises(llm_extractor.LLMExtractionError, match="too short"):
        extract_contract("short", min_text_chars=50)