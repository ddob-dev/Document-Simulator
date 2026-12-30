"""Tests for invoicebot.models.dynamic (v1.5 step 1)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from invoicebot.models.dynamic import build_model_from_yaml


# ---------------------------------------------------------------- helpers


def _spec(fields: list[dict], name: str = "test_type") -> dict:
    return {"name": name, "fields": fields}


# ---------------------------------------------------------------- field types


def test_str_field():
    Model = build_model_from_yaml(_spec([
        {"name": "title", "type": "str", "required": True},
    ]))
    m = Model(title="Hello")
    assert m.title == "Hello"

    with pytest.raises(ValidationError):
        Model()  # required


def test_date_field():
    Model = build_model_from_yaml(_spec([
        {"name": "d", "type": "date", "required": True},
    ]))
    m = Model(d="2025-03-15")
    assert m.d == date(2025, 3, 15)

    with pytest.raises(ValidationError):
        Model(d="not a date")


def test_decimal_field():
    Model = build_model_from_yaml(_spec([
        {"name": "amount", "type": "decimal", "required": True},
    ]))
    m = Model(amount="100.50")
    assert m.amount == Decimal("100.50")

    # float coerced
    m2 = Model(amount=100.5)
    assert m2.amount == Decimal("100.5")


def test_int_field():
    Model = build_model_from_yaml(_spec([
        {"name": "count", "type": "int", "required": True},
    ]))
    m = Model(count=42)
    assert m.count == 42


# ---------------------------------------------------------------- required vs optional


def test_optional_field_default_none():
    Model = build_model_from_yaml(_spec([
        {"name": "notes", "type": "str", "required": False},
    ]))
    m = Model()
    assert m.notes is None

    m2 = Model(notes="hi")
    assert m2.notes == "hi"


def test_optional_field_with_default():
    Model = build_model_from_yaml(_spec([
        {"name": "currency", "type": "str", "required": False, "default": "EUR"},
    ]))
    m = Model()
    assert m.currency == "EUR"

    m2 = Model(currency="USD")
    assert m2.currency == "USD"

    m3 = Model(currency=None)
    assert m3.currency is None


def test_required_field_ignores_default():
    """If required=True, default is ignored (field must be provided)."""
    Model = build_model_from_yaml(_spec([
        {"name": "title", "type": "str", "required": True, "default": "X"},
    ]))
    with pytest.raises(ValidationError):
        Model()  # required wins over default


# ---------------------------------------------------------------- list fields


def test_list_field_basic():
    Model = build_model_from_yaml(_spec([
        {"name": "lines", "type": "list",
         "item_fields": ["description", "amount"]},
    ]))
    m = Model(lines=[{"description": "Item 1", "amount": "10.00"}])
    assert len(m.lines) == 1
    assert m.lines[0].description == "Item 1"
    assert m.lines[0].amount == Decimal("10.00")


def test_list_field_optional_defaults_empty():
    Model = build_model_from_yaml(_spec([
        {"name": "lines", "type": "list",
         "item_fields": ["description"]},
    ]))
    m = Model()
    assert m.lines == []


def test_list_field_required():
    Model = build_model_from_yaml(_spec([
        {"name": "lines", "type": "list", "required": True,
         "item_fields": ["description"]},
    ]))
    with pytest.raises(ValidationError):
        Model()  # required, no default

    m = Model(lines=[])
    assert m.lines == []


def test_list_item_unknown_field_defaults_to_str():
    Model = build_model_from_yaml(_spec([
        {"name": "lines", "type": "list",
         "item_fields": ["description", "custom_field_xyz"]},
    ]))
    m = Model(lines=[{"description": "Item", "custom_field_xyz": "some value"}])
    assert m.lines[0].custom_field_xyz == "some value"


def test_list_item_known_types():
    Model = build_model_from_yaml(_spec([
        {"name": "lines", "type": "list",
         "item_fields": ["description", "date", "amount", "hours", "unit"]},
    ]))
    m = Model(lines=[{
        "description": "Task 1",
        "date": "2025-03-15",
        "amount": "10.50",
        "hours": "2.5",
        "unit": "hours",
    }])
    line = m.lines[0]
    assert line.description == "Task 1"
    assert line.date == date(2025, 3, 15)
    assert line.amount == Decimal("10.50")
    assert line.hours == Decimal("2.5")
    assert line.unit == "hours"


# ---------------------------------------------------------------- errors


def test_unsupported_field_type_raises():
    with pytest.raises(ValueError, match="Unsupported field type"):
        build_model_from_yaml(_spec([
            {"name": "x", "type": "uuid", "required": True},
        ]))


def test_list_field_without_item_fields_raises():
    with pytest.raises(ValueError, match="item_fields"):
        build_model_from_yaml(_spec([
            {"name": "lines", "type": "list"},
        ]))


def test_list_field_empty_item_fields_raises():
    with pytest.raises(ValueError, match="item_fields"):
        build_model_from_yaml(_spec([
            {"name": "lines", "type": "list", "item_fields": []},
        ]))


# ---------------------------------------------------------------- realistic example


def test_expense_report_like_model():
    """Build a model resembling the reference expense_report type."""
    spec = {
        "name": "expense_report",
        "fields": [
            {"name": "report_number", "type": "str", "required": True},
            {"name": "report_date", "type": "date", "required": True},
            {"name": "employee_name", "type": "str", "required": True},
            {"name": "employee_id", "type": "str", "required": False},
            {"name": "department", "type": "str", "required": False},
            {"name": "total_amount", "type": "decimal", "required": True},
            {"name": "currency", "type": "str", "required": False, "default": "EUR"},
            {"name": "notes", "type": "str", "required": False},
            {"name": "lines", "type": "list",
             "item_fields": ["description", "date", "category", "amount"]},
        ],
    }
    Model = build_model_from_yaml(spec)

    m = Model(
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
    assert m.report_number == "EXP-2025-0001"
    assert m.employee_id is None
    assert m.currency == "EUR"  # default
    assert len(m.lines) == 2
    assert m.lines[0].amount == Decimal("25.00")
    assert m.lines[1].category == "Accommodation"