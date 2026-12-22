"""Tests for prompt files and _render_prompt (v1.3 step 2)."""

from __future__ import annotations

from pathlib import Path

import pytest

from invoicebot.extractors.llm_extractor import _render_prompt

PROMPTS_DIR = Path("config/prompts")

# All 10 prompt files (5 doc types × 2 variants)
PROMPT_FILES = [
    "invoice_v1.0.txt",
    "invoice_simple.txt",
    "contract_v1.0.txt",
    "contract_simple.txt",
    "quote_v1.0.txt",
    "quote_simple.txt",
    "receipt_v1.0.txt",
    "receipt_simple.txt",
    "credit_note_v1.0.txt",
    "credit_note_simple.txt",
]

DOC_TYPES = ["invoice", "contract", "quote", "receipt", "credit_note"]


# ---------------------------------------------------------------- all prompts exist


@pytest.mark.parametrize("filename", PROMPT_FILES)
def test_prompt_file_exists(filename: str):
    path = PROMPTS_DIR / filename
    assert path.exists(), f"Missing prompt: {path}"


@pytest.mark.parametrize("filename", PROMPT_FILES)
def test_prompt_not_empty(filename: str):
    path = PROMPTS_DIR / filename
    content = path.read_text(encoding="utf-8")
    assert len(content) > 50, f"{filename} is too short ({len(content)} chars)"

# size limit increase
@pytest.mark.parametrize("filename", PROMPT_FILES)
def test_prompt_size_under_limit(filename: str):
    """Prompts must be ≤ 3500 chars (contract prompt is 2728, works 100%)."""
    path = PROMPTS_DIR / filename
    content = path.read_text(encoding="utf-8")
    assert len(content) <= 3500, (
        f"{filename} is {len(content)} chars (max 3500)"
    )


# ---------------------------------------------------------------- placeholder check


@pytest.mark.parametrize("doc_type", DOC_TYPES)
def test_main_prompt_has_placeholder(doc_type: str):
    path = PROMPTS_DIR / f"{doc_type}_v1.0.txt"
    content = path.read_text(encoding="utf-8")
    assert f"{{{doc_type}_text}}" in content, (
        f"{path.name} must contain {{{doc_type}_text}}"
    )


@pytest.mark.parametrize("doc_type", DOC_TYPES)
def test_simple_prompt_has_placeholder(doc_type: str):
    path = PROMPTS_DIR / f"{doc_type}_simple.txt"
    content = path.read_text(encoding="utf-8")
    assert f"{{{doc_type}_text}}" in content, (
        f"{path.name} must contain {{{doc_type}_text}}"
    )


# ---------------------------------------------------------------- no baked-in example values

# Exempt invoice from this check; only newer prompts (contract, quote,
# receipt, credit_note) must be clean of copyable examples.
_COPYABLE_CHECK_DOC_TYPES = ["contract", "quote", "receipt", "credit_note"]


@pytest.mark.parametrize("doc_type", _COPYABLE_CHECK_DOC_TYPES)
def test_prompt_no_copyable_example_values(doc_type: str):
    """Newer prompts (v1.2+) must not contain specific company names /
    addresses that the model could copy. (Learned from v1.2 contract bug.)"""
    path = PROMPTS_DIR / f"{doc_type}_v1.0.txt"
    content = path.read_text(encoding="utf-8")
    forbidden = [
        "ACME Ltd.", "Customer Inc.",
        "Tech Solutions Inc.", "123 Tech Street",
    ]
    for val in forbidden:
        assert val not in content, (
            f"{path.name} contains copyable example value: {val!r}"
        )


# ---------------------------------------------------------------- _render_prompt


@pytest.mark.parametrize("doc_type", DOC_TYPES)
def test_render_prompt_substitutes_type_placeholder(doc_type: str):
    template = f"Before {{{doc_type}_text}} after"
    result = _render_prompt(template, "SAMPLE")
    assert result == "Before SAMPLE after"


def test_render_prompt_substitutes_generic_placeholder():
    template = "Before {text} after"
    result = _render_prompt(template, "SAMPLE")
    assert result == "Before SAMPLE after"


def test_render_prompt_multiple_placeholders_all_replaced():
    template = "{invoice_text} / {contract_text} / {quote_text} / {receipt_text} / {credit_note_text}"
    result = _render_prompt(template, "X")
    assert result == "X / X / X / X / X"


def test_render_prompt_no_placeholder_unchanged():
    template = "No placeholder here"
    result = _render_prompt(template, "SAMPLE")
    assert result == "No placeholder here"


def test_render_prompt_real_quote_prompt():
    """Load actual quote prompt, substitute, verify placeholder gone."""
    content = (PROMPTS_DIR / "quote_v1.0.txt").read_text(encoding="utf-8")
    assert "{quote_text}" in content
    rendered = _render_prompt(content, "FAKE QUOTE TEXT")
    assert "{quote_text}" not in rendered
    assert "FAKE QUOTE TEXT" in rendered


def test_render_prompt_real_receipt_prompt():
    content = (PROMPTS_DIR / "receipt_v1.0.txt").read_text(encoding="utf-8")
    rendered = _render_prompt(content, "FAKE RECEIPT TEXT")
    assert "{receipt_text}" not in rendered
    assert "FAKE RECEIPT TEXT" in rendered


def test_render_prompt_real_credit_note_prompt():
    content = (PROMPTS_DIR / "credit_note_v1.0.txt").read_text(encoding="utf-8")
    rendered = _render_prompt(content, "FAKE CREDIT NOTE TEXT")
    assert "{credit_note_text}" not in rendered
    assert "FAKE CREDIT NOTE TEXT" in rendered


# ---------------------------------------------------------------- required-field markers


def test_quote_prompt_marks_critical_fields():
    """Quote prompt must mention the 5 critical fields."""
    content = (PROMPTS_DIR / "quote_v1.0.txt").read_text(encoding="utf-8")
    for field in ("quote_number", "quote_date", "vendor_name",
                  "customer_name", "amount_gross"):
        assert field in content, f"quote prompt missing field: {field}"


def test_receipt_prompt_marks_receipt_number_required():
    """Receipt number is legally required – prompt must stress this."""
    content = (PROMPTS_DIR / "receipt_v1.0.txt").read_text(encoding="utf-8")
    assert "receipt_number" in content
    assert "REQUIRED" in content, "receipt prompt must mark fields as REQUIRED"


def test_credit_note_prompt_has_reason_and_original_invoice():
    content = (PROMPTS_DIR / "credit_note_v1.0.txt").read_text(encoding="utf-8")
    assert "original_invoice_number" in content
    assert "reason" in content
    assert "vat_rate" in content