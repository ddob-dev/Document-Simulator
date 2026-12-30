"""Tests for multi-class document classifier (v1.3 step 5)."""

from __future__ import annotations

from pathlib import Path

import pytest

from invoicebot.extractors import classify_document


# ---------------------------------------------------------------- sample texts (synthetic, English)

SAMPLE_INVOICE = """
INVOICE
Invoice number: RAC-2024-0001
Issue date: 24. 1. 2024
Due date: 8. 2. 2024
VAT ID: TI12345678
Description    Quantity    Unit price    Total
Consulting     18          389.27 EUR    7,006.86 EUR
Net:              34,965.84 EUR
VAT (22%):         7,692.48 EUR
Total due:        42,658.32 EUR
Reference: TI00 319684
"""

SAMPLE_CONTRACT = """
CONTRACT
Contract number: CON-2024-0001
Contract date: 24. 1. 2024
Effective date: 8. 2. 2024
End date: 8. 2. 2026
Contract type: service
Party A (Supplier):
Name: ACME Ltd.
VAT ID: TI12345678
Party B (Customer):
Name: Customer Inc.
VAT ID: TI87654321
Contract Value
Contract value: 12,000.00 EUR
Currency: EUR
Payment terms: 30 days
Key Obligations
• Monthly reporting
• Availability 24/7
Termination Terms
30 days written notice
Signatures
"""

SAMPLE_QUOTE = """
QUOTATION
Quote number: QTE-2024-0001
Quote date: 24. 1. 2024
Valid until: 8. 2. 2024
Vendor: ACME Ltd.
Customer: Customer Inc.
Description    Quantity    Unit price    Total
Consulting     18          389.27 EUR    7,006.86 EUR
Net:              34,965.84 EUR
VAT (22%):         7,692.48 EUR
Total:            42,658.32 EUR
Terms
Payment within 30 days
"""

SAMPLE_RECEIPT = """
RECEIPT
Receipt number: RCP-2024-0001
Receipt date: 24. 1. 2024
Received from:
John Doe
Paid to:
ACME Ltd.
VAT ID: TI12345678
122,00 €
Currency: EUR
Payment method: card
Reference: RAC-2024-0042
Signature: ______________
"""

SAMPLE_CREDIT_NOTE = """
CREDIT NOTE
Credit number: CRN-2024-0001
Credit date: 24. 1. 2024
Original invoice: RAC-2024-0042
Reason: return
Vendor (issuer of credit):
ACME Ltd.
VAT ID: TI12345678
Customer (recipient of credit):
Customer Inc.
VAT ID: TI87654321
Description    Quantity    Unit price    Total
Returned goods     1         100.00 EUR    100.00 EUR
Net credit:         100.00 EUR
VAT (22%):           22.00 EUR
Total credit:       122.00 EUR
Signatures
"""


# ---------------------------------------------------------------- per-type classification


def test_quote_classified_as_quote():
    doc_type, signals = classify_document(SAMPLE_QUOTE)
    assert doc_type == "quote"
    assert signals["quote_signals"] > signals["invoice_signals"]
    assert signals["quote_signals"] > signals["contract_signals"]


def test_receipt_classified_as_receipt():
    doc_type, signals = classify_document(SAMPLE_RECEIPT)
    assert doc_type == "receipt"
    assert signals["receipt_signals"] > signals["invoice_signals"]
    assert signals["receipt_signals"] > signals["contract_signals"]


def test_credit_note_classified_as_credit_note():
    doc_type, signals = classify_document(SAMPLE_CREDIT_NOTE)
    assert doc_type == "credit_note"
    assert signals["credit_note_signals"] > signals["invoice_signals"]
    assert signals["credit_note_signals"] > signals["contract_signals"]


# ---------------------------------------------------------------- tie-break order


def test_no_signals_defaults_to_invoice():
    """When no signals at all → invoice (safe default)."""
    doc_type, signals = classify_document("Hello world.")
    assert doc_type == "invoice"
    assert all(v == 0 for v in signals.values())


def test_tie_invoice_vs_contract_breaks_to_invoice():
    """invoice wins tie vs contract."""
    text = "Invoice and contract."
    doc_type, signals = classify_document(text)
    assert signals["invoice_signals"] == 1
    assert signals["contract_signals"] == 1
    assert doc_type == "invoice"


def test_tie_invoice_vs_quote_breaks_to_invoice():
    """invoice wins tie vs quote."""
    text = "Invoice and quote."
    doc_type, signals = classify_document(text)
    assert signals["invoice_signals"] == 1
    assert signals["quote_signals"] == 1
    assert doc_type == "invoice"


def test_tie_contract_vs_quote_breaks_to_contract():
    """contract wins tie vs quote (higher in priority order)."""
    text = "Contract and quotation."
    doc_type, signals = classify_document(text)
    assert signals["contract_signals"] == 1
    assert signals["quote_signals"] >= 1  # may match multiple quote signals
    assert doc_type == "contract"


def test_tie_quote_vs_receipt_breaks_to_quote():
    """quote wins tie vs receipt."""
    text = "Quote and receipt."
    doc_type, signals = classify_document(text)
    assert signals["quote_signals"] == 1
    assert signals["receipt_signals"] == 1
    assert doc_type == "quote"


def test_tie_receipt_vs_credit_note_breaks_to_receipt():
    """receipt wins tie vs credit note."""
    text = "Receipt and credit note."
    doc_type, signals = classify_document(text)
    assert signals["receipt_signals"] == 1
    assert signals["credit_note_signals"] == 1
    assert doc_type == "receipt"


# ---------------------------------------------------------------- signals dict structure


def test_all_8_signals_present():
    """v1.5: built-ins always present; custom types may add more keys."""
    doc_type, signals = classify_document(SAMPLE_QUOTE)
    expected_builtins = {
        "invoice_signals",
        "contract_signals",
        "quote_signals",
        "receipt_signals",
        "credit_note_signals",
        "purchase_order_signals",
        "delivery_note_signals",
        "proforma_invoice_signals",
    }
    assert expected_builtins <= set(signals.keys())


def test_all_signal_values_are_ints():
    doc_type, signals = classify_document(SAMPLE_QUOTE)
    for key, value in signals.items():
        assert isinstance(value, int), f"{key} is not int: {value!r}"


def test_all_signal_values_non_negative():
    doc_type, signals = classify_document(SAMPLE_QUOTE)
    for key, value in signals.items():
        assert value >= 0, f"{key} is negative: {value}"


# ---------------------------------------------------------------- integration with simulator


def test_simulated_quote_classified_as_quote(tmp_path: Path):
    """Generate a real quote PDF, extract text, classify."""
    from invoicebot.extractors import extract_text_pdf
    from invoicebot.simulator import generate

    generate(count=1, out_dir=tmp_path, seed=42, doc_type="quote")
    pdf = next((tmp_path / "pdf").glob("QTE-*.pdf"))
    text = extract_text_pdf(pdf).text

    doc_type, signals = classify_document(text)
    assert doc_type == "quote", (
        f"Expected quote, got {doc_type} (signals: {signals})\n"
        f"Text sample: {text[:300]}"
    )


def test_simulated_receipt_classified_as_receipt(tmp_path: Path):
    from invoicebot.extractors import extract_text_pdf
    from invoicebot.simulator import generate

    generate(count=1, out_dir=tmp_path, seed=42, doc_type="receipt")
    pdf = next((tmp_path / "pdf").glob("RCP-*.pdf"))
    text = extract_text_pdf(pdf).text

    doc_type, signals = classify_document(text)
    assert doc_type == "receipt", (
        f"Expected receipt, got {doc_type} (signals: {signals})\n"
        f"Text sample: {text[:300]}"
    )


def test_simulated_credit_note_classified_as_credit_note(tmp_path: Path):
    from invoicebot.extractors import extract_text_pdf
    from invoicebot.simulator import generate

    generate(count=1, out_dir=tmp_path, seed=42, doc_type="credit_note")
    pdf = next((tmp_path / "pdf").glob("CRN-*.pdf"))
    text = extract_text_pdf(pdf).text

    doc_type, signals = classify_document(text)
    assert doc_type == "credit_note", (
        f"Expected credit_note, got {doc_type} (signals: {signals})\n"
        f"Text sample: {text[:300]}"
    )


@pytest.mark.parametrize("doc_type_expected", ["invoice", "contract"])
def test_simulated_invoice_contract_still_classify(
    tmp_path: Path, doc_type_expected: str,
):
    """Backwards-compat: v1.2 types still classify correctly (PDF-based)."""
    from invoicebot.extractors import extract_text_pdf
    from invoicebot.simulator import generate

    generate(count=1, out_dir=tmp_path, seed=42, doc_type=doc_type_expected)
    prefix = {"invoice": "RAC", "contract": "CON"}[doc_type_expected]
    pdf = next((tmp_path / "pdf").glob(f"{prefix}-*.pdf"))
    text = extract_text_pdf(pdf).text

    doc_type, signals = classify_document(text)
    assert doc_type == doc_type_expected, (
        f"Expected {doc_type_expected}, got {doc_type} (signals: {signals})\n"
        f"Text sample: {text[:300]}"
    )
