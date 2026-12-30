"""Tests for invoicebot.extractors.doc_classifier."""

from __future__ import annotations

from invoicebot.extractors import classify_document


# ---------------------------------------------------------------- helpers

SAMPLE_INVOICE_TEXT = """
INVOICE
Invoice number: RAC-2024-0001
Issue date: 24. 1. 2024
Due date: 8. 2. 2024

VAT ID: TI12345678
IBAN: TI56390000838637900

Description    Quantity   Unit price    Total
Consulting     18         389.27 EUR    7,006.86 EUR

Net:              34,965.84 EUR
VAT (22%):         7,692.48 EUR
Total due:        42,658.32 EUR

Reference: TI00 319684
"""

SAMPLE_CONTRACT_TEXT = """
CONTRACT
Contract number: CON-2024-0001
Contract date: 24. 1. 2024
Effective date: 8. 2. 2024
End date: 8. 2. 2026
Contract type: service

PARTY A (Supplier)              PARTY B (Customer)
ACME Ltd.                       Customer Inc.
VAT ID: TI12345678              VAT ID: TI87654321
Slovenska 1, 1000 Ljubljana     Prešernova 5, 2000 Maribor

Contract Value
Contract value: 12,000.00 EUR
Currency: EUR
Payment terms: 30 days

Key Obligations
• Monthly reporting by the 5th
• Availability 24/7
• Data confidentiality

Termination Terms
30 days written notice

Signatures
Party A: ___________   Party B: ___________
"""


# ---------------------------------------------------------------- classification


def test_invoice_text_classified_as_invoice():
    doc_type, signals = classify_document(SAMPLE_INVOICE_TEXT)
    assert doc_type == "invoice"
    assert signals["invoice_signals"] > signals["contract_signals"]


def test_contract_text_classified_as_contract():
    doc_type, signals = classify_document(SAMPLE_CONTRACT_TEXT)
    assert doc_type == "contract"
    assert signals["contract_signals"] > signals["invoice_signals"]


def test_empty_text_defaults_to_invoice():
    """Tie-break: invoice (safer default)."""
    doc_type, signals = classify_document("")
    assert doc_type == "invoice"
    assert all(v == 0 for v in signals.values())
    # v1.5: 8 built-ins + any custom types loaded from YAML
    assert len(signals) >= 8


def test_neutral_text_defaults_to_invoice():
    doc_type, signals = classify_document("Hello world, this is a document.")
    assert doc_type == "invoice"
    assert signals["invoice_signals"] == 0
    assert signals["contract_signals"] == 0


def test_equal_signals_tie_breaks_to_invoice():
    """When invoice_hits == contract_hits, invoice wins (safer default)."""
    # Craft text with exactly one invoice signal + one contract signal
    text = "Invoice and contract."
    doc_type, signals = classify_document(text)
    # Both counts should be 1
    assert signals["invoice_signals"] == 1
    assert signals["contract_signals"] == 1
    # Tie → invoice
    assert doc_type == "invoice"


def test_case_insensitive():
    """Classifier should not depend on letter case."""
    lower = classify_document(SAMPLE_INVOICE_TEXT.lower())
    upper = classify_document(SAMPLE_INVOICE_TEXT.upper())
    assert lower[0] == upper[0] == "invoice"

    lower_c = classify_document(SAMPLE_CONTRACT_TEXT.lower())
    upper_c = classify_document(SAMPLE_CONTRACT_TEXT.upper())
    assert lower_c[0] == upper_c[0] == "contract"


def test_signals_dict_structure():
    """Signals dict has expected keys with int values (v1.5: subset check)."""
    doc_type, signals = classify_document(SAMPLE_INVOICE_TEXT)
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
    # v1.5: built-ins are always present; custom types add extra keys
    assert expected_builtins <= set(signals.keys())
    assert all(isinstance(v, int) for v in signals.values())


# ---------------------------------------------------------------- integration with simulator


def test_simulated_invoice_classified_as_invoice(tmp_path):
    """Generate a real invoice PDF, extract text, verify classifier result."""
    from invoicebot.extractors import extract_text_pdf
    from invoicebot.simulator import generate

    generate(count=1, out_dir=tmp_path, seed=42, doc_type="invoice")
    pdf = next((tmp_path / "pdf").glob("RAC-*.pdf"))
    text = extract_text_pdf(pdf).text

    doc_type, signals = classify_document(text)
    assert doc_type == "invoice", (
        f"Expected invoice, got {doc_type} (signals: {signals})\n"
        f"Text sample: {text[:300]}"
    )


def test_simulated_contract_classified_as_contract(tmp_path):
    """Generate a real contract PDF, extract text, verify classifier result."""
    from invoicebot.extractors import extract_text_pdf
    from invoicebot.simulator import generate

    generate(count=1, out_dir=tmp_path, seed=42, doc_type="contract")
    pdf = next((tmp_path / "pdf").glob("CON-*.pdf"))
    text = extract_text_pdf(pdf).text

    doc_type, signals = classify_document(text)
    assert doc_type == "contract", (
        f"Expected contract, got {doc_type} (signals: {signals})\n"
        f"Text sample: {text[:300]}"
    )
