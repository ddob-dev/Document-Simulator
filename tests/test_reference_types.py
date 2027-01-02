"""Tests for the three reference custom types (v1.5 – Step 7).

Covers:
  - registry registration
  - CLI `types` listing
  - YAML + prompt file existence
  - simulator + validator roundtrip (no LLM needed)
  - CLI simulate produces a valid PDF
"""
from __future__ import annotations

import random
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from invoicebot.cli import app
from invoicebot.models.registry import get_registry
from invoicebot.simulator.custom_generator import build_custom_data
from invoicebot.validators.custom_validator import validate_custom

runner = CliRunner()

REFERENCE_TYPES = ("expense_report", "time_sheet", "subscription")

REPO_ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- registry


def test_all_reference_types_registered():
    reg = get_registry()
    custom = reg.custom_types()
    for name in REFERENCE_TYPES:
        assert name in custom, (
            f"{name!r} not in registry.custom_types() -> {custom!r}"
        )


def test_reference_types_listed_by_cli(monkeypatch):
    monkeypatch.chdir(REPO_ROOT)
    result = runner.invoke(app, ["types"], env={"COLUMNS": "200"})
    assert result.exit_code == 0, result.output
    for name in REFERENCE_TYPES:
        assert name in result.output, (
            f"{name!r} not in `types` output:\n{result.output}"
        )


# ---------------------------------------------------------------- files


@pytest.mark.parametrize("doc_type", REFERENCE_TYPES)
def test_yaml_parses_and_has_required_keys(doc_type):
    path = REPO_ROOT / "config" / "custom_types" / f"{doc_type}.yaml"
    assert path.is_file(), f"Missing YAML: {path}"

    data = yaml.safe_load(path.read_text(encoding="utf-8"))

    for key in (
        "name",
        "display_name",
        "number_field",
        "number_prefix",
        "fields",
        "critical_fields",
        "rules",
        "detection_signals",
        "prompt_path",
    ):
        assert key in data, f"{doc_type}: missing key {key!r}"

    assert data["name"] == doc_type

    # number_field must exist among fields
    field_names = {f["name"] for f in data["fields"]}
    assert data["number_field"] in field_names

    # critical_fields must all be real fields
    for cf in data["critical_fields"]:
        assert cf in field_names, (
            f"{doc_type}: critical field {cf!r} not in fields"
        )


@pytest.mark.parametrize("doc_type", REFERENCE_TYPES)
def test_prompts_exist_and_are_nontrivial(doc_type):
    base = REPO_ROOT / "config" / "prompts" / "custom"
    v1 = base / f"{doc_type}_v1.0.txt"
    simple = base / f"{doc_type}_simple.txt"
    assert v1.is_file(), f"Missing v1.0 prompt: {v1}"
    assert simple.is_file(), f"Missing simple prompt: {simple}"

    v1_text = v1.read_text(encoding="utf-8")
    simple_text = simple.read_text(encoding="utf-8")

    # Both must contain a text placeholder
    assert "{text}" in v1_text or "_text}" in v1_text, (
        f"{doc_type}: v1.0 prompt has no text placeholder"
    )
    assert "{text}" in simple_text or "_text}" in simple_text, (
        f"{doc_type}: simple prompt has no text placeholder"
    )

    # Non-trivial content
    assert len(v1_text) > 200
    assert len(simple_text) > 50


# ---------------------------------------------------------------- roundtrip (no LLM)


@pytest.mark.parametrize("doc_type", REFERENCE_TYPES)
def test_simulated_data_validates_cleanly(doc_type):
    """Generate data, build model, validate. No LLM required.

    Ensures:
      - YAML maps cleanly to a model
      - generator's `_apply_rules` satisfies all declarative rules
      - all critical fields are populated
    """
    reg = get_registry()
    spec = reg.get(doc_type)
    assert spec is not None, f"spec for {doc_type!r} not found in registry"
    assert spec.model_class is not None, (
        f"{doc_type}: spec.model_class is None (registry did not build model)"
    )

    rng = random.Random(12345)
    number = f"{spec.number_prefix}2025-0001"
    data = build_custom_data(rng, number, spec)

    instance = spec.model_class(**data)
    result = validate_custom(instance, spec)

    assert result.critical_missing == [], (
        f"{doc_type}: missing critical fields: {result.critical_missing}"
    )
    assert result.confidence >= 0.7, (
        f"{doc_type}: low confidence {result.confidence}; "
        f"warnings={result.warnings}"
    )
    assert not result.needs_review, (
        f"{doc_type}: unexpectedly needs review; "
        f"warnings={result.warnings}"
    )


# ---------------------------------------------------------------- CLI simulate


@pytest.mark.parametrize("doc_type", REFERENCE_TYPES)
def test_cli_simulate_produces_pdf(monkeypatch, tmp_path, doc_type):
    monkeypatch.chdir(REPO_ROOT)
    out = tmp_path / "in"
    result = runner.invoke(
        app,
        [
            "simulate",
            "--doc-type", doc_type,     # <-- POPRAVLJENO (bilo --type)
            "--count", "1",
            "--out", str(out),
        ],
        env={"COLUMNS": "200"},
    )
    assert result.exit_code == 0, result.output    
    
    pdfs = list((out / "pdf").glob("*.pdf"))
    assert len(pdfs) == 1, f"Expected 1 PDF, got {pdfs}"
    assert pdfs[0].stat().st_size > 1000, (
        f"PDF too small ({pdfs[0].stat().st_size} bytes) – likely broken"
    )


# ---------------------------------------------------------------- detection signals


@pytest.mark.parametrize("doc_type", REFERENCE_TYPES)
def test_detection_signals_are_valid_regex(doc_type):
    """All detection signals must compile and be non-empty."""
    import re

    path = REPO_ROOT / "config" / "custom_types" / f"{doc_type}.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    signals = data.get("detection_signals", [])

    assert signals, f"{doc_type}: no detection_signals"
    for sig in signals:
        assert isinstance(sig, str) and sig, (
            f"{doc_type}: signal not a non-empty string: {sig!r}"
        )
        try:
            re.compile(sig)
        except re.error as exc:
            pytest.fail(f"{doc_type}: invalid regex {sig!r}: {exc}")