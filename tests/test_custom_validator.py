"""Tests for invoicebot.validators.custom_validator (v1.5 step 2)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from invoicebot.models.dynamic import build_model_from_yaml
from invoicebot.models.registry import DocumentTypeSpec, FieldSpec
from invoicebot.validators import ValidationResult, validate_custom


# ---------------------------------------------------------------- helpers


def _spec(
    fields: list[dict],
    critical_fields: list[str] | None = None,
    rules: list[dict] | None = None,
    name: str = "test_type",
) -> tuple[type, DocumentTypeSpec]:
    """Build a Pydantic model + DocumentTypeSpec from field dicts."""
    yaml_spec = {"name": name, "fields": fields}
    Model = build_model_from_yaml(yaml_spec)

    spec = DocumentTypeSpec(
        name=name,
        display_name="Test Type",
        description="",
        number_field=fields[0]["name"],
        number_prefix="TST-",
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
        critical_fields=tuple(critical_fields or ()),
        rules=list(rules or []),
        detection_signals=(r"\btest\b",),
        prompt_path=Path("config/prompts/custom/test_v1.0.txt"),
        fallback_prompt_path=None,
        simulator_hints={},
        is_builtin=False,
        model_class=Model,
    )
    return Model, spec


# ---------------------------------------------------------------- happy path


def test_valid_document_passes():
    Model, spec = _spec(
        fields=[
            {"name": "test_number", "type": "str", "required": True},
            {"name": "test_date", "type": "date", "required": True},
            {"name": "title", "type": "str", "required": True},
            {"name": "amount", "type": "decimal", "required": True},
        ],
        critical_fields=["test_number", "title", "amount"],
    )
    doc = Model(
        test_number="TST-2025-0001",
        test_date="2025-03-15",
        title="Some title",
        amount="100.00",
    )
    result = validate_custom(doc, spec)
    assert isinstance(result, ValidationResult)
    assert result.confidence == 1.0
    assert result.warnings == []
    assert result.needs_review is False
    assert result.critical_missing == []


def test_document_with_optional_fields_none():
    """All optional fields None → still passes (no critical missing)."""
    Model, spec = _spec(
        fields=[
            {"name": "test_number", "type": "str", "required": True},
            {"name": "notes", "type": "str", "required": False},
            {"name": "currency", "type": "str", "required": False, "default": "EUR"},
        ],
        critical_fields=["test_number"],
    )
    doc = Model(test_number="TST-1")
    result = validate_custom(doc, spec)
    assert result.confidence == 1.0
    assert result.needs_review is False


# ---------------------------------------------------------------- critical fields


def test_missing_critical_field_flagged():
    Model, spec = _spec(
        fields=[
            {"name": "test_number", "type": "str", "required": True},
            {"name": "title", "type": "str", "required": True},
        ],
        critical_fields=["test_number", "title"],
    )
    doc = Model(test_number="", title="Some title")  # empty string
    result = validate_custom(doc, spec)
    assert "test_number" in result.critical_missing
    assert result.confidence == pytest.approx(0.70)
    assert result.needs_review is True


def test_missing_critical_field_none():
    """None value for critical str field → flagged."""
    Model, spec = _spec(
        fields=[
            {"name": "test_number", "type": "str", "required": False},
            {"name": "title", "type": "str", "required": False},
        ],
        critical_fields=["test_number", "title"],
    )
    doc = Model(test_number=None, title=None)
    result = validate_custom(doc, spec)
    assert set(result.critical_missing) == {"test_number", "title"}
    assert result.confidence == pytest.approx(0.40)


def test_whitespace_only_critical_field_flagged():
    Model, spec = _spec(
        fields=[
            {"name": "test_number", "type": "str", "required": False},
        ],
        critical_fields=["test_number"],
    )
    doc = Model(test_number="   ")  # whitespace only
    result = validate_custom(doc, spec)
    assert "test_number" in result.critical_missing


def test_multiple_critical_fields_cumulative():
    Model, spec = _spec(
        fields=[
            {"name": "a", "type": "str", "required": False},
            {"name": "b", "type": "str", "required": False},
            {"name": "c", "type": "str", "required": False},
        ],
        critical_fields=["a", "b", "c"],
    )
    doc = Model(a="", b="", c="x")
    result = validate_custom(doc, spec)
    assert set(result.critical_missing) == {"a", "b"}
    assert result.confidence == pytest.approx(0.40)


def test_critical_field_not_on_document_flagged():
    """If spec.critical_fields references a field not on the model."""
    Model, spec = _spec(
        fields=[
            {"name": "test_number", "type": "str", "required": True},
        ],
        critical_fields=["test_number", "nonexistent_field"],
    )
    doc = Model(test_number="TST-1")
    result = validate_custom(doc, spec)
    assert "nonexistent_field" in result.critical_missing


# ---------------------------------------------------------------- amount_sum rule


def test_amount_sum_rule_passes():
    Model, spec = _spec(
        fields=[
            {"name": "net", "type": "decimal", "required": True},
            {"name": "vat", "type": "decimal", "required": True},
            {"name": "gross", "type": "decimal", "required": True},
        ],
        rules=[{
            "type": "amount_sum",
            "field1": "net", "field2": "vat", "field3": "gross",
        }],
    )
    doc = Model(net="100.00", vat="22.00", gross="122.00")
    result = validate_custom(doc, spec)
    assert result.confidence == 1.0
    assert result.warnings == []


def test_amount_sum_rule_within_tolerance():
    Model, spec = _spec(
        fields=[
            {"name": "net", "type": "decimal", "required": True},
            {"name": "vat", "type": "decimal", "required": True},
            {"name": "gross", "type": "decimal", "required": True},
        ],
        rules=[{
            "type": "amount_sum",
            "field1": "net", "field2": "vat", "field3": "gross",
        }],
    )
    doc = Model(net="100.00", vat="22.00", gross="122.01")  # +0.01
    result = validate_custom(doc, spec)
    assert result.confidence == 1.0


def test_amount_sum_rule_violated():
    Model, spec = _spec(
        fields=[
            {"name": "net", "type": "decimal", "required": True},
            {"name": "vat", "type": "decimal", "required": True},
            {"name": "gross", "type": "decimal", "required": True},
        ],
        rules=[{
            "type": "amount_sum",
            "field1": "net", "field2": "vat", "field3": "gross",
        }],
    )
    doc = Model(net="100.00", vat="22.00", gross="200.00")
    result = validate_custom(doc, spec)
    assert result.confidence == pytest.approx(0.80)
    assert any("does not match" in w for w in result.warnings)


def test_amount_sum_rule_skipped_when_none():
    """If any field is None → rule skipped (no penalty)."""
    Model, spec = _spec(
        fields=[
            {"name": "net", "type": "decimal", "required": False},
            {"name": "vat", "type": "decimal", "required": False},
            {"name": "gross", "type": "decimal", "required": False},
        ],
        rules=[{
            "type": "amount_sum",
            "field1": "net", "field2": "vat", "field3": "gross",
        }],
    )
    doc = Model(net=None, vat=None, gross=None)
    result = validate_custom(doc, spec)
    assert result.confidence == 1.0
    assert result.warnings == []


# ---------------------------------------------------------------- line_sum rule


def test_line_sum_rule_passes():
    Model, spec = _spec(
        fields=[
            {"name": "total", "type": "decimal", "required": True},
            {"name": "lines", "type": "list",
             "item_fields": ["description", "amount"]},
        ],
        rules=[{
            "type": "line_sum",
            "lines_field": "lines",
            "lines_amount_field": "amount",
            "target_field": "total",
        }],
    )
    doc = Model(
        total="100.00",
        lines=[
            {"description": "A", "amount": "30.00"},
            {"description": "B", "amount": "70.00"},
        ],
    )
    result = validate_custom(doc, spec)
    assert result.confidence == 1.0


def test_line_sum_rule_violated():
    Model, spec = _spec(
        fields=[
            {"name": "total", "type": "decimal", "required": True},
            {"name": "lines", "type": "list",
             "item_fields": ["description", "amount"]},
        ],
        rules=[{
            "type": "line_sum",
            "lines_field": "lines",
            "lines_amount_field": "amount",
            "target_field": "total",
        }],
    )
    doc = Model(
        total="100.00",
        lines=[
            {"description": "A", "amount": "30.00"},
            {"description": "B", "amount": "40.00"},  # sum = 70
        ],
    )
    result = validate_custom(doc, spec)
    assert result.confidence == pytest.approx(0.80)
    assert any("Sum of lines" in w for w in result.warnings)


def test_line_sum_rule_skipped_when_lines_empty():
    Model, spec = _spec(
        fields=[
            {"name": "total", "type": "decimal", "required": True},
            {"name": "lines", "type": "list",
             "item_fields": ["description", "amount"]},
        ],
        rules=[{
            "type": "line_sum",
            "lines_field": "lines",
            "lines_amount_field": "amount",
            "target_field": "total",
        }],
    )
    doc = Model(total="100.00", lines=[])
    result = validate_custom(doc, spec)
    # Empty lines + non-zero total → sum is 0 != 100 → penalty
    assert result.confidence == pytest.approx(0.80)


def test_line_sum_rule_skipped_when_target_none():
    Model, spec = _spec(
        fields=[
            {"name": "total", "type": "decimal", "required": False},
            {"name": "lines", "type": "list",
             "item_fields": ["description", "amount"]},
        ],
        rules=[{
            "type": "line_sum",
            "lines_field": "lines",
            "lines_amount_field": "amount",
            "target_field": "total",
        }],
    )
    doc = Model(
        total=None,
        lines=[{"description": "A", "amount": "30.00"}],
    )
    result = validate_custom(doc, spec)
    assert result.confidence == 1.0


# ---------------------------------------------------------------- date_order rule


def test_date_order_rule_passes():
    Model, spec = _spec(
        fields=[
            {"name": "start", "type": "date", "required": True},
            {"name": "end", "type": "date", "required": True},
        ],
        rules=[{
            "type": "date_order",
            "earlier": "start", "later": "end",
        }],
    )
    doc = Model(start="2025-03-15", end="2025-04-15")
    result = validate_custom(doc, spec)
    assert result.confidence == 1.0


def test_date_order_rule_violated():
    Model, spec = _spec(
        fields=[
            {"name": "start", "type": "date", "required": True},
            {"name": "end", "type": "date", "required": True},
        ],
        rules=[{
            "type": "date_order",
            "earlier": "start", "later": "end",
        }],
    )
    doc = Model(start="2025-04-15", end="2025-03-15")
    result = validate_custom(doc, spec)
    assert result.confidence == pytest.approx(0.90)
    assert any("is before" in w for w in result.warnings)


def test_date_order_rule_skipped_when_none():
    Model, spec = _spec(
        fields=[
            {"name": "start", "type": "date", "required": False},
            {"name": "end", "type": "date", "required": False},
        ],
        rules=[{
            "type": "date_order",
            "earlier": "start", "later": "end",
        }],
    )
    doc = Model(start=None, end=None)
    result = validate_custom(doc, spec)
    assert result.confidence == 1.0


# ---------------------------------------------------------------- date_gap_max rule


def test_date_gap_rule_passes():
    Model, spec = _spec(
        fields=[
            {"name": "start", "type": "date", "required": True},
            {"name": "end", "type": "date", "required": True},
        ],
        rules=[{
            "type": "date_gap_max",
            "earlier": "start", "later": "end",
            "max_days": 30,
        }],
    )
    doc = Model(start="2025-03-15", end="2025-04-10")  # 26 days
    result = validate_custom(doc, spec)
    assert result.confidence == 1.0


def test_date_gap_rule_violated():
    Model, spec = _spec(
        fields=[
            {"name": "start", "type": "date", "required": True},
            {"name": "end", "type": "date", "required": True},
        ],
        rules=[{
            "type": "date_gap_max",
            "earlier": "start", "later": "end",
            "max_days": 30,
        }],
    )
    doc = Model(start="2025-03-15", end="2025-06-01")  # 78 days
    result = validate_custom(doc, spec)
    assert result.confidence == pytest.approx(0.90)
    assert any("more than 30 days" in w for w in result.warnings)


# ---------------------------------------------------------------- non_negative rule


def test_non_negative_rule_passes():
    Model, spec = _spec(
        fields=[
            {"name": "amount", "type": "decimal", "required": True},
        ],
        rules=[{"type": "non_negative", "fields": ["amount"]}],
    )
    doc = Model(amount="100.00")
    result = validate_custom(doc, spec)
    assert result.confidence == 1.0


def test_non_negative_rule_violated():
    Model, spec = _spec(
        fields=[
            {"name": "amount", "type": "decimal", "required": True},
        ],
        rules=[{"type": "non_negative", "fields": ["amount"]}],
    )
    doc = Model(amount="-50.00")
    result = validate_custom(doc, spec)
    assert result.confidence == pytest.approx(0.80)
    assert any("negative" in w for w in result.warnings)


def test_non_negative_multiple_fields_cumulative():
    Model, spec = _spec(
        fields=[
            {"name": "a", "type": "decimal", "required": True},
            {"name": "b", "type": "decimal", "required": True},
        ],
        rules=[{"type": "non_negative", "fields": ["a", "b"]}],
    )
    doc = Model(a="-10.00", b="-20.00")
    result = validate_custom(doc, spec)
    assert result.confidence == pytest.approx(0.60)


def test_non_negative_skipped_when_none():
    Model, spec = _spec(
        fields=[
            {"name": "amount", "type": "decimal", "required": False},
        ],
        rules=[{"type": "non_negative", "fields": ["amount"]}],
    )
    doc = Model(amount=None)
    result = validate_custom(doc, spec)
    assert result.confidence == 1.0


# ---------------------------------------------------------------- value_in rule


def test_value_in_rule_passes():
    Model, spec = _spec(
        fields=[
            {"name": "currency", "type": "str", "required": True},
        ],
        rules=[{
            "type": "value_in",
            "field": "currency",
            "allowed": ["EUR", "USD", "GBP"],
        }],
    )
    doc = Model(currency="EUR")
    result = validate_custom(doc, spec)
    assert result.confidence == 1.0


def test_value_in_rule_violated():
    Model, spec = _spec(
        fields=[
            {"name": "currency", "type": "str", "required": True},
        ],
        rules=[{
            "type": "value_in",
            "field": "currency",
            "allowed": ["EUR", "USD", "GBP"],
        }],
    )
    doc = Model(currency="XYZ")
    result = validate_custom(doc, spec)
    assert result.confidence == pytest.approx(0.95)
    assert any("not in allowed values" in w for w in result.warnings)


def test_value_in_rule_skipped_when_none():
    Model, spec = _spec(
        fields=[
            {"name": "currency", "type": "str", "required": False},
        ],
        rules=[{
            "type": "value_in",
            "field": "currency",
            "allowed": ["EUR"],
        }],
    )
    doc = Model(currency=None)
    result = validate_custom(doc, spec)
    assert result.confidence == 1.0


# ---------------------------------------------------------------- vat_id_format rule


def test_vat_id_format_rule_passes():
    Model, spec = _spec(
        fields=[
            {"name": "vat", "type": "str", "required": True},
        ],
        rules=[{"type": "vat_id_format", "field": "vat"}],
    )
    doc = Model(vat="TI12345679")
    result = validate_custom(doc, spec)
    assert result.confidence == 1.0


def test_vat_id_format_rule_violated():
    Model, spec = _spec(
        fields=[
            {"name": "vat", "type": "str", "required": True},
        ],
        rules=[{"type": "vat_id_format", "field": "vat"}],
    )
    doc = Model(vat="12345")
    result = validate_custom(doc, spec)
    assert result.confidence == pytest.approx(0.90)
    assert any("does not match expected format" in w for w in result.warnings)


def test_vat_id_format_rule_skipped_when_blank():
    Model, spec = _spec(
        fields=[
            {"name": "vat", "type": "str", "required": False},
        ],
        rules=[{"type": "vat_id_format", "field": "vat"}],
    )
    doc = Model(vat=None)
    result = validate_custom(doc, spec)
    assert result.confidence == 1.0

    doc2 = Model(vat="")
    result2 = validate_custom(doc2, spec)
    assert result2.confidence == 1.0


# ---------------------------------------------------------------- multiple rules


def test_multiple_rules_cumulative():
    Model, spec = _spec(
        fields=[
            {"name": "net", "type": "decimal", "required": True},
            {"name": "vat", "type": "decimal", "required": True},
            {"name": "gross", "type": "decimal", "required": True},
            {"name": "currency", "type": "str", "required": True},
        ],
        rules=[
            {"type": "amount_sum",
             "field1": "net", "field2": "vat", "field3": "gross"},
            {"type": "value_in", "field": "currency",
             "allowed": ["EUR", "USD"]},
        ],
    )
    doc = Model(net="100.00", vat="22.00", gross="200.00", currency="XYZ")
    result = validate_custom(doc, spec)
    # amount_sum (-0.20) + value_in (-0.05) = 0.75
    assert result.confidence == pytest.approx(0.75)
    assert len(result.warnings) == 2


def test_unknown_rule_type_adds_warning_and_penalty():
    Model, spec = _spec(
        fields=[
            {"name": "test_number", "type": "str", "required": True},
        ],
        rules=[{"type": "nonexistent_rule_type", "field": "test_number"}],
    )
    doc = Model(test_number="TST-1")
    result = validate_custom(doc, spec)
    assert result.confidence == pytest.approx(0.90)  # 1.0 - 0.10
    assert any("Unknown rule type" in w for w in result.warnings)


def test_rule_missing_key_caught():
    """Rule with missing key (e.g. amount_sum without field2) → no crash."""
    Model, spec = _spec(
        fields=[
            {"name": "a", "type": "decimal", "required": True},
        ],
        rules=[{"type": "amount_sum", "field1": "a"}],  # missing field2, field3
    )
    doc = Model(a="100.00")
    result = validate_custom(doc, spec)
    assert any("failed" in w for w in result.warnings)


# ---------------------------------------------------------------- threshold


def test_review_threshold_override():
    Model, spec = _spec(
        fields=[
            {"name": "amount", "type": "decimal", "required": True},
        ],
        rules=[{"type": "non_negative", "fields": ["amount"]}],
    )
    doc = Model(amount="-50.00")  # -0.20 → conf 0.80

    # Default threshold 0.7 → not review
    r1 = validate_custom(doc, spec)
    assert r1.needs_review is False

    # Raise threshold to 0.85 → triggers review
    r2 = validate_custom(doc, spec, review_threshold=0.85)
    assert r2.needs_review is True


def test_critical_missing_triggers_review_regardless_of_confidence():
    """Even if confidence >= threshold, critical missing → review."""
    Model, spec = _spec(
        fields=[
            {"name": "title", "type": "str", "required": False},
        ],
        critical_fields=["title"],
    )
    doc = Model(title="")
    result = validate_custom(doc, spec, review_threshold=0.1)  # very low
    # confidence = 0.70 (>= 0.1 threshold), but critical missing → review
    assert result.confidence == pytest.approx(0.70)
    assert result.needs_review is True


# ---------------------------------------------------------------- realistic example


def test_expense_report_end_to_end():
    """Realistic expense_report-like validation."""
    Model, spec = _spec(
        name="expense_report",
        fields=[
            {"name": "report_number", "type": "str", "required": True},
            {"name": "report_date", "type": "date", "required": True},
            {"name": "employee_name", "type": "str", "required": True},
            {"name": "total_amount", "type": "decimal", "required": True},
            {"name": "currency", "type": "str", "required": False, "default": "EUR"},
            {"name": "lines", "type": "list",
             "item_fields": ["description", "date", "category", "amount"]},
        ],
        critical_fields=["report_number", "report_date", "employee_name", "total_amount"],
        rules=[
            {"type": "line_sum",
             "lines_field": "lines",
             "lines_amount_field": "amount",
             "target_field": "total_amount"},
            {"type": "non_negative", "fields": ["total_amount"]},
            {"type": "value_in", "field": "currency",
             "allowed": ["EUR", "USD", "GBP"]},
        ],
    )

    doc = Model(
        report_number="EXP-2025-0001",
        report_date="2025-03-15",
        employee_name="John Doe",
        total_amount="100.00",
        lines=[
            {"description": "Taxi", "date": "2025-03-14",
             "category": "Travel", "amount": "25.00"},
            {"description": "Hotel", "date": "2025-03-14",
             "category": "Accommodation", "amount": "75.00"},
        ],
    )
    result = validate_custom(doc, spec)
    assert result.confidence == 1.0
    assert result.warnings == []
    assert result.needs_review is False


def test_expense_report_line_sum_mismatch():
    """Realistic mismatch: lines sum != total → penalty."""
    Model, spec = _spec(
        name="expense_report",
        fields=[
            {"name": "report_number", "type": "str", "required": True},
            {"name": "total_amount", "type": "decimal", "required": True},
            {"name": "lines", "type": "list",
             "item_fields": ["description", "amount"]},
        ],
        critical_fields=["report_number", "total_amount"],
        rules=[{
            "type": "line_sum",
            "lines_field": "lines",
            "lines_amount_field": "amount",
            "target_field": "total_amount",
        }],
    )
    doc = Model(
        report_number="EXP-1",
        total_amount="100.00",
        lines=[
            {"description": "Taxi", "amount": "25.00"},
            {"description": "Hotel", "amount": "60.00"},  # sum = 85 ≠ 100
        ],
    )
    result = validate_custom(doc, spec)
    assert result.confidence == pytest.approx(0.80)
    assert any("Sum of lines" in w for w in result.warnings)