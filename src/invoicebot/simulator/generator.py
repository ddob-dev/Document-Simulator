"""Main orchestrator for 8 document types (invoices, contracts, quotes, receipts, credit notes, POs, DNs, pro-forma invoices)."""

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
    random_dn_notes,
    random_dn_unit,
    random_item,
    random_payment_method,
    random_person_name,
    random_po_terms,
    random_quote_terms,
)
from .delivery_note_templates import render_delivery_note
from .manifest import write_manifest
from .proforma_invoice_templates import render_proforma_invoice
from .purchase_order_templates import render_purchase_order
from .quote_templates import render_quote
from .receipt_templates import render_receipt
from .scanner import degrade_pdf
from .templates import render_invoice

GENERATOR_VERSION = "0.4.0"

_VAT_RATES = ("22.00", "22.00", "22.00", "9.50", "5.00", "0.00")
_PAYMENT_TERMS = (8, 15, 30)
_TEMPLATE_KEYS = ("A", "B", "C")

# Contract-only
_CONTRACT_PAYMENT_TERMS = (8, 15, 30, 45, 60, 90)
_CONTRACT_DURATIONS_MONTHS = (6, 12, 18, 24, 36)

# Document type ordering for mixed mode
_DOC_TYPE_CYCLE = (
    "invoice",
    "contract",
    "quote",
    "receipt",
    "credit_note",
    "purchase_order",
    "delivery_note",
    "proforma_invoice",
)

_VALID_DOC_TYPES = _DOC_TYPE_CYCLE + ("mixed",)


# ---------------------------------------------------------------- shared line builder


def _build_lines(rng: random.Random, n_lines: int) -> tuple[list[dict], Decimal]:
    """Build n_lines line items with prices. Returns (lines, net_total)."""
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
    return lines, net_total.quantize(Decimal("0.01"))


def _compute_totals(
    net_total: Decimal, vat_rate: Decimal
) -> tuple[Decimal, Decimal]:
    """Compute (vat_amount, gross) from net_total and vat_rate."""
    vat_amount = (net_total * vat_rate / Decimal("100")).quantize(Decimal("0.01"))
    gross = (net_total + vat_amount).quantize(Decimal("0.01"))
    return vat_amount, gross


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

    lines, net_total = _build_lines(rng, rng.randint(1, 8))
    vat_rate = Decimal(rng.choice(_VAT_RATES))
    vat_amount, gross = _compute_totals(net_total, vat_rate)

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
        "reference": f"TI00 {rng.randint(100000, 999999)}",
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

    lines, net_total = _build_lines(rng, rng.randint(1, 8))
    vat_rate = Decimal(rng.choice(_VAT_RATES))
    vat_amount, gross = _compute_totals(net_total, vat_rate)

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

    payee = random_company(rng)
    payer_name = random_person_name(rng)
    amount = Decimal(rng.randint(1000, 500000)) / Decimal("100")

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

    lines, net_total = _build_lines(rng, rng.randint(1, 6))
    vat_rate = Decimal(rng.choice(_VAT_RATES))
    vat_amount, gross = _compute_totals(net_total, vat_rate)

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


# ---------------------------------------------------------------- purchase order builder


def _build_purchase_order_data(rng: random.Random, po_number: str) -> dict:
    """Assemble one full PurchaseOrder-shaped dict."""
    year = rng.choice([2024, 2025])
    po_date = date(year, rng.randint(1, 12), rng.randint(1, 28))
    delivery_date = po_date + timedelta(days=rng.randint(5, 30))

    supplier = random_company(rng)
    buyer = random_company(rng)
    guard = 0
    while buyer["name"] == supplier["name"] and guard < 10:
        buyer = random_company(rng)
        guard += 1

    lines, net_total = _build_lines(rng, rng.randint(1, 6))
    vat_rate = Decimal(rng.choice(_VAT_RATES))
    vat_amount, gross = _compute_totals(net_total, vat_rate)

    reference = (
        f"RAC-{year}-{rng.randint(1, 999):04d}"
        if rng.random() < 0.5
        else None
    )

    return {
        "po_number": po_number,
        "po_date": po_date.isoformat(),
        "delivery_date": delivery_date.isoformat(),
        "supplier_name": supplier["name"],
        "supplier_vat_id": supplier["vat"],
        "supplier_address": supplier["address"],
        "buyer_name": buyer["name"],
        "buyer_vat_id": buyer["vat"],
        "buyer_address": buyer["address"],
        "amount_net": f"{net_total:.2f}",
        "amount_vat": f"{vat_amount:.2f}",
        "amount_gross": f"{gross:.2f}",
        "vat_rate": f"{vat_rate:.2f}",
        "currency": "EUR",
        "lines": lines,
        "terms": random_po_terms(rng),
        "reference": reference,
    }


# ---------------------------------------------------------------- delivery note builder


def _build_delivery_note_data(rng: random.Random, dn_number: str) -> dict:
    """Assemble one full DeliveryNote-shaped dict – NO PRICES."""
    year = rng.choice([2024, 2025])
    dn_date = date(year, rng.randint(1, 12), rng.randint(1, 28))
    delivery_date = dn_date + timedelta(days=rng.randint(0, 10))

    vendor = random_company(rng)
    customer = random_company(rng)
    guard = 0
    while customer["name"] == vendor["name"] and guard < 10:
        customer = random_company(rng)
        guard += 1

    # DN lines: description, quantity, unit ONLY (NO prices!)
    n_lines = rng.randint(1, 8)
    lines: list[dict] = []
    for _ in range(n_lines):
        raw = random_item(rng)
        lines.append({
            "description": raw["description"],
            "quantity": str(raw["quantity"]),
            "unit": random_dn_unit(rng),
        })

    # Reference: sometimes PO or invoice number, sometimes None
    if rng.random() < 0.5:
        prefix = rng.choice(["PO", "RAC"])
        reference = f"{prefix}-{year}-{rng.randint(1, 999):04d}"
    else:
        reference = None

    return {
        "dn_number": dn_number,
        "dn_date": dn_date.isoformat(),
        "delivery_date": delivery_date.isoformat(),
        "vendor_name": vendor["name"],
        "vendor_vat_id": vendor["vat"],
        "vendor_address": vendor["address"],
        "customer_name": customer["name"],
        "customer_vat_id": customer["vat"],
        "customer_address": customer["address"],
        "reference": reference,
        "lines": lines,
        "notes": random_dn_notes(rng),
    }


# ---------------------------------------------------------------- pro-forma invoice builder


def _build_proforma_invoice_data(rng: random.Random, pf_number: str) -> dict:
    """Assemble one full ProformaInvoice-shaped dict."""
    year = rng.choice([2024, 2025])
    pf_date = date(year, rng.randint(1, 12), rng.randint(1, 28))
    valid_until = pf_date + timedelta(days=rng.randint(15, 60))

    vendor = random_company(rng)
    customer = random_company(rng)
    guard = 0
    while customer["name"] == vendor["name"] and guard < 10:
        customer = random_company(rng)
        guard += 1

    lines, net_total = _build_lines(rng, rng.randint(1, 6))
    vat_rate = Decimal(rng.choice(_VAT_RATES))
    vat_amount, gross = _compute_totals(net_total, vat_rate)

    reference = (
        f"RAC-{year}-{rng.randint(1, 999):04d}"
        if rng.random() < 0.7
        else None
    )

    return {
        "proforma_number": pf_number,
        "proforma_date": pf_date.isoformat(),
        "valid_until": valid_until.isoformat(),
        "vendor_name": vendor["name"],
        "vendor_vat_id": vendor["vat"],
        "vendor_address": vendor["address"],
        "vendor_iban": vendor["iban"],
        "customer_name": customer["name"],
        "customer_vat_id": customer["vat"],
        "customer_address": customer["address"],
        "amount_net": f"{net_total:.2f}",
        "amount_vat": f"{vat_amount:.2f}",
        "amount_gross": f"{gross:.2f}",
        "vat_rate": f"{vat_rate:.2f}",
        "currency": "EUR",
        "lines": lines,
        "reference": reference,
        "payment_purpose": f"Advance payment for {pf_number}",
        "notes": "Pay before delivery" if rng.random() < 0.5 else None,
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
            purchase_order, delivery_note, proforma_invoice, or "mixed"
            (cycles through all 8 types).

    Returns:
        Manifest dict (also written to <out_dir>/manifest.json).
    """
    if count < 1:
        raise ValueError("count must be >= 1")
    # Validate doc_type – built-in, mixed, or registered custom type
    custom_spec = None
    if doc_type not in _VALID_DOC_TYPES:
        try:
            from invoicebot.models.registry import get_registry
            registry = get_registry()
            if registry.has(doc_type) and not registry.get(doc_type).is_builtin:
                custom_spec = registry.get(doc_type)
            else:
                raise ValueError(
                    f"Unknown doc_type: {doc_type!r}. "
                    f"Use a built-in type, 'mixed', or a registered custom type."
                )
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError(
                f"Unknown doc_type: {doc_type!r} "
                f"(registry unavailable: {type(exc).__name__}: {exc})"
            ) from exc

    if custom_spec is not None:
        return _generate_custom(
            count=count, out_dir=out_dir, seed=seed,
            with_scans=with_scans, spec=custom_spec,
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

    counters: dict[str, int] = {dt: 0 for dt in _DOC_TYPE_CYCLE}
    prefixes: dict[str, str] = {
        "invoice": "RAC",
        "contract": "CON",
        "quote": "QTE",
        "receipt": "RCP",
        "credit_note": "CRN",
        "purchase_order": "PO",
        "delivery_note": "DN",
        "proforma_invoice": "PF",
    }
    field_name: dict[str, str] = {
        "invoice": "invoice_number",
        "contract": "contract_number",
        "quote": "quote_number",
        "receipt": "receipt_number",
        "credit_note": "credit_number",
        "purchase_order": "po_number",
        "delivery_note": "dn_number",
        "proforma_invoice": "proforma_number",
    }
    builders = {
        "invoice": _build_invoice_data,
        "contract": _build_contract_data,
        "quote": _build_quote_data,
        "receipt": _build_receipt_data,
        "credit_note": _build_credit_note_data,
        "purchase_order": _build_purchase_order_data,
        "delivery_note": _build_delivery_note_data,
        "proforma_invoice": _build_proforma_invoice_data,
    }
    renderers = {
        "invoice": None,  # special – uses render_invoice(tpl, ...)
        "contract": render_contract,
        "quote": render_quote,
        "receipt": render_receipt,
        "credit_note": render_credit_note,
        "purchase_order": render_purchase_order,
        "delivery_note": render_delivery_note,
        "proforma_invoice": render_proforma_invoice,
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
            tpl = dtype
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



# ---------------------------------------------------------------- custom types (v1.5)


def _generate_custom(
    count: int,
    out_dir: Path | str,
    seed: int,
    with_scans: bool,
    spec,  # DocumentTypeSpec
) -> dict:
    """Generate N documents for a custom type (from registry spec)."""
    from .custom_generator import build_custom_data
    from .custom_templates import render_custom

    out_dir = Path(out_dir)
    pdf_dir = out_dir / "pdf"
    gt_dir = out_dir / "ground_truth"
    pdf_scanned_dir = out_dir / "pdf_scanned"

    pdf_dir.mkdir(parents=True, exist_ok=True)
    gt_dir.mkdir(parents=True, exist_ok=True)
    if with_scans:
        pdf_scanned_dir.mkdir(parents=True, exist_ok=True)

    rng = random.Random(seed)
    start_year = 2024 if seed % 2 == 0 else 2025
    entries: list[dict] = []

    for i in range(1, count + 1):
        number = f"{spec.number_prefix}{start_year}-{i:04d}"
        data = build_custom_data(rng, number, spec)

        pdf_path = pdf_dir / f"{number}.pdf"
        render_custom(data, pdf_path, spec)

        gt_path = gt_dir / f"{number}.json"
        gt_path.write_text(
            json.dumps(data, indent=2, ensure_ascii=False, default=str) + "\n",
            encoding="utf-8",
        )

        entry = {
            "doc_type": spec.name,
            "number": number,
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
