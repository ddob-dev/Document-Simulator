"""CLI tests for `invoicebot benchmark` with all 5 doc types (v1.3)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from invoicebot.cli import app
from invoicebot.extractors.llm_extractor import _call_llm  # noqa: F401

runner = CliRunner()


# ---------------------------------------------------------------- helpers


def _setup_prompts(tmp_path: Path) -> None:
    """Create minimal prompt files in tmp_path/config/prompts/ (all 5 types)."""
    p = tmp_path / "config" / "prompts"
    p.mkdir(parents=True, exist_ok=True)
    for dt in ("invoice", "contract", "quote", "receipt", "credit_note"):
        (p / f"{dt}_v1.0.txt").write_text(
            f"Extract {dt} from: {{{dt}_text}}\nJSON:", encoding="utf-8"
        )
        (p / f"{dt}_simple.txt").write_text(
            f"Simple {dt}: {{{dt}_text}}\nJSON:", encoding="utf-8"
        )


def _make_fake_call(sim_dir: Path):
    """Build a _call_llm mock that returns the ground-truth JSON for the document.

    Looks up the doc number in the prompt text (which contains the extracted
    text) and returns the corresponding ground_truth JSON.
    """
    def fake_call(llm, system_prompt, user_prompt):
        m = re.search(r"(RAC|CON|QTE|RCP|CRN)-\d{4}-\d{4}", user_prompt)
        if not m:
            raise ValueError(
                f"no document number found in prompt: {user_prompt[:200]!r}"
            )
        number = m.group(0)
        gt_path = sim_dir / "ground_truth" / f"{number}.json"
        if not gt_path.exists():
            raise ValueError(f"ground truth not found: {gt_path}")
        return gt_path.read_text(encoding="utf-8")
    return fake_call


def _common_patches():
    """Context managers to skip Ollama (network) checks."""
    return (
        patch("invoicebot.cli.is_ollama_available", return_value=True),
        patch("invoicebot.cli.has_model", return_value=True),
    )


def _run_benchmark(
    tmp_path: Path, monkeypatch, extra_args: list[str],
):
    """Set up env + patches, run benchmark, return result."""
    monkeypatch.chdir(tmp_path)
    _setup_prompts(tmp_path)

    sim_dir = tmp_path / "benchmark" / "simulated"
    fake_call = _make_fake_call(sim_dir)

    p1, p2 = _common_patches()
    with p1, p2, patch(
        "invoicebot.extractors.llm_extractor._call_llm", side_effect=fake_call,
    ):
        result = runner.invoke(app, ["benchmark", *extra_args])

    return result, sim_dir


# ---------------------------------------------------------------- per-type benchmarks


def test_benchmark_quote(tmp_path: Path, monkeypatch):
    result, _ = _run_benchmark(
        tmp_path, monkeypatch,
        ["--count", "2", "--doc-type", "quote", "--threshold", "0.90"],
    )
    assert result.exit_code == 0, result.output
    assert "PASSED" in result.output
    assert "quote" in result.output.lower()


def test_benchmark_receipt(tmp_path: Path, monkeypatch):
    result, _ = _run_benchmark(
        tmp_path, monkeypatch,
        ["--count", "2", "--doc-type", "receipt", "--threshold", "0.90"],
    )
    assert result.exit_code == 0, result.output
    assert "PASSED" in result.output


def test_benchmark_credit_note(tmp_path: Path, monkeypatch):
    result, _ = _run_benchmark(
        tmp_path, monkeypatch,
        ["--count", "2", "--doc-type", "credit_note", "--threshold", "0.90"],
    )
    assert result.exit_code == 0, result.output
    assert "PASSED" in result.output


def test_benchmark_contract_regression(tmp_path: Path, monkeypatch):
    """v1.2 contract benchmark must still work."""
    result, _ = _run_benchmark(
        tmp_path, monkeypatch,
        ["--count", "2", "--doc-type", "contract", "--threshold", "0.90"],
    )
    assert result.exit_code == 0, result.output
    assert "PASSED" in result.output


def test_benchmark_invoice_regression(tmp_path: Path, monkeypatch):
    """v1.0 invoice benchmark must still work."""
    result, _ = _run_benchmark(
        tmp_path, monkeypatch,
        ["--count", "2", "--doc-type", "invoice", "--threshold", "0.90"],
    )
    assert result.exit_code == 0, result.output
    assert "PASSED" in result.output


# ---------------------------------------------------------------- mixed 5-type


def test_benchmark_mixed_5_types(tmp_path: Path, monkeypatch):
    """v1.4: mixed = 8-type cycle; count=5 → first 5 types (invoice, contract, quote, receipt, credit_note)."""
    result, _ = _run_benchmark(
        tmp_path, monkeypatch,
        ["--count", "5", "--doc-type", "mixed", "--threshold", "0.90"],
    )
    assert result.exit_code == 0, result.output
    assert "PASSED" in result.output
    # Classifier accuracy should be reported
    assert "classification" in result.output.lower()


def test_benchmark_mixed_verbose(tmp_path: Path, monkeypatch):
    """Verbose output should show doc_type for each record."""
    result, _ = _run_benchmark(
        tmp_path, monkeypatch,
        ["--count", "5", "--doc-type", "mixed", "--verbose", "--threshold", "0.90"],
    )
    assert result.exit_code == 0, result.output
    # Verbose table contains type column
    assert "invoice" in result.output.lower()
    assert "contract" in result.output.lower()
    assert "quote" in result.output.lower()
    assert "receipt" in result.output.lower()
    assert "credit_note" in result.output.lower()


# ---------------------------------------------------------------- invalid input


def test_benchmark_invalid_doc_type(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(
        app, ["benchmark", "--count", "1", "--doc-type", "bogus"]
    )
    assert result.exit_code == 2
    assert "doc-type" in result.output.lower()


def test_benchmark_threshold_out_of_range(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(
        app,
        ["benchmark", "--count", "1", "--doc-type", "invoice",
         "--threshold", "2.5"],
    )
    assert result.exit_code == 2
