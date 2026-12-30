"""Tests for multi-class classifier with 8 types (v1.4 step 5)."""

from __future__ import annotations

from pathlib import Path

import pytest

from invoicebot.extractors import classify_document


# ---------------------------------------------------------------- sample texts

SAMPLE_PURCHASE_ORDER = """
PURCHASE ORDER   PO-2025-0001
PO number: PO-2025-0001
PO date: 15. 3. 2025
Delivery date: 30. 3. 2025
Buyer (issuer of PO):
Buyer Inc.
VAT ID: TI87654321
Prešernova 5, 2000 Maribor
Supplier (receives PO):
Supplier Co.
VAT ID: TI12345678
Slovenska 1, 1000 Ljubljana
Description  Quantity  Unit price  Total
Widget       10        10,00 €     100,00 €
Net: 100,00 €
VAT (22%): 22,00 €
Total: 122,00 €
Terms
Net 30
"""

SAMPLE_DELIVERY_NOTE = """
DELIVERY NOTE   DN-2025-0001
DN number: DN-2025-0001
DN date: 15. 3. 2025
Delivery date: 16. 3. 2025
Vendor (ships the goods):
Vendor Co.
VAT ID: TI12345678
Slovenska 1, 1000 Ljubljana
Customer (receives the goods):
Customer Inc.
VAT ID: TI87654321
Prešernova 5, 2000 Maribor
Reference: PO-2025-0042
Description  Quantity  Unit
Widget       5         pcs
Shipping Notes
Handle with care
"""

SAMPLE_PROFORMA_INVOICE = """
PRO-FORMA INVOICE   PF-2025-0001
Pro-forma number: PF-2025-0001
Pro-forma date: 15. 3. 2025
Valid until: 15. 4. 2025
Vendor (issuer):
Vendor Co.
VAT ID: TI12345678
Slovenska 1, 1000 Ljubljana
IBAN: TI56200001234567891
Customer (recipient):
Customer Inc.
VAT ID: TI87654321
Prešernova 5, 2000 Maribor
Description  Quantity  Unit price  Total
Service      1         100,00 €     100,00 €
Net: 100,00 €
VAT (22%): 22,00 €
Total: 122,00 €
Payment Purpose
Advance payment for PF-2025-0001
Reference: RAC-2024-0042
"""


# ---------------------------------------------------------------- per-type classification


def test_purchase_order_classified_as_purchase_order():
    doc_type, signals = classify_document(SAMPLE_PURCHASE_ORDER)
    assert doc_type == "purchase_order"
    assert signals["purchase_order_signals"] > signals["invoice_signals"]
    assert signals["purchase_order_signals"] > signals["contract_signals"]


def test_delivery_note_classified_as_delivery_note():
    doc_type, signals = classify_document(SAMPLE_DELIVERY_NOTE)
    assert doc_type == "delivery_note"
    assert signals["delivery_note_signals"] > signals["invoice_signals"]
    assert signals["delivery_note_signals"] > signals["contract_signals"]


def test_proforma_invoice_classified_as_proforma_invoice():
    doc_type, signals = classify_document(SAMPLE_PROFORMA_INVOICE)
    assert doc_type == "proforma_invoice"
    assert signals["proforma_invoice_signals"] > signals["invoice_signals"]
    assert signals["proforma_invoice_signals"] > signals["contract_signals"]


# ---------------------------------------------------------------- tie-break tests


def test_no_signals_defaults_to_invoice():
    doc_type, signals = classify_document("Hello world.")
    assert doc_type == "invoice"
    assert all(v == 0 for v in signals.values())


def test_tie_purchase_order_vs_invoice_breaks_to_invoice():
    """invoice wins tie vs purchase_order."""
    text = "Invoice and purchase order."
    doc_type, signals = classify_document(text)
    assert signals["invoice_signals"] == 1
    assert signals["purchase_order_signals"] == 1
    assert doc_type == "invoice"


def test_tie_delivery_note_vs_invoice_breaks_to_invoice():
    """invoice wins tie vs delivery_note."""
    text = "Invoice and delivery note."
    doc_type, signals = classify_document(text)
    assert signals["invoice_signals"] == 1
    assert signals["delivery_note_signals"] == 1
    assert doc_type == "invoice"


def test_tie_proforma_invoice_vs_invoice_breaks_to_invoice():
    """invoice wins tie vs proforma_invoice.

    Pro-formas must have stronger pro-forma signals (multiple occurrences)
    to win over invoice. Tie → invoice (safer default).
    """
    text = "Invoice and pro-forma."
    doc_type, signals = classify_document(text)
    assert signals["invoice_signals"] == 1
    assert signals["proforma_invoice_signals"] == 1
    assert doc_type == "invoice"


def test_tie_contract_vs_purchase_order_breaks_to_contract():
    """contract wins tie vs purchase_order (higher priority)."""
    text = "Contract and purchase order."
    doc_type, signals = classify_document(text)
    assert signals["contract_signals"] == 1
    assert signals["purchase_order_signals"] == 1
    assert doc_type == "contract"


# ---------------------------------------------------------------- structure tests


def test_all_8_signals_present():
    """v1.5: built-ins always present; custom types may add more keys."""
    _, signals = classify_document(SAMPLE_PURCHASE_ORDER)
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
    _, signals = classify_document(SAMPLE_PURCHASE_ORDER)
    for key, value in signals.items():
        assert isinstance(value, int), f"{key} is not int: {value!r}"


def test_all_signal_values_non_negative():
    _, signals = classify_document(SAMPLE_DELIVERY_NOTE)
    for key, value in signals.items():
        assert value >= 0, f"{key} is negative: {value}"


# ---------------------------------------------------------------- integration with simulator


def test_simulated_purchase_order_classified(tmp_path: Path):
    """Generate a real PO PDF, extract text, classify."""
    from invoicebot.extractors import extract_text_pdf
    from invoicebot.simulator import generate

    generate(count=1, out_dir=tmp_path, seed=42, doc_type="purchase_order")
    pdf = next((tmp_path / "pdf").glob("PO-*.pdf"))
    text = extract_text_pdf(pdf).text

    doc_type, signals = classify_document(text)
    assert doc_type == "purchase_order", (
        f"Expected purchase_order, got {doc_type} (signals: {signals})\n"
        f"Text sample: {text[:300]}"
    )


def test_simulated_delivery_note_classified(tmp_path: Path):
    from invoicebot.extractors import extract_text_pdf
    from invoicebot.simulator import generate

    generate(count=1, out_dir=tmp_path, seed=42, doc_type="delivery_note")
    pdf = next((tmp_path / "pdf").glob("DN-*.pdf"))
    text = extract_text_pdf(pdf).text

    doc_type, signals = classify_document(text)
    assert doc_type == "delivery_note", (
        f"Expected delivery_note, got {doc_type} (signals: {signals})\n"
        f"Text sample: {text[:300]}"
    )


def test_simulated_proforma_invoice_classified(tmp_path: Path):
    from invoicebot.extractors import extract_text_pdf
    from invoicebot.simulator import generate

    generate(count=1, out_dir=tmp_path, seed=42, doc_type="proforma_invoice")
    pdf = next((tmp_path / "pdf").glob("PF-*.pdf"))
    text = extract_text_pdf(pdf).text

    doc_type, signals = classify_document(text)
    assert doc_type == "proforma_invoice", (
        f"Expected proforma_invoice, got {doc_type} (signals: {signals})\n"
        f"Text sample: {text[:300]}"
    )


@pytest.mark.parametrize(
    "doc_type_expected,prefix",
    [
        ("invoice", "RAC"),
        ("contract", "CON"),
        ("quote", "QTE"),
        ("receipt", "RCP"),
        ("credit_note", "CRN"),
        ("purchase_order", "PO"),
        ("delivery_note", "DN"),
        ("proforma_invoice", "PF"),
    ],
)
def test_simulated_all_8_types_classified(
    tmp_path: Path, doc_type_expected: str, prefix: str,
):
    """Backwards-compat + new: all 8 simulator PDF types classify correctly."""
    from invoicebot.extractors import extract_text_pdf
    from invoicebot.simulator import generate

    generate(count=1, out_dir=tmp_path, seed=42, doc_type=doc_type_expected)
    pdf = next((tmp_path / "pdf").glob(f"{prefix}-*.pdf"))
    text = extract_text_pdf(pdf).text

    doc_type, signals = classify_document(text)
    assert doc_type == doc_type_expected, (
        f"Expected {doc_type_expected}, got {doc_type} (signals: {signals})\n"
        f"Text sample: {text[:300]}"
    )
