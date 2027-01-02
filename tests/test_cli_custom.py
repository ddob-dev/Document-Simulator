"""CLI integration tests for custom types (v1.5 step 6)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from invoicebot.cli import app
from invoicebot.extractors import DocumentResult
from invoicebot.models.dynamic import build_model_from_yaml
from invoicebot.models.registry import (
    DocumentTypeSpec,
    FieldSpec,
    get_registry,
    reset_registry,
)

runner = CliRunner()


# ---------------------------------------------------------------- fixture


@pytest.fixture(autouse=True)
def _clean_registry():
    reset_registry()
    yield
    reset_registry()


# ---------------------------------------------------------------- helpers


def _register_custom(name: str, fields: list[dict], *,
                     number_prefix: str | None = None,
                     rules: list[dict] | None = None,
                     critical_fields: list[str] | None = None):
    registry = get_registry()
    yaml_spec = {"name": name, "fields": fields}
    Model = build_model_from_yaml(yaml_spec)
    prefix = number_prefix or (name[:3].upper() + "-")
    number_field = fields[0]["name"]
    spec = DocumentTypeSpec(
        name=name,
        display_name=name.replace("_", " ").title(),
        description="",
        number_field=number_field,
        number_prefix=prefix,
        number_format=None,
        fields=[
            FieldSpec(
                name=f["name"], type=f["type"],
                required=bool(f.get("required", False)),
                default=f.get("default"),
                item_fields=list(f.get("item_fields") or []),
            )
            for f in fields
        ],
        critical_fields=tuple(critical_fields or [number_field]),
        rules=list(rules or []),
        detection_signals=(rf"\b{name}\b",),
        prompt_path=Path(f"config/prompts/custom/{name}_v1.0.txt"),
        fallback_prompt_path=None,
        simulator_hints={},
        is_builtin=False,
        model_class=Model,
    )
    registry.unregister(name)  # no-op if not present
    registry.register(spec)
    return spec


def _expense_fields():
    return [
        {"name": "report_number", "type": "str", "required": True},
        {"name": "report_date", "type": "date", "required": True},
        {"name": "employee_name", "type": "str", "required": True},
        {"name": "total_amount", "type": "decimal", "required": True},
        {"name": "currency", "type": "str", "required": False, "default": "EUR"},
        {"name": "lines", "type": "list",
         "item_fields": ["description", "amount"]},
    ]


def _setup_prompts(tmp_path: Path, doc_type: str):
    """Create prompt files for a custom type."""
    p = tmp_path / "config" / "prompts" / "custom"
    p.mkdir(parents=True, exist_ok=True)
    (p / f"{doc_type}_v1.0.txt").write_text(
        f"Extract: {{{doc_type}_text}}\nJSON:", encoding="utf-8"
    )
    (p / f"{doc_type}_simple.txt").write_text(
        f"Simple: {{{doc_type}_text}}\nJSON:", encoding="utf-8"
    )


def _make_record(doc_id: str = "rec1", number: str = "EXP-2024-0001") -> dict:
    return {
        "stage": "validated",
        "doc_type": "expense_report",
        "method": "digital",
        "doc_id": doc_id,
        "source_path": f"inbox/{number}.pdf",
        "extracted_at": "2025-03-15T10:30:00",
        "custom": {
            "report_number": number,
            "report_date": "2025-03-15",
            "employee_name": "John Doe",
            "total_amount": "100.00",
            "currency": "EUR",
            "lines": [
                {"description": "Taxi", "amount": "25.00"},
                {"description": "Hotel", "amount": "75.00"},
            ],
        },
        "llm": {"model": "qwen2.5:7b",
                "prompt_version": "expense_report_v1.0",
                "temperature": 0.0, "retries": 0, "fallback_used": False,
                "duration_ms": 1000, "raw_response": "{}"},
        "validation": {"confidence": 1.0, "warnings": [],
                       "needs_review": False, "critical_missing": []},
    }


# ---------------------------------------------------------------- types command


def test_types_lists_builtin_and_custom():
    _register_custom("expense_report", _expense_fields())
    result = runner.invoke(app, ["types"])
    assert result.exit_code == 0, result.output
    assert "invoice" in result.output
    assert "expense_report" in result.output
    assert "Built-in" in result.output
    assert "Custom" in result.output


def test_types_custom_only():
    _register_custom("expense_report", _expense_fields())
    result = runner.invoke(app, ["types", "--custom"])
    assert result.exit_code == 0, result.output
    assert "expense_report" in result.output
    assert "invoice" not in result.output.lower()


def test_types_builtin_only():
    _register_custom("expense_report", _expense_fields())
    result = runner.invoke(app, ["types", "--builtin"])
    assert result.exit_code == 0, result.output
    assert "invoice" in result.output
    assert "expense_report" not in result.output


def test_types_no_custom_shows_none(monkeypatch, tmp_path):
    """When no custom types are loaded, `types` shows (none)."""
    monkeypatch.chdir(tmp_path)  # tmp_path has no config/custom_types/
    result = runner.invoke(app, ["types"])
    assert result.exit_code == 0, result.output
    assert "(none)" in result.output


# ---------------------------------------------------------------- scaffold command


def test_scaffold_creates_files(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(
        app, ["types-scaffold", "my_new_type"]
    )
    assert result.exit_code == 0, result.output
    assert (tmp_path / "config" / "custom_types" / "my_new_type.yaml").exists()
    assert (tmp_path / "config" / "prompts" / "custom" / "my_new_type_v1.0.txt").exists()
    assert (tmp_path / "config" / "prompts" / "custom" / "my_new_type_simple.txt").exists()


def test_scaffold_existing_no_force_fails(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config" / "custom_types").mkdir(parents=True)
    (tmp_path / "config" / "custom_types" / "my_new_type.yaml").write_text("x")
    result = runner.invoke(app, ["types-scaffold", "my_new_type"])
    assert result.exit_code == 2
    assert "exists" in result.output.lower()


def test_scaffold_invalid_name(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["types-scaffold", "BadName"])
    assert result.exit_code == 2


def test_scaffold_builtin_name_rejected(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["types-scaffold", "invoice"])
    assert result.exit_code == 2
    assert "built-in" in result.output.lower()


# ---------------------------------------------------------------- process with custom


def test_process_custom_explicit(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _register_custom("expense_report", _expense_fields())
    _setup_prompts(tmp_path, "expense_report")

    # Generate a real PDF via simulator (custom type)
    from invoicebot.simulator.generator import generate as sim_generate
    sim_dir = tmp_path / "sim"
    sim_generate(count=1, out_dir=sim_dir, seed=42, doc_type="expense_report")
    pdf = next((sim_dir / "pdf").glob("*.pdf"))

    inbox = tmp_path / "inbox"
    inbox.mkdir()
    shutil.copy(pdf, inbox / pdf.name)

    # Mock extract_document
    fake_doc = build_model_from_yaml(
        {"name": "expense_report", "fields": _expense_fields()}
    )(
        report_number="EXP-2024-0001",
        report_date="2025-03-15",
        employee_name="John Doe",
        total_amount="100.00",
        lines=[{"description": "Taxi", "amount": "25.00"},
               {"description": "Hotel", "amount": "75.00"}],
    )
    fake_result = DocumentResult(
        document=fake_doc,
        doc_type="expense_report",
        raw_response=json.dumps(fake_doc.model_dump(mode="json"), default=str),
        model="fake", prompt_version="expense_report_v1.0",
        duration_ms=100, retries=0, fallback_used=False, temperature=0.0,
    )

    with patch("invoicebot.cli.extract_document", return_value=fake_result) as mock_ext, \
         patch("invoicebot.cli.is_ollama_available", return_value=True), \
         patch("invoicebot.cli.has_model", return_value=True), \
         patch("invoicebot.cli.warm_up_llm", return_value=0):
        result = runner.invoke(
            app, ["process", "inbox", "--doc-type", "expense_report"]
        )

    assert result.exit_code == 0, result.output
    mock_ext.assert_called_once()
    assert mock_ext.call_args.args[1] == "expense_report"

    processed = list((tmp_path / "processed").glob("*.json"))
    assert len(processed) == 1
    data = json.loads(processed[0].read_text())
    assert data["doc_type"] == "expense_report"
    assert data["custom"] is not None
    assert data["custom"]["report_number"] == "EXP-2024-0001"


# ---------------------------------------------------------------- show with custom


def test_show_custom(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _register_custom("expense_report", _expense_fields())

    processed = tmp_path / "processed"
    processed.mkdir()
    (processed / "rec1.json").write_text(
        json.dumps(_make_record(), ensure_ascii=False)
    )

    result = runner.invoke(app, ["show", "rec1"])
    assert result.exit_code == 0, result.output
    assert "EXP-2024-0001" in result.output
    assert "John Doe" in result.output
    assert "Taxi" in result.output


# ---------------------------------------------------------------- export with custom


def test_export_custom(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _register_custom("expense_report", _expense_fields())

    processed = tmp_path / "processed"
    processed.mkdir()
    (processed / "rec1.json").write_text(
        json.dumps(_make_record(), ensure_ascii=False)
    )

    result = runner.invoke(
        app, ["export", "--doc-type", "expense_report", "--format", "excel"]
    )
    assert result.exit_code == 0, result.output
    assert list((tmp_path / "output").glob("expense_reports_*.xlsx"))


# ---------------------------------------------------------------- review_list with custom


def test_review_list_custom(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _register_custom("expense_report", _expense_fields())

    review = tmp_path / "review"
    review.mkdir()
    record = _make_record()
    record["stage"] = "needs_review"
    record["validation"]["confidence"] = 0.55
    record["validation"]["needs_review"] = True
    (review / "rec1.json").write_text(json.dumps(record, ensure_ascii=False))

    # Use a wide terminal so the table is not truncated
    result = runner.invoke(
        app, ["review", "list"], env={"COLUMNS": "200"}
    )
    assert result.exit_code == 0, result.output
    assert "EXP-2024-0001" in result.output
    assert "John Doe" in result.output
