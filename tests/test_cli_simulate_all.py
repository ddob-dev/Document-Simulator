"""CLI tests for `invoicebot simulate --doc-type` (all 5 types – v1.3)."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from invoicebot.cli import app

runner = CliRunner()


# ---------------------------------------------------------------- helper


def _simulate(tmp_path: Path, monkeypatch, args: list[str]):
    """Run `invoicebot simulate <args>` inside tmp_path. Returns (result, pdf_dir)."""
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["simulate", *args])
    return result, tmp_path / "simulated" / "pdf"


# ---------------------------------------------------------------- per-type tests


def test_simulate_default_is_invoice(tmp_path: Path, monkeypatch):
    """No --doc-type → invoice default (backwards-compat)."""
    result, pdfs = _simulate(tmp_path, monkeypatch, ["--count", "2", "--seed", "42"])
    assert result.exit_code == 0, result.output
    assert len(list(pdfs.glob("RAC-*.pdf"))) == 2
    # No other prefixes
    assert len(list(pdfs.glob("CON-*.pdf"))) == 0
    assert len(list(pdfs.glob("QTE-*.pdf"))) == 0
    assert len(list(pdfs.glob("RCP-*.pdf"))) == 0
    assert len(list(pdfs.glob("CRN-*.pdf"))) == 0


def test_simulate_invoice_explicit(tmp_path: Path, monkeypatch):
    result, pdfs = _simulate(
        tmp_path, monkeypatch,
        ["--doc-type", "invoice", "--count", "2", "--seed", "42"],
    )
    assert result.exit_code == 0, result.output
    assert len(list(pdfs.glob("RAC-*.pdf"))) == 2


def test_simulate_contract(tmp_path: Path, monkeypatch):
    result, pdfs = _simulate(
        tmp_path, monkeypatch,
        ["--doc-type", "contract", "--count", "2", "--seed", "42"],
    )
    assert result.exit_code == 0, result.output
    assert len(list(pdfs.glob("CON-*.pdf"))) == 2


def test_simulate_quote(tmp_path: Path, monkeypatch):
    result, pdfs = _simulate(
        tmp_path, monkeypatch,
        ["--doc-type", "quote", "--count", "2", "--seed", "42"],
    )
    assert result.exit_code == 0, result.output
    assert len(list(pdfs.glob("QTE-*.pdf"))) == 2


def test_simulate_receipt(tmp_path: Path, monkeypatch):
    result, pdfs = _simulate(
        tmp_path, monkeypatch,
        ["--doc-type", "receipt", "--count", "2", "--seed", "42"],
    )
    assert result.exit_code == 0, result.output
    assert len(list(pdfs.glob("RCP-*.pdf"))) == 2


def test_simulate_credit_note(tmp_path: Path, monkeypatch):
    result, pdfs = _simulate(
        tmp_path, monkeypatch,
        ["--doc-type", "credit_note", "--count", "2", "--seed", "42"],
    )
    assert result.exit_code == 0, result.output
    assert len(list(pdfs.glob("CRN-*.pdf"))) == 2


# ---------------------------------------------------------------- mixed 5-type cycle


def test_simulate_mixed_5_types(tmp_path: Path, monkeypatch):
    """v1.4: with count=5, mixed produces first 5 of the 8-type cycle."""
    result, pdfs = _simulate(
        tmp_path, monkeypatch,
        ["--doc-type", "mixed", "--count", "5", "--seed", "42"],
    )
    assert result.exit_code == 0, result.output
    assert len(list(pdfs.glob("RAC-*.pdf"))) == 1
    assert len(list(pdfs.glob("CON-*.pdf"))) == 1
    assert len(list(pdfs.glob("QTE-*.pdf"))) == 1
    assert len(list(pdfs.glob("RCP-*.pdf"))) == 1
    assert len(list(pdfs.glob("CRN-*.pdf"))) == 1
    # New types not present (count=5 stops after credit_note)
    assert len(list(pdfs.glob("PO-*.pdf"))) == 0
    assert len(list(pdfs.glob("DN-*.pdf"))) == 0
    assert len(list(pdfs.glob("PF-*.pdf"))) == 0


def test_simulate_mixed_8_types(tmp_path: Path, monkeypatch):
    """v1.4: mixed cycles through all 8 doc types."""
    result, pdfs = _simulate(
        tmp_path, monkeypatch,
        ["--doc-type", "mixed", "--count", "8", "--seed", "42"],
    )
    assert result.exit_code == 0, result.output
    assert len(list(pdfs.glob("RAC-*.pdf"))) == 1
    assert len(list(pdfs.glob("CON-*.pdf"))) == 1
    assert len(list(pdfs.glob("QTE-*.pdf"))) == 1
    assert len(list(pdfs.glob("RCP-*.pdf"))) == 1
    assert len(list(pdfs.glob("CRN-*.pdf"))) == 1
    assert len(list(pdfs.glob("PO-*.pdf"))) == 1
    assert len(list(pdfs.glob("DN-*.pdf"))) == 1
    assert len(list(pdfs.glob("PF-*.pdf"))) == 1


def test_simulate_mixed_16_types(tmp_path: Path, monkeypatch):
    """16 docs = 2 of each of the 8 types."""
    result, pdfs = _simulate(
        tmp_path, monkeypatch,
        ["--doc-type", "mixed", "--count", "16", "--seed", "42"],
    )
    assert result.exit_code == 0, result.output
    for prefix in ("RAC", "CON", "QTE", "RCP", "CRN", "PO", "DN", "PF"):
        assert len(list(pdfs.glob(f"{prefix}-*.pdf"))) == 2


# ---------------------------------------------------------------- invalid input


def test_simulate_invalid_doc_type(tmp_path: Path, monkeypatch):
    result, _ = _simulate(
        tmp_path, monkeypatch,
        ["--doc-type", "bogus", "--count", "1"],
    )
    assert result.exit_code == 2
    assert "doc-type" in result.output.lower()


def test_simulate_count_zero_rejected(tmp_path: Path, monkeypatch):
    result, _ = _simulate(
        tmp_path, monkeypatch,
        ["--doc-type", "invoice", "--count", "0"],
    )
    assert result.exit_code == 2


# ---------------------------------------------------------------- purchase order, delivery note, proforma invoice

def test_simulate_purchase_order(tmp_path: Path, monkeypatch):
    result, pdfs = _simulate(
        tmp_path, monkeypatch,
        ["--doc-type", "purchase_order", "--count", "2", "--seed", "42"],
    )
    assert result.exit_code == 0, result.output
    assert len(list(pdfs.glob("PO-*.pdf"))) == 2


def test_simulate_delivery_note(tmp_path: Path, monkeypatch):
    result, pdfs = _simulate(
        tmp_path, monkeypatch,
        ["--doc-type", "delivery_note", "--count", "2", "--seed", "42"],
    )
    assert result.exit_code == 0, result.output
    assert len(list(pdfs.glob("DN-*.pdf"))) == 2


def test_simulate_proforma_invoice(tmp_path: Path, monkeypatch):
    result, pdfs = _simulate(
        tmp_path, monkeypatch,
        ["--doc-type", "proforma_invoice", "--count", "2", "--seed", "42"],
    )
    assert result.exit_code == 0, result.output
    assert len(list(pdfs.glob("PF-*.pdf"))) == 2
