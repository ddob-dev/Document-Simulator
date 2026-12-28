"""CLI tests for `invoicebot benchmark` with all 8 doc types (v1.4 step 7)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from invoicebot.cli import app

runner = CliRunner()


def _setup_prompts(tmp_path: Path) -> None:
    p = tmp_path / "config" / "prompts"
    p.mkdir(parents=True, exist_ok=True)
    for dt in (
        "invoice", "contract", "quote", "receipt", "credit_note",
        "purchase_order", "delivery_note", "proforma_invoice",
    ):
        (p / f"{dt}_v1.0.txt").write_text(
            f"Extract {dt} from: {{{dt}_text}}\nJSON:", encoding="utf-8"
        )
        (p / f"{dt}_simple.txt").write_text(
            f"Simple {dt}: {{{dt}_text}}\nJSON:", encoding="utf-8"
        )


def _make_fake_call(sim_dir: Path):
    def fake_call(llm, system_prompt, user_prompt):
        m = re.search(r"(RAC|CON|QTE|RCP|CRN|PO|DN|PF)-\d{4}-\d{4}", user_prompt)
        if not m:
            raise ValueError(f"no doc number in prompt: {user_prompt[:200]!r}")
        number = m.group(0)
        gt_path = sim_dir / "ground_truth" / f"{number}.json"
        if not gt_path.exists():
            raise ValueError(f"ground truth not found: {gt_path}")
        return gt_path.read_text(encoding="utf-8")
    return fake_call


def _common_patches():
    return (
        patch("invoicebot.cli.is_ollama_available", return_value=True),
        patch("invoicebot.cli.has_model", return_value=True),
    )


def _run_benchmark(tmp_path: Path, monkeypatch, extra_args: list[str]):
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


def test_benchmark_purchase_order(tmp_path: Path, monkeypatch):
    result, _ = _run_benchmark(
        tmp_path, monkeypatch,
        ["--count", "2", "--doc-type", "purchase_order", "--threshold", "0.90"],
    )
    assert result.exit_code == 0, result.output
    assert "PASSED" in result.output


def test_benchmark_delivery_note(tmp_path: Path, monkeypatch):
    result, _ = _run_benchmark(
        tmp_path, monkeypatch,
        ["--count", "2", "--doc-type", "delivery_note", "--threshold", "0.90"],
    )
    assert result.exit_code == 0, result.output
    assert "PASSED" in result.output


def test_benchmark_proforma_invoice(tmp_path: Path, monkeypatch):
    result, _ = _run_benchmark(
        tmp_path, monkeypatch,
        ["--count", "2", "--doc-type", "proforma_invoice", "--threshold", "0.90"],
    )
    assert result.exit_code == 0, result.output
    assert "PASSED" in result.output


# ---------------------------------------------------------------- mixed 8-type


def test_benchmark_mixed_8_types(tmp_path: Path, monkeypatch):
    """Mixed = 8-type cycle (invoice → contract → quote → receipt → credit_note → PO → DN → PF)."""
    result, _ = _run_benchmark(
        tmp_path, monkeypatch,
        ["--count", "8", "--doc-type", "mixed", "--threshold", "0.90"],
    )
    assert result.exit_code == 0, result.output
    assert "PASSED" in result.output
    assert "classification" in result.output.lower()