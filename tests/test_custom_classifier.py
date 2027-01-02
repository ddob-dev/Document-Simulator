"""Tests for custom type signals in doc_classifier (v1.5 step 3)."""

from __future__ import annotations

from pathlib import Path

import pytest

from invoicebot.extractors.doc_classifier import classify_document
from invoicebot.models.dynamic import build_model_from_yaml
from invoicebot.models.registry import (
    DocumentTypeSpec,
    FieldSpec,
    get_registry,
    reset_registry,
)


# ---------------------------------------------------------------- fixture


@pytest.fixture(autouse=True)
def _clean_registry():
    """Reset registry before and after each test."""
    reset_registry()
    yield
    reset_registry()


# ---------------------------------------------------------------- helper


def _register_custom(
    name: str,
    signals: tuple[str, ...],
    *,
    extra_fields: list[dict] | None = None,
) -> None:
    """Register a minimal custom type in the singleton registry."""
    registry = get_registry()

    fields = [
        {"name": f"{name}_number", "type": "str", "required": True},
    ]
    if extra_fields:
        fields.extend(extra_fields)

    yaml_spec = {"name": name, "fields": fields}
    Model = build_model_from_yaml(yaml_spec)

    spec = DocumentTypeSpec(
        name=name,
        display_name=name.replace("_", " ").title(),
        description="",
        number_field=f"{name}_number",
        number_prefix=name[:3].upper() + "-",
        number_format=None,
        fields=[
            FieldSpec(
                name=f["name"],
                type=f["type"],
                required=bool(f.get("required", False)),
                default=f.get("default"),
                item_fields=list(f.get("item_fields") or []),
            )
            for f in fields
        ],
        critical_fields=(f"{name}_number",),
        rules=[],
        detection_signals=signals,
        prompt_path=Path(f"config/prompts/custom/{name}_v1.0.txt"),
        fallback_prompt_path=None,
        simulator_hints={},
        is_builtin=False,
        model_class=Model,
    )
    registry.unregister(name)  # no-op if not present
    registry.register(spec)


# ---------------------------------------------------------------- signal merging


def test_custom_signals_appear_in_dict():
    """Custom type signals appear as `{name}_signals` in the dict."""
    _register_custom("expense_report", (r"\bexpense report\b",))

    text = "This is an expense report for travel."
    doc_type, signals = classify_document(text)

    assert "expense_report_signals" in signals
    assert signals["expense_report_signals"] == 1
    # Built-ins still present
    assert "invoice_signals" in signals
    assert "contract_signals" in signals


def test_custom_type_classified_when_signals_match():
    """Custom type is returned when it has more signals than any built-in."""
    _register_custom(
        "expense_report",
        (r"\bexpense report\b", r"\breimbursement\b", r"\bemployee\b"),
    )

    text = "Employee expense report for reimbursement of travel costs"
    doc_type, signals = classify_document(text)

    assert doc_type == "expense_report"
    assert signals["expense_report_signals"] == 3


def test_custom_type_not_classified_when_no_signals_match():
    """Zero custom signals → built-in wins as usual."""
    _register_custom("expense_report", (r"\bexpense report\b",))

    text = "INVOICE\nTotal due: 100 EUR\nVAT: 22 EUR"
    doc_type, signals = classify_document(text)

    assert doc_type == "invoice"
    assert signals["expense_report_signals"] == 0
    assert signals["invoice_signals"] >= 1


# ---------------------------------------------------------------- tie-break


def test_builtin_wins_tie_with_custom():
    """When custom type ties with built-in on signal count, built-in wins."""
    _register_custom("my_custom", (r"\binvoice\b",))

    text = "This is an invoice"
    doc_type, signals = classify_document(text)

    assert signals["invoice_signals"] == 1
    assert signals["my_custom_signals"] == 1
    assert doc_type == "invoice"  # built-in tie-break priority


def test_custom_wins_when_more_signals():
    """Custom type wins when it has strictly more signals than any built-in."""
    _register_custom(
        "my_custom",
        (r"\bwidget\b", r"\bgadget\b", r"\bthing\b"),
    )

    text = "widget gadget thing"
    doc_type, signals = classify_document(text)

    assert doc_type == "my_custom"
    assert signals["my_custom_signals"] == 3


def test_multiple_custom_types_tie_break_by_registration_order():
    """When two custom types tie, the one registered first wins."""
    _register_custom("custom_a", (r"\bwidget\b",))
    _register_custom("custom_b", (r"\bwidget\b",))

    text = "widget"
    doc_type, signals = classify_document(text)

    assert signals["custom_a_signals"] == 1
    assert signals["custom_b_signals"] == 1
    assert doc_type == "custom_a"  # registered first


# ---------------------------------------------------------------- reference type simulation


def test_expense_report_signals():
    """Simulate expense_report reference type signals."""
    _register_custom(
        "expense_report",
        (
            r"\bexpense report\b",
            r"\breport number\b",
            r"\bemployee\b",
            r"\breimbursement\b",
            r"\bcategory\b",
        ),
    )

    text = (
        "EXPENSE REPORT\n"
        "Report number: EXP-2025-0001\n"
        "Employee: John Doe\n"
        "Category: Travel\n"
        "Reimbursement request"
    )
    doc_type, signals = classify_document(text)

    assert doc_type == "expense_report"
    assert signals["expense_report_signals"] == 5


def test_time_sheet_signals():
    """Simulate time_sheet reference type signals."""
    _register_custom(
        "time_sheet",
        (
            r"\btime sheet\b",
            r"\btimesheet\b",
            r"\bhours\b",
            r"\bproject\b",
            r"\bperiod\b",
        ),
    )

    text = (
        "TIME SHEET\n"
        "Project: ACME redesign\n"
        "Hours: 40\n"
        "Period: March 2025"
    )
    doc_type, signals = classify_document(text)

    assert doc_type == "time_sheet"
    assert signals["time_sheet_signals"] >= 4


# ---------------------------------------------------------------- backward compat


def test_builtin_types_still_work_with_custom_registered():
    """Custom signals don't break built-in classification."""
    _register_custom("my_custom", (r"\bmy custom doc\b",))

    samples = {
        "invoice": "INVOICE\nTotal due: 100 EUR\nVAT: 22 EUR",
        "contract": "CONTRACT\nParties: A and B\nEffective date: 2025-01-01",
        "quote": "QUOTATION\nValid until: 2025-12-31\nQuote number: Q1",
        "receipt": "RECEIPT\nPaid by: John\nPayment method: card",
        "credit_note": "CREDIT NOTE\nRefund for return of goods",
        "purchase_order": "PURCHASE ORDER\nSupplier: A\nBuyer: B",
        "delivery_note": "DELIVERY NOTE\nShipped from A\nDelivered to B",
        "proforma_invoice": "PRO-FORMA INVOICE\nPayment purpose: advance",
    }
    for expected_type, sample in samples.items():
        doc_type, _ = classify_document(sample)
        assert doc_type == expected_type, (
            f"Sample for {expected_type} classified as {doc_type}"
        )


def test_builtin_types_dict_still_has_8_keys():
    """Built-in signal keys always present regardless of custom types."""
    _register_custom("my_custom", (r"\bfoo\b",))

    _, signals = classify_document("some text")
    builtin_keys = {
        "invoice_signals",
        "contract_signals",
        "quote_signals",
        "receipt_signals",
        "credit_note_signals",
        "purchase_order_signals",
        "delivery_note_signals",
        "proforma_invoice_signals",
    }
    assert builtin_keys <= set(signals.keys())


# ---------------------------------------------------------------- edge cases


def test_custom_type_with_empty_signals_skipped():
    """Custom type with empty detection_signals is skipped (no key added)."""
    _register_custom("empty_signals_custom", ())

    _, signals = classify_document("some text")
    # Empty signals → not added to classifier dict
    assert "empty_signals_custom_signals" not in signals


def test_invalid_regex_in_custom_signals_skipped_silently():
    """Bad regex in custom type YAML → skipped, classifier still works."""
    _register_custom(
        "bad_regex_custom",
        (r"[unclosed", r"\bvalid\b"),  # first is invalid regex
    )

    text = "This has valid content"
    doc_type, signals = classify_document(text)

    # Valid signal still matches; invalid regex skipped silently
    assert signals["bad_regex_custom_signals"] == 1


# ---------------------------------------------------------------- registry fallback


def test_classifier_works_without_registry(monkeypatch):
    """If registry fails to bootstrap, classifier still works with 8 built-ins."""
    def _boom(*args, **kwargs):
        raise RuntimeError("simulated registry failure")

    monkeypatch.setattr(
        "invoicebot.models.registry.get_registry", _boom,
    )

    doc_type, signals = classify_document("INVOICE\nTotal due: 100 EUR")
    assert doc_type == "invoice"
    # Only 8 built-in keys (no custom types could be loaded)
    assert len(signals) == 8
