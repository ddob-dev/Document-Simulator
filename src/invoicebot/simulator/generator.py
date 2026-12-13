"""Main orchestrator for invoice PDF generation."""

from __future__ import annotations

import json
import random
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from .data import random_company, random_item
from .manifest import write_manifest
from .scanner import degrade_pdf
from .templates import render_invoice

GENERATOR_VERSION = "0.1.0"

_VAT_RATES = ("22.00", "22.00", "22.00", "9.50", "5.00", "0.00")
_PAYMENT_TERMS = (8, 15, 30)
_TEMPLATE_KEYS = ("A", "B", "C")


# ---------------------------------------------------------------- data builder


def _build_invoice_data(rng: random.Random, invoice_number: str) -> dict:
    """Assemble one full Invoice-shaped dict + line items."""
    year = rng.choice([2024, 2025])
    invoice_date = date(year, rng.randint(1, 12), rng.randint(1, 28))
    due_date = invoice_date + timedelta(days=rng.choice(_PAYMENT_TERMS))

    vendor = random_company(rng)
    customer = random_company(rng)
    # ensure vendor and customer are different
    guard = 0
    while customer["name"] == vendor["name"] and guard < 10:
        customer = random_company(rng)
        guard += 1

    # line items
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


# ---------------------------------------------------------------- public API


def generate(
    count: int = 50,
    out_dir: Path | str = Path("simulated"),
    seed: int = 42,
    with_scans: bool = False,
    template: str = "mixed",
) -> dict:
    """Generate `count` synthetic invoice PDFs with ground-truth JSON.

    Args:
        count: Number of invoices to generate (>= 1).
        out_dir: Root output directory.
        seed: Random seed for reproducibility.
        with_scans: Also produce degraded "scanned" PDFs.
        template: "A" | "B" | "C" | "mixed".

    Returns:
        Manifest dict (also written to <out_dir>/manifest.json).
    """
    if count < 1:
        raise ValueError("count must be >= 1")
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
    start_year = 2024 if seed % 2 == 0 else 2025  # deterministic start year

    for i in range(1, count + 1):
        invoice_number = f"RAC-{start_year}-{i:04d}"
        data = _build_invoice_data(rng, invoice_number)

        tpl = rng.choice(_TEMPLATE_KEYS) if template == "mixed" else template
        pdf_path = pdf_dir / f"{invoice_number}.pdf"
        render_invoice(tpl, data, pdf_path)

        gt_path = gt_dir / f"{invoice_number}.json"
        gt_path.write_text(
            json.dumps(data, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

        entry = {
            "invoice_number": invoice_number,
            "template": tpl,
            "pdf": str(pdf_path.relative_to(out_dir)),
            "ground_truth": str(gt_path.relative_to(out_dir)),
        }

        if with_scans:
            scanned_path = pdf_scanned_dir / f"{invoice_number}.pdf"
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