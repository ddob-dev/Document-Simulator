"""CLI tests for `invoicebot process` with all 8 doc types (v1.4 step 6)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from invoicebot.cli import app
from invoicebot.extractors import DocumentResult
from invoicebot.models import (
    DeliveryNote,
    ProformaInvoice,
    PurchaseOrder,
)
from invoicebot.simulator import generate

runner = CliRunner()


# ---------------------------------------------------------------- helpers


def _mock_result(model_obj, doc_type: str) -> DocumentResult:
    return DocumentResult(
        document=model_obj,
        doc_type=doc_type,
        raw_response=json.dumps(model_obj.model_dump(mode="json")),
        model="fake",
        prompt_version=f"{doc_type}_v1.0",
        duration_ms=100,
        retries=0,
        fallback_used=False,
        temperature=0.0,
    )


def _prepare_inbox(tmp_path: Path, doc_type: str) -> tuple[Path, dict]:
    """Generate one doc, copy to inbox, return (pdf_path, gt)."""
    generate(count=1, out_dir=tmp_path / "sim", seed=42, doc_type=doc_type)
    prefix = {
        "purchase_order": "PO",
        "delivery_note": "DN",
        "proforma_invoice": "PF",
    }[doc_type]
    pdf = next((tmp_path / "sim" / "pdf").glob(f"{prefix}-*.pdf"))
    gt = json.loads(
        (tmp_path / "sim" / "ground_truth" / f"{pdf.stem}.json").read_text(
            encoding="utf-8"
        )
    )
    inbox = tmp_path / "inbox"
    inbox.mkdir(exist_ok=True)
    shutil.copy(pdf, inbox / pdf.name)
    return inbox / pdf.name, gt


# ---------------------------------------------------------------- per-type explicit


def test_process_purchase_order_explicit(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _pdf, gt = _prepare_inbox(tmp_path, "purchase_order")

    fake = _mock_result(PurchaseOrder(**gt), "purchase_order")
    with patch("invoicebot.cli.extract_document", return_value=fake) as mock_extract:
        result = runner.invoke(
            app, ["process", "inbox", "--doc-type", "purchase_order"]
        )

    assert result.exit_code == 0, result.output
    mock_extract.assert_called_once()
    assert mock_extract.call_args.args[1] == "purchase_order"

    processed = list((tmp_path / "processed").glob("*.json"))
    assert len(processed) == 1

    data = json.loads(processed[0].read_text(encoding="utf-8"))
    assert data["doc_type"] == "purchase_order"
    assert data["purchase_order"] is not None
    assert data["purchase_order"]["po_number"] == gt["po_number"]
    assert data["invoice"] is None
    assert data["contract"] is None
    assert data["quote"] is None
    assert data["receipt"] is None
    assert data["credit_note"] is None
    assert data["delivery_note"] is None
    assert data["proforma_invoice"] is None
    assert data["stage"] == "validated"
    assert data["validation"]["confidence"] == 1.0


def test_process_delivery_note_explicit(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _pdf, gt = _prepare_inbox(tmp_path, "delivery_note")

    fake = _mock_result(DeliveryNote(**gt), "delivery_note")
    with patch("invoicebot.cli.extract_document", return_value=fake) as mock_extract:
        result = runner.invoke(
            app, ["process", "inbox", "--doc-type", "delivery_note"]
        )

    assert result.exit_code == 0, result.output
    mock_extract.assert_called_once()
    assert mock_extract.call_args.args[1] == "delivery_note"

    data = json.loads(
        next((tmp_path / "processed").glob("*.json")).read_text(encoding="utf-8")
    )
    assert data["doc_type"] == "delivery_note"
    assert data["delivery_note"] is not None
    assert data["delivery_note"]["dn_number"] == gt["dn_number"]
    # Unit is random (pcs/kg/box/pack/...) – compare with ground truth
    assert data["delivery_note"]["lines"][0]["unit"] == gt["lines"][0]["unit"]
    # DN must NOT have amount fields
    assert "amount_net" not in data["delivery_note"]
    assert "amount_gross" not in data["delivery_note"]


def test_process_proforma_invoice_explicit(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _pdf, gt = _prepare_inbox(tmp_path, "proforma_invoice")

    fake = _mock_result(ProformaInvoice(**gt), "proforma_invoice")
    with patch("invoicebot.cli.extract_document", return_value=fake) as mock_extract:
        result = runner.invoke(
            app, ["process", "inbox", "--doc-type", "proforma_invoice"]
        )

    assert result.exit_code == 0, result.output
    mock_extract.assert_called_once()
    assert mock_extract.call_args.args[1] == "proforma_invoice"

    data = json.loads(
        next((tmp_path / "processed").glob("*.json")).read_text(encoding="utf-8")
    )
    assert data["doc_type"] == "proforma_invoice"
    assert data["proforma_invoice"] is not None
    assert data["proforma_invoice"]["proforma_number"] == gt["proforma_number"]
    assert data["proforma_invoice"]["valid_until"] == gt["valid_until"]


# ---------------------------------------------------------------- auto-detect


def test_process_auto_detects_purchase_order(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _pdf, gt = _prepare_inbox(tmp_path, "purchase_order")

    fake = _mock_result(PurchaseOrder(**gt), "purchase_order")
    with patch("invoicebot.cli.extract_document", return_value=fake) as mock_extract:
        result = runner.invoke(app, ["process", "inbox"])

    assert result.exit_code == 0, result.output
    mock_extract.assert_called_once()
    assert mock_extract.call_args.args[1] == "purchase_order"

    data = json.loads(
        next((tmp_path / "processed").glob("*.json")).read_text(encoding="utf-8")
    )
    assert data["doc_type"] == "purchase_order"
    assert data["doc_type_source"] == "auto"
    assert data["doc_type_signals"]["purchase_order_signals"] > 0


def test_process_auto_detects_delivery_note(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _pdf, gt = _prepare_inbox(tmp_path, "delivery_note")

    fake = _mock_result(DeliveryNote(**gt), "delivery_note")
    with patch("invoicebot.cli.extract_document", return_value=fake) as mock_extract:
        result = runner.invoke(app, ["process", "inbox"])

    assert result.exit_code == 0, result.output
    mock_extract.assert_called_once()
    assert mock_extract.call_args.args[1] == "delivery_note"

    data = json.loads(
        next((tmp_path / "processed").glob("*.json")).read_text(encoding="utf-8")
    )
    assert data["doc_type"] == "delivery_note"
    assert data["doc_type_source"] == "auto"


def test_process_auto_detects_proforma_invoice(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _pdf, gt = _prepare_inbox(tmp_path, "proforma_invoice")

    fake = _mock_result(ProformaInvoice(**gt), "proforma_invoice")
    with patch("invoicebot.cli.extract_document", return_value=fake) as mock_extract:
        result = runner.invoke(app, ["process", "inbox"])

    assert result.exit_code == 0, result.output
    mock_extract.assert_called_once()
    assert mock_extract.call_args.args[1] == "proforma_invoice"

    data = json.loads(
        next((tmp_path / "processed").glob("*.json")).read_text(encoding="utf-8")
    )
    assert data["doc_type"] == "proforma_invoice"
    assert data["doc_type_source"] == "auto"


# ---------------------------------------------------------------- mixed 8-type


def test_process_mixed_8_types_auto_detect(tmp_path: Path, monkeypatch):
    """8 mixed PDFs (1 per type) processed WITHOUT --doc-type."""
    monkeypatch.chdir(tmp_path)

    generate(count=8, out_dir=tmp_path / "sim", seed=42, doc_type="mixed")
    sim_pdfs = sorted((tmp_path / "sim" / "pdf").glob("*.pdf"))
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    for pdf in sim_pdfs:
        shutil.copy(pdf, inbox / pdf.name)

    # Build fake results map by prefix
    from invoicebot.models import (
        Contract, CreditNote, Invoice, Quote, Receipt,
    )
    fake_map = {
        "RAC": lambda gt: _mock_result(Invoice(**gt), "invoice"),
        "CON": lambda gt: _mock_result(Contract(**gt), "contract"),
        "QTE": lambda gt: _mock_result(Quote(**gt), "quote"),
        "RCP": lambda gt: _mock_result(Receipt(**gt), "receipt"),
        "CRN": lambda gt: _mock_result(CreditNote(**gt), "credit_note"),
        "PO":  lambda gt: _mock_result(PurchaseOrder(**gt), "purchase_order"),
        "DN":  lambda gt: _mock_result(DeliveryNote(**gt), "delivery_note"),
        "PF":  lambda gt: _mock_result(ProformaInvoice(**gt), "proforma_invoice"),
    }

    def fake_extract_document(text, doc_type, **kw):
        # Look up ground truth by number in text
        import re
        m = re.search(r"(RAC|CON|QTE|RCP|CRN|PO|DN|PF)-\d{4}-\d{4}", text)
        if not m:
            raise AssertionError(f"No doc number in text: {text[:200]}")
        number = m.group(0)
        gt_path = tmp_path / "sim" / "ground_truth" / f"{number}.json"
        gt = json.loads(gt_path.read_text(encoding="utf-8"))
        prefix = number.split("-")[0]
        return fake_map[prefix](gt)

    with patch(
        "invoicebot.cli.extract_document", side_effect=fake_extract_document
    ):
        result = runner.invoke(app, ["process", "inbox"])

    assert result.exit_code == 0, result.output

    processed = list((tmp_path / "processed").glob("*.json"))
    assert len(processed) == 8

    doc_types = set()
    for f in processed:
        data = json.loads(f.read_text(encoding="utf-8"))
        doc_types.add(data["doc_type"])
    assert doc_types == {
        "invoice", "contract", "quote", "receipt", "credit_note",
        "purchase_order", "delivery_note", "proforma_invoice",
    }


# ---------------------------------------------------------------- validation


def test_process_invalid_doc_type(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "inbox").mkdir()
    result = runner.invoke(
        app, ["process", "inbox", "--doc-type", "bogus"]
    )
    assert result.exit_code == 2
    assert "doc-type" in result.output.lower()


# ---------------------------------------------------------------- show for new types


@pytest.mark.parametrize(
    "doc_type,expected_number_key",
    [
        ("purchase_order", "po_number"),
        ("delivery_note", "dn_number"),
        ("proforma_invoice", "proforma_number"),
    ],
)
def test_show_displays_new_types(
    tmp_path: Path, monkeypatch, doc_type: str, expected_number_key: str,
):
    monkeypatch.chdir(tmp_path)
    _pdf, gt = _prepare_inbox(tmp_path, doc_type)

    model_cls = {
        "purchase_order": PurchaseOrder,
        "delivery_note": DeliveryNote,
        "proforma_invoice": ProformaInvoice,
    }[doc_type]
    fake = _mock_result(model_cls(**gt), doc_type)

    with patch("invoicebot.cli.extract_document", return_value=fake):
        result_proc = runner.invoke(
            app, ["process", "inbox", "--doc-type", doc_type]
        )
    assert result_proc.exit_code == 0

    processed = list((tmp_path / "processed").glob("*.json"))
    doc_id = processed[0].stem

    result_show = runner.invoke(app, ["show", doc_id])
    assert result_show.exit_code == 0, result_show.output
    assert gt[expected_number_key] in result_show.output