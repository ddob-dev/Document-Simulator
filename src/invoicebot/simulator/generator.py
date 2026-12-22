"""Main orchestrator for invoice, contract, quote, receipt, credit note PDFs."""

from __future__ import annotations

import json
import random
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from loguru import logger

from .contract_templates import render_contract
from .credit_note_templates import render_credit_note
from .data import (
    random_company,
    random_contract_extras,
    random_credit_reason,
    random_item,
    random_payment_method,
    random_person_name,
    random_quote_terms,
)
from .manifest import write_manifest
from .quote_templates import render_quote
from .receipt_templates import render_receipt
from .scanner import degrade_pdf
from .templates import render_invoice

GENERATOR_VERSION = "0.3.0"

_VAT_RATES = ("22.00", "22.00", "22.00", "9.50", "5.00", "0.00")
_PAYMENT_TERMS = (8, 15, 30)
_TEMPLATE_KEYS = ("A", "B", "C")

# Contract-only
_CONTRACT_PAYMENT_TERMS = (8, 15, 30, 45, 60, 90)
_CONTRACT_DURATIONS_MONTHS = (6, 12, 18, 24, 36)

# Document type ordering for mixed mode
_DOC_TYPE_CYCLE = (
    "invoice", "contract", "quote", "receipt", "credit_note",
)

_VALID_DOC_TYPES = _DOC_TYPE_CYCLE + ("mixed",)


# ---------------------------------------------------------------- invoice builder


def _build_invoice_data(rng: random.Random, invoice_number: str) -> dict:
    """Assemble one full Invoice-shaped dict + line items."""
    year = rng.choice([2024, 2025])
    invoice_date = date(year, rng.randint(1, 12), rng.randint(1, 28))
    due_date = invoice_date + timedelta(days=rng.choice(_PAYMENT_TERMS))

    vendor = random_company(rng)
    customer = random_company(rng)
    guard = 0
    while customer["name"] == vendor["name"] and guard < 10:
        customer = random_company(rng)
        guard += 1

    n_lines = rng.randint(1, 8)
    lines: list[dict] = []
    net_total = Decimal("0")
    for _ in range(n_lines):
        raw = random_item(rng)
        qty = Decimal(raw["quantity"])
        unit_price = Decimal(raw["unit_price_cents"]) / Decimal("100")
        line_total = (qty * unit_price).quantize(Decimal("0.01"))
        lines.append({
            "description": raw["description"],
            "quantity": str(qty),
            "unit_price": f"{unit_price:.2f}",
            "total": f"{line_total:.2f}",
        })
        net_total += line_total

    net_total = net_total.quantize(Decimal("0.01"))
    vat_rate = Decimal(rng.choice(_VAT_RATES))
    vat_amount = (net_total * vat_rate / Decimal("100")).quantize(Decimal("0.01"))
    gross = (net_total + vat_amount).quantize(Decimal("0.01"))

    reference = f"TI00 {rng.randint(100000, 999999)}"

    return {
        "invoice_number": invoice_number,
        "invoice_date": invoice_date.isoformat(),
        "due_date": due_date.isoformat(),
        "vendor_name": vendor["name"],
        "vendor_vat_id": vendor["vat"],
        "vendor_address": vendor["address"],
        "vendor_iban": vendor["iban"],
        "customer_name": customer["name"],
        "customer_vat_id": customer["vat"],
        "amount_net": f"{net_total:.2f}",
        "amount_vat": f"{vat_amount:.2f}",
        "amount_gross": f"{gross:.2f}",
        "vat_rate": f"{vat_rate:.2f}",
        "currency": "EUR",
        "lines": lines,
        "reference": reference,
        "payment_purpose": f"Payment for invoice {invoice_number}",
        "notes": None,
    }


# ---------------------------------------------------------------- contract builder


def _build_contract_data(rng: random.Random, contract_number: str) -> dict:
    """Assemble one full Contract-shaped dict."""
    year = rng.choice([2024, 2025])
    contract_date = date(year, rng.randint(1, 12), rng.randint(1, 28))
    effective_date = contract_date + timedelta(days=rng.randint(0, 30))
    duration_months = rng.choice(_CONTRACT_DURATIONS_MONTHS)
    end_date = effective_date + timedelta(days=duration_months * 30)

    party_a = random_company(rng)
    party_b = random_company(rng)
    guard = 0
    while party_b["name"] == party_a["name"] and guard < 10:
        party_b = random_company(rng)
        guard += 1

    contract_value = Decimal(rng.randint(100000, 10000000)) / Decimal("100")
    payment_terms = rng.choice(_CONTRACT_PAYMENT_TERMS)

    extras = random_contract_extras(rng)

    return {
        "contract_number": contract_number,
        "contract_date": contract_date.isoformat(),
        "effective_date": effective_date.isoformat(),
        "end_date": end_date.isoformat(),
        "party_a_name": party_a["name"],
        "party_a_vat_id": party_a["vat"],
        "party_a_address": party_a["address"],
        "party_b_name": party_b["name"],
        "party_b_vat_id": party_b["vat"],
        "party_b_address": party_b["address"],
        "contract_value": f"{contract_value:.2f}",
        "currency": "EUR",
        "payment_terms": payment_terms,
        "contract_type": extras["contract_type"],
        "key_obligations": extras["key_obligations"],
        "termination_terms": extras["termination_terms"],
    }


# ---------------------------------------------------------------- quote builder


def _build_quote_data(rng: random.Random, quote_number: str) -> dict:
    """Assemble one full Quote-shaped dict."""
    year = rng.choice([2024, 2025])
    quote_date = date(year, rng.randint(1, 12), rng.randint(1, 28))
    valid_until = quote_date + timedelta(days=rng.randint(15, 60))

    vendor = random_company(rng)
    customer = random_company(rng)
    guard = 0
    while customer["name"] == vendor["name"] and guard < 10:
        customer = random_company(rng)
        guard += 1

    n_lines = rng.randint(1, 8)
    lines: list[dict] = []
    net_total = Decimal("0")
    for _ in range(n_lines):
        raw = random_item(rng)
        qty = Decimal(raw["quantity"])
        unit_price = Decimal(raw["unit_price_cents"]) / Decimal("100")
        line_total = (qty * unit_price).quantize(Decimal("0.01"))
        lines.append({
            "description": raw["description"],
            "quantity": str(qty),
            "unit_price": f"{unit_price:.2f}",
            "total": f"{line_total:.2f}",
        })
        net_total += line_total

    net_total = net_total.quantize(Decimal("0.01"))
    vat_rate = Decimal(rng.choice(_VAT_RATES))
    vat_amount = (net_total * vat_rate / Decimal("100")).quantize(Decimal("0.01"))
    gross = (net_total + vat_amount).quantize(Decimal("0.01"))

    return {
        "quote_number": quote_number,
        "quote_date": quote_date.isoformat(),
        "valid_until": valid_until.isoformat(),
        "vendor_name": vendor["name"],
        "vendor_vat_id": vendor["vat"],
        "vendor_address": vendor["address"],
        "customer_name": customer["name"],
        "customer_vat_id": customer["vat"],
        "customer_address": customer["address"],
        "amount_net": f"{net_total:.2f}",
        "amount_vat": f"{vat_amount:.2f}",
        "amount_gross": f"{gross:.2f}",
        "vat_rate": f"{vat_rate:.2f}",
        "currency": "EUR",
        "lines": lines,
        "terms": random_quote_terms(rng),
    }


# ---------------------------------------------------------------- receipt builder


def _build_receipt_data(rng: random.Random, receipt_number: str) -> dict:
    """Assemble one full Receipt-shaped dict (no line items)."""
    year = rng.choice([2024, 2025])
    receipt_date = date(year, rng.randint(1, 12), rng.randint(1, 28))

    # Payee is a company, payer is a person
    payee = random_company(rng)
    payer_name = random_person_name(rng)

    # Amount between 10.00 and 5000.00 EUR
    amount = Decimal(rng.randint(1000, 500000)) / Decimal("100")

    # Reference: sometimes invoice number, sometimes None
    if rng.random() < 0.5:
        reference = f"RAC-{year}-{rng.randint(1, 999):04d}"
    else:
        reference = None

    return {
        "receipt_number": receipt_number,
        "receipt_date": receipt_date.isoformat(),
        "payer_name": payer_name,
        "payee_name": payee["name"],
        "payee_vat_id": payee["vat"],
        "amount": f"{amount:.2f}",
        "currency": "EUR",
        "payment_method": random_payment_method(rng),
        "reference": reference,
    }


# ---------------------------------------------------------------- credit note builder


def _build_credit_note_data(rng: random.Random, credit_number: str) -> dict:
    """Assemble one full CreditNote-shaped dict."""
    year = rng.choice([2024, 2025])
    credit_date = date(year, rng.randint(1, 12), rng.randint(1, 28))

    vendor = random_company(rng)
    customer = random_company(rng)
    guard = 0
    while customer["name"] == vendor["name"] and guard < 10:
        customer = random_company(rng)
        guard += 1

    n_lines = rng.randint(1, 6)
    lines: list[dict] = []
    net_total = Decimal("0")
    for _ in range(n_lines):
        raw = random_item(rng)
        qty = Decimal(raw["quantity"])
        unit_price = Decimal(raw["unit_price_cents"]) / Decimal("100")
        line_total = (qty * unit_price).quantize(Decimal("0.01"))
        lines.append({
            "description": raw["description"],
            "quantity": str(qty),
            "unit_price": f"{unit_price:.2f}",
            "total": f"{line_total:.2f}",
        })
        net_total += line_total

    net_total = net_total.quantize(Decimal("0.01"))
    vat_rate = Decimal(rng.choice(_VAT_RATES))
    vat_amount = (net_total * vat_rate / Decimal("100")).quantize(Decimal("0.01"))
    gross = (net_total + vat_amount).quantize(Decimal("0.01"))

    # Original invoice reference (optional)
    if rng.random() < 0.7:
        original_invoice_number = f"RAC-{year}-{rng.randint(1, 999):04d}"
    else:
        original_invoice_number = None

    return {
        "credit_number": credit_number,
        "credit_date": credit_date.isoformat(),
        "vendor_name": vendor["name"],
        "vendor_vat_id": vendor["vat"],
        "vendor_address": vendor["address"],
        "customer_name": customer["name"],
        "customer_vat_id": customer["vat"],
        "customer_address": customer["address"],
        "amount_net": f"{net_total:.2f}",
        "amount_vat": f"{vat_amount:.2f}",
        "amount_gross": f"{gross:.2f}",
        "vat_rate": f"{vat_rate:.2f}",
        "currency": "EUR",
        "original_invoice_number": original_invoice_number,
        "reason": random_credit_reason(rng),
        "lines": lines,
    }


# ---------------------------------------------------------------- public API


def generate(
    count: int = 50,
    out_dir: Path | str = Path("simulated"),
    seed: int = 42,
    with_scans: bool = False,
    template: str = "mixed",
    doc_type: str = "invoice",
) -> dict:
    """Generate ``count`` synthetic document PDFs with ground-truth JSON.

    Args:
        count: Number of documents to generate (>= 1).
        out_dir: Root output directory.
        seed: Random seed for reproducibility.
        with_scans: Also produce degraded "scanned" PDFs.
        template: "A" | "B" | "C" | "mixed" – applies to invoices only;
            other types use a single template.
        doc_type: One of: invoice, contract, quote, receipt, credit_note,
            or "mixed" (cycles through all 5 types).

    Returns:
        Manifest dict (also written to <out_dir>/manifest.json).
    """
    if count < 1:
        raise ValueError("count must be >= 1")
    if doc_type not in _VALID_DOC_TYPES:
        raise ValueError(
            f"doc_type must be one of {_VALID_DOC_TYPES}, got {doc_type!r}"
        )
    if template != "mixed" and template not in _TEMPLATE_KEYS:
        raise ValueError(f"template must be A, B, C or 'mixed', got {template!r}")

    out_dir = Path(out_dir)
    pdf_dir = out_dir / "pdf"
    gt_dir = out_dir / "ground_truth"
    pdf_scanned_dir = out_dir / "pdf_scanned"

    pdf_dir.mkdir(parents=True, exist_ok=True)
    gt_dir.mkdir(parents=True, exist_ok=True)
    if with_scans:
        pdf_scanned_dir.mkdir(parents=True, exist_ok=True)

    rng = random.Random(seed)
    entries: list[dict] = []
    start_year = 2024 if seed % 2 == 0 else 2025

    # Decide document types for each position
    if doc_type == "mixed":
        types = [
            _DOC_TYPE_CYCLE[i % len(_DOC_TYPE_CYCLE)]
            for i in range(count)
        ]
    else:
        types = [doc_type] * count

    counters: dict[str, int] = {
        "invoice": 0, "contract": 0, "quote": 0, "receipt": 0, "credit_note": 0,
    }
    prefixes: dict[str, str] = {
        "invoice": "RAC",
        "contract": "CON",
        "quote": "QTE",
        "receipt": "RCP",
        "credit_note": "CRN",
    }
    field_name: dict[str, str] = {
        "invoice": "invoice_number",
        "contract": "contract_number",
        "quote": "quote_number",
        "receipt": "receipt_number",
        "credit_note": "credit_number",
    }
    builders = {
        "invoice": _build_invoice_data,
        "contract": _build_contract_data,
        "quote": _build_quote_data,
        "receipt": _build_receipt_data,
        "credit_note": _build_credit_note_data,
    }
    renderers = {
        "invoice": None,  # special – uses render_invoice(tpl, ...)
        "contract": render_contract,
        "quote": render_quote,
        "receipt": render_receipt,
        "credit_note": render_credit_note,
    }

    for dtype in types:
        counters[dtype] += 1
        number = f"{prefixes[dtype]}-{start_year}-{counters[dtype]:04d}"
        data = builders[dtype](rng, number)

        pdf_path = pdf_dir / f"{number}.pdf"

        if dtype == "invoice":
            tpl = rng.choice(_TEMPLATE_KEYS) if template == "mixed" else template
            render_invoice(tpl, data, pdf_path)
        else:
            tpl = dtype  # single template per non-invoice type
            renderers[dtype](data, pdf_path)

        gt_path = gt_dir / f"{number}.json"
        gt_path.write_text(
            json.dumps(data, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

        entry = {
            "doc_type": dtype,
            field_name[dtype]: number,
            "template": tpl,
            "pdf": str(pdf_path.relative_to(out_dir)),
            "ground_truth": str(gt_path.relative_to(out_dir)),
        }

        if with_scans:
            scanned_path = pdf_scanned_dir / f"{number}.pdf"
            degrade_pdf(pdf_path, scanned_path, rng)
            entry["scanned_pdf"] = str(scanned_path.relative_to(out_dir))

        entries.append(entry)

    manifest_path = out_dir / "manifest.json"
    write_manifest(
        manifest_path,
        entries=entries,
        seed=seed,
        version=GENERATOR_VERSION,
        with_scans=with_scans,
    )

    return json.loads(manifest_path.read_text(encoding="utf-8"))
