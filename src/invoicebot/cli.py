"""invoicebot CLI – M7 (validation + review workflow)."""

from __future__ import annotations

import json
import os
import platform     # platform aware doctor
import shutil
import subprocess
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

import typer
from loguru import logger
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from invoicebot import __version__
from invoicebot.config import get_config
from invoicebot.exporters import (
    GSheetsError,
    export_to_csv,
    export_to_excel,
    export_to_gsheets,
)
from invoicebot.extractors import (
    LLMExtractionError,
    OllamaUnavailableError,
    OCRError,
    PDFExtractionError,
    classify_document,
    create_llm,
    extract_contract,
    extract_document,
    extract_invoice,
    extract_text_ocr,
    extract_text_pdf,
    has_model,
    is_ollama_available,
    warm_up_llm,
)
from invoicebot.extractors.ocr import is_poppler_available, is_tesseract_available
from invoicebot.fetchers import FetchError, fetch_invoices
from invoicebot.logging import setup_logging
from invoicebot.simulator import generate
from invoicebot.simulator.fonts import find_fonts
from invoicebot.utils import (
    CONTRACT_CRITICAL_FIELDS,
    CREDIT_NOTE_CRITICAL_FIELDS,
    CRITICAL_FIELDS,
    DN_CRITICAL_FIELDS,
    PF_CRITICAL_FIELDS,
    PO_CRITICAL_FIELDS,
    QUOTE_CRITICAL_FIELDS,
    RECEIPT_CRITICAL_FIELDS,
    aggregate_accuracy,
    compare_contract,
    compare_credit_note,
    compare_delivery_note,
    compare_invoice,
    compare_proforma_invoice,
    compare_purchase_order,
    compare_quote,
    compare_receipt,
    contract_critical_accuracy,
    credit_note_critical_accuracy,
    critical_accuracy,
    delivery_note_critical_accuracy,
    doc_id_from_path,
    ensure_dir,
    overall_accuracy,
    proforma_invoice_critical_accuracy,
    purchase_order_critical_accuracy,
    quote_critical_accuracy,
    receipt_critical_accuracy,
)

from invoicebot.validators import (
    validate_contract,
    validate_credit_note,
    validate_delivery_note,
    validate_invoice,
    validate_proforma_invoice,
    validate_purchase_order,
    validate_quote,
    validate_receipt,
)
# ---------------------------------------------------------------- doc type maps (v1.3)

_VALIDATE_BY_TYPE = {
    "invoice": validate_invoice,
    "contract": validate_contract,
    "quote": validate_quote,
    "receipt": validate_receipt,
    "credit_note": validate_credit_note,
    "purchase_order": validate_purchase_order,
    "delivery_note": validate_delivery_note,
    "proforma_invoice": validate_proforma_invoice,
}

_NUMBER_FIELD_BY_TYPE = {
    "invoice": "invoice_number",
    "contract": "contract_number",
    "quote": "quote_number",
    "receipt": "receipt_number",
    "credit_note": "credit_number",
    "purchase_order": "po_number",
    "delivery_note": "dn_number",
    "proforma_invoice": "proforma_number",
}

# (number_field, amount_field) – used in summary tables and review list
_NUMBER_AMOUNT_FIELDS_BY_TYPE = {
    "invoice": ("invoice_number", "amount_gross"),
    "contract": ("contract_number", "contract_value"),
    "quote": ("quote_number", "amount_gross"),
    "receipt": ("receipt_number", "amount"),
    "credit_note": ("credit_number", "amount_gross"),
    "purchase_order": ("po_number", "amount_gross"),
    "delivery_note": ("dn_number", None),  # DN has no amount
    "proforma_invoice": ("proforma_number", "amount_gross"),
}

# (label, color) – used in process summary breakdown
_DOC_TYPE_LABELS = {
    "invoice": ("Invoices", "blue"),
    "contract": ("Contracts", "magenta"),
    "quote": ("Quotes", "cyan"),
    "receipt": ("Receipts", "yellow"),
    "credit_note": ("Credit Notes", "green"),
    "purchase_order": ("Purchase Orders", "bright_yellow"),
    "delivery_note": ("Delivery Notes", "bright_cyan"),
    "proforma_invoice": ("Pro-forma Invoices", "bright_magenta"),
}

_ALL_DOC_TYPES = (
    "invoice",
    "contract",
    "quote",
    "receipt",
    "credit_note",
    "purchase_order",
    "delivery_note",
    "proforma_invoice",
)

_FILE_PREFIX_BY_TYPE = {
    "invoice": "invoices",
    "contract": "contracts",
    "quote": "quotes",
    "receipt": "receipts",
    "credit_note": "credit_notes",
    "purchase_order": "purchase_orders",
    "delivery_note": "delivery_notes",
    "proforma_invoice": "proforma_invoices",
}



# ---------------------------------------------------------------- v1.5 custom type helpers


def _is_valid_doc_type(doc_type: str) -> bool:
    """True if doc_type is a built-in, custom, or special ('all'/'mixed'/'auto')."""
    if doc_type in _ALL_DOC_TYPES:
        return True
    if doc_type in ("all", "mixed", "auto"):
        return True
    try:
        from invoicebot.models.registry import get_registry
        registry = get_registry()
        return registry.has(doc_type) and not registry.get(doc_type).is_builtin
    except Exception:
        return False


def _is_custom_doc_type(doc_type: str) -> bool:
    """True if doc_type is a registered custom type."""
    if doc_type in _ALL_DOC_TYPES:
        return False
    try:
        from invoicebot.models.registry import get_registry
        registry = get_registry()
        return registry.has(doc_type) and not registry.get(doc_type).is_builtin
    except Exception:
        return False


def _all_doc_types_including_custom() -> tuple[str, ...]:
    """Return built-in 8 + all registered custom types."""
    try:
        from invoicebot.models.registry import get_registry
        return _ALL_DOC_TYPES + get_registry().custom_types()
    except Exception:
        return _ALL_DOC_TYPES


def _get_validate_fn(doc_type: str):
    """Return validate function for doc_type (built-in or custom)."""
    if doc_type in _VALIDATE_BY_TYPE:
        return _VALIDATE_BY_TYPE[doc_type]
    from invoicebot.validators import validate_custom
    from invoicebot.models.registry import get_registry
    spec = get_registry().get(doc_type)
    return lambda doc, **kw: validate_custom(doc, spec, **kw)


def _get_number_field(doc_type: str) -> str:
    """Return the number field name for a doc_type."""
    if doc_type in _NUMBER_FIELD_BY_TYPE:
        return _NUMBER_FIELD_BY_TYPE[doc_type]
    try:
        from invoicebot.models.registry import get_registry
        return get_registry().get(doc_type).number_field
    except Exception:
        return ""


def _get_number_amount_fields(doc_type: str) -> tuple[str, str | None]:
    """Return (number_field, amount_field_or_None) for a doc_type."""
    if doc_type in _NUMBER_AMOUNT_FIELDS_BY_TYPE:
        return _NUMBER_AMOUNT_FIELDS_BY_TYPE[doc_type]
    try:
        from invoicebot.models.registry import get_registry
        spec = get_registry().get(doc_type)
    except Exception:
        return ("number", None)
    amt_field = None
    for f in spec.fields:
        if f.type == "decimal":
            if f.name in spec.critical_fields:
                amt_field = f.name
                break
            if f.name in ("amount", "total_amount", "total", "amount_gross"):
                amt_field = f.name
    return (spec.number_field, amt_field)


def _get_doc_type_label(doc_type: str) -> tuple[str, str]:
    """Return (label, color) for the summary table."""
    if doc_type in _DOC_TYPE_LABELS:
        return _DOC_TYPE_LABELS[doc_type]
    try:
        from invoicebot.models.registry import get_registry
        spec = get_registry().get(doc_type)
        return (spec.display_name + "s", "bright_cyan")
    except Exception:
        return (doc_type.title() + "s", "white")


def _get_file_prefix(doc_type: str) -> str:
    """Return file name prefix (plural) for a doc_type."""
    if doc_type in _FILE_PREFIX_BY_TYPE:
        return _FILE_PREFIX_BY_TYPE[doc_type]
    return doc_type.replace("-", "_") + "s"


def _get_compare_fn(doc_type: str):
    """Return compare function for a doc_type (built-in or custom)."""
    if doc_type in _COMPARE_FN_BY_TYPE:
        return _COMPARE_FN_BY_TYPE[doc_type]
    from invoicebot.utils.comparison import compare_custom
    from invoicebot.models.registry import get_registry
    spec = get_registry().get(doc_type)
    return lambda p, e: compare_custom(p, e, spec)


def _get_critical_fn(doc_type: str):
    """Return critical accuracy function for a doc_type."""
    if doc_type in _CRITICAL_FN_BY_TYPE:
        return _CRITICAL_FN_BY_TYPE[doc_type]
    from invoicebot.utils.comparison import custom_critical_accuracy
    from invoicebot.models.registry import get_registry
    spec = get_registry().get(doc_type)
    return lambda agg: custom_critical_accuracy(agg, spec)


def _get_critical_set(doc_type: str) -> set[str]:
    """Return set of critical field names for a doc_type."""
    if doc_type in _CRITICAL_SET_BY_TYPE:
        return _CRITICAL_SET_BY_TYPE[doc_type]
    try:
        from invoicebot.models.registry import get_registry
        spec = get_registry().get(doc_type)
        return set(spec.critical_fields)
    except Exception:
        return set()


def _prompt_path_for_version(doc_type: str, version: str) -> tuple[Path, Path]:
    """Resolve (main, fallback) prompt paths for a specific version."""
    try:
        from invoicebot.models.registry import get_registry
        spec = get_registry().get(doc_type)
        base_dir = spec.prompt_path.parent
    except Exception:
        base_dir = Path("config/prompts")
    return (
        base_dir / f"{doc_type}_{version}.txt",
        base_dir / f"{doc_type}_simple.txt",
    )

# ---------------------------------------------------------------- benchmark helpers (v1.3)

_COMPARE_FN_BY_TYPE = {
    "invoice": compare_invoice,
    "contract": compare_contract,
    "quote": compare_quote,
    "receipt": compare_receipt,
    "credit_note": compare_credit_note,
    "purchase_order": compare_purchase_order,
    "delivery_note": compare_delivery_note,
    "proforma_invoice": compare_proforma_invoice,
}

_CRITICAL_FN_BY_TYPE = {
    "invoice": critical_accuracy,
    "contract": contract_critical_accuracy,
    "quote": quote_critical_accuracy,
    "receipt": receipt_critical_accuracy,
    "credit_note": credit_note_critical_accuracy,
    "purchase_order": purchase_order_critical_accuracy,
    "delivery_note": delivery_note_critical_accuracy,
    "proforma_invoice": proforma_invoice_critical_accuracy,
}

_CRITICAL_SET_BY_TYPE = {
    "invoice": set(CRITICAL_FIELDS),
    "contract": set(CONTRACT_CRITICAL_FIELDS),
    "quote": set(QUOTE_CRITICAL_FIELDS),
    "receipt": set(RECEIPT_CRITICAL_FIELDS),
    "credit_note": set(CREDIT_NOTE_CRITICAL_FIELDS),
    "purchase_order": set(PO_CRITICAL_FIELDS),
    "delivery_note": set(DN_CRITICAL_FIELDS),
    "proforma_invoice": set(PF_CRITICAL_FIELDS),
}

# PDF prefix → expected doc type (for benchmark validation)
_PREFIX_TO_DOCTYPE = {
    "RAC": "invoice",
    "CON": "contract",
    "QTE": "quote",
    "RCP": "receipt",
    "CRN": "credit_note",
    "PO": "purchase_order",
    "DN": "delivery_note",
    "PF": "proforma_invoice",
}


def _expected_type_from_pdf(pdf: Path) -> str:
    """Derive expected doc type from PDF filename prefix (RAC→invoice, etc.).

    For custom types, the prefix is not in `_PREFIX_TO_DOCTYPE`. Look up
    by number_prefix from registry (longest match wins).
    """
    prefix = pdf.stem.split("-")[0]
    if prefix in _PREFIX_TO_DOCTYPE:
        return _PREFIX_TO_DOCTYPE[prefix]
    # Custom types: try number_prefix match from registry
    try:
        from invoicebot.models.registry import get_registry
        registry = get_registry()
        for spec in registry.list_custom():
            if not spec.number_prefix:
                continue
            np = spec.number_prefix.rstrip("-")
            if prefix == np:
                return spec.name
    except Exception:
        pass
    return "invoice"


app = typer.Typer(
    name="invoicebot",
    help="SmartDoc – local AI assistant for invoice processing.",
    no_args_is_help=True,
)
review_app = typer.Typer(help="Review documents flagged for manual inspection.")
app.add_typer(review_app, name="review")

console = Console()


# ---------------------------------------------------------------------- helpers


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"invoicebot v{__version__}")
        raise typer.Exit()


@app.callback()
def _root(
    version: bool = typer.Option(
        False, "--version", "-V",
        callback=_version_callback, is_eager=True,
        help="Show version and exit.",
    ),
) -> None:
    """SmartDoc – invoice processing assistant."""


def _bootstrap() -> None:
    cfg = get_config()
    setup_logging(cfg)


def _line(label: str, ok: bool, detail: str = "") -> None:
    mark = "[green]✓[/green]" if ok else "[red]✗[/red]"
    console.print(f"  {mark} {label:<30} [dim]{detail}[/dim]")


def _stub(name: str, milestone: str) -> None:
    console.print(
        Panel.fit(
            f"[yellow]{name}[/yellow] will be available in [bold]{milestone}[/bold].",
            title="🚧 Not implemented yet",
            style="yellow",
        )
    )
    raise typer.Exit(code=1)


def _find_record(doc_id: str) -> tuple[dict, Path]:
    """Locate a record by doc_id across processed/, review/, rejected/."""
    for folder in ("processed", "review", "rejected"):
        p = Path(folder) / f"{doc_id}.json"
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8")), p
    raise FileNotFoundError(f"Record not found: {doc_id}")


def _write_payload(target_dir: Path, doc_id: str, payload: dict) -> Path:
    ensure_dir(target_dir)
    out = target_dir / f"{doc_id}.json"
    out.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return out


def _remove_stale(old_dir: Path, doc_id: str) -> None:
    """Remove old JSON/PDF from the other directory after re-routing."""
    old_json = old_dir / f"{doc_id}.json"
    if old_json.exists():
        old_json.unlink()
    if old_dir.name == "review":
        old_pdf = old_dir / f"{doc_id}.pdf"
        if old_pdf.exists():
            old_pdf.unlink()


# ---------------------------------------------------------------------- simulate


@app.command()
def simulate(
    count: int = typer.Option(50, "--count", "-n", help="Number of documents to generate."),
    out: Path = typer.Option(Path("simulated"), "--out", "-o", help="Output directory."),
    seed: int = typer.Option(42, "--seed", "-s", help="Random seed (deterministic)."),
    with_scans: bool = typer.Option(False, "--with-scans", help="Also generate scanned PDFs."),
    template: str = typer.Option("mixed", "--template", "-t", help="A, B, C or 'mixed' (applies to invoices)."),
    doc_type: str = typer.Option(
        "invoice", "--doc-type",
        help=(
            "invoice | contract | quote | receipt | credit_note | "
            "purchase_order | delivery_note | proforma_invoice | mixed."
        ),
    ),
) -> None:
    """Generate synthetic invoice/contract PDFs + ground-truth JSON."""
    _bootstrap()
    if count < 1:
        console.print("[red]✗ --count must be >= 1[/red]")
        raise typer.Exit(code=2)
    if template != "mixed" and template not in {"A", "B", "C"}:
        console.print("[red]✗ --template must be A, B, C or 'mixed'[/red]")
        raise typer.Exit(code=2)
    valid_types = {"mixed"} | set(_all_doc_types_including_custom())
    if doc_type not in valid_types:
        console.print(
            "[red]✗ --doc-type must be a built-in type, a custom type, "
            "or 'mixed'[/red]\n"
            "[dim]   (note: 'auto' is only supported for `process`)[/dim]"
        )
        console.print(
            f"[dim]   Known: {', '.join(sorted(valid_types))}[/dim]"
        )
        raise typer.Exit(code=2)

    with console.status(f"[cyan]Generating {count} {doc_type} document(s)…[/cyan]"):
        manifest = generate(
            count=count, out_dir=out, seed=seed,
            with_scans=with_scans, template=template, doc_type=doc_type,
        )
    logger.info("Simulator generated {} documents into {}", count, out)

    t = Table(title=f"✅ Generated {manifest['count']} document(s)")
    t.add_column("Info", style="cyan")
    t.add_column("Value")
    t.add_row("Output dir",   str(out.resolve()))
    t.add_row("Doc type",     doc_type)
    t.add_row("Seed",         str(seed))
    t.add_row("Template",     template)
    t.add_row("With scans",   "yes" if with_scans else "no")
    t.add_row("PDFs",         str(out / "pdf"))
    t.add_row("Ground truth", str(out / "ground_truth"))
    if with_scans:
        t.add_row("Scanned PDFs", str(out / "pdf_scanned"))
    t.add_row("Manifest",     str(out / "manifest.json"))
    console.print(t)


# ---------------------------------------------------------------------- process

@app.command()
def process(
    path: Path = typer.Argument(Path("inbox"), help="Folder with PDF invoices."),
    force: bool = typer.Option(False, "--force", help="Reprocess already-processed files."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Only list what would be processed."),
    min_chars: int | None = typer.Option(
        None, "--min-chars", help="Min chars to classify PDF as digital.",
    ),
    no_ocr: bool = typer.Option(False, "--no-ocr", help="Disable OCR fallback."),
    no_llm: bool = typer.Option(False, "--no-llm", help="Skip LLM extraction."),
    limit: int | None = typer.Option(None, "--limit", "-L", help="Process only first N."),
    ocr_dpi: int | None = typer.Option(None, "--ocr-dpi"),
    ocr_lang: str | None = typer.Option(None, "--ocr-lang"),
    review_threshold: float | None = typer.Option(
        None, "--review-threshold",
        help="Confidence below which documents go to review/ (default 0.7).",
    ),
    doc_type: str = typer.Option(
        "auto", "--doc-type",
        help="auto | invoice | contract | quote | receipt | credit_note (default: auto).",
    ),
    prompt_version: str | None = typer.Option(
        None, "--prompt-version",
        help="Prompt version override, e.g. 'v2.0' → config/prompts/{doc_type}_v2.0.txt.",
    ),
    lang: str | None = typer.Option(
        None, "--lang",
        help="Tesseract language(s), e.g. 'deu+eng'. Overrides --ocr-lang and config.",
    ),
    model: str | None = typer.Option(
        None, "--model",
        help="Ollama model name, e.g. 'llama3.1:8b'. Overrides config.",
    ),
    temperature: float | None = typer.Option(
        None, "--temperature",
        help="LLM temperature (0.0–1.0). Overrides config.",
    ),
) -> None:
    """Process PDFs: text → OCR → LLM → validate → processed/ or review/."""
    _bootstrap()
    cfg = get_config()

    threshold = min_chars if min_chars is not None else cfg.pdf.min_text_chars_for_digital
    dpi = ocr_dpi if ocr_dpi is not None else cfg.ocr.dpi
    tess_cmd = cfg.ocr.tesseract_cmd
    review_thr = (
        review_threshold if review_threshold is not None
        else cfg.validation.confidence_threshold_review
    )

    if not _is_valid_doc_type(doc_type):
        console.print(
            f"[red]✗ --doc-type must be auto, a built-in type, "
            f"or a registered custom type[/red]"
        )
        console.print(
            f"[dim]   Known: {', '.join(_all_doc_types_including_custom())}[/dim]"
        )
        raise typer.Exit(code=2)

    # ---- Resolve CLI overrides (M1.2-C) ----
    effective_lang = (
        lang if lang is not None
        else (ocr_lang if ocr_lang is not None else cfg.ocr.languages)
    )
    effective_model = model if model is not None else cfg.ollama.model
    effective_temperature = (
        temperature if temperature is not None else cfg.ollama.temperature
    )

    if model is not None and model != cfg.ollama.model:
        logger.info("Model override: {} (was {})", model, cfg.ollama.model)
    if temperature is not None and temperature != cfg.ollama.temperature:
        logger.info(
            "Temperature override: {} (was {})",
            temperature, cfg.ollama.temperature,
        )
    if lang is not None:
        logger.info("OCR lang override: {} (was {})", lang, cfg.ocr.languages)
    if prompt_version is not None:
        logger.info("Prompt version override: {}", prompt_version)

    # ---- Validate --prompt-version upfront (fail fast) ----
    if prompt_version is not None:
        if doc_type == "auto":
            target_types = _all_doc_types_including_custom()
        else:
            target_types = (doc_type,)
        checks = []
        for t in target_types:
            main_p, _ = _prompt_path_for_version(t, prompt_version)
            checks.append((t, main_p))
        missing = [(t, p) for t, p in checks if not p.exists()]

        def _list_available_prompts() -> None:
            console.print("\n[dim]Available prompts in config/prompts/:[/dim]")
            prompts_dir = Path("config/prompts")
            if prompts_dir.exists():
                for f in sorted(prompts_dir.glob("*.txt")):
                    console.print(f"[dim]  • {f.name}[/dim]")

        if doc_type == "auto" and len(missing) == len(checks):
            console.print(
                f"[red]✗ No prompt files found for --prompt-version "
                f"{prompt_version!r}[/red]"
            )
            for _dt, p in checks:
                console.print(f"[red]   {p}[/red]")
            _list_available_prompts()
            raise typer.Exit(code=2)
        elif doc_type != "auto" and missing:
            console.print(
                f"[red]✗ Prompt file not found for --prompt-version "
                f"{prompt_version!r}:[/red]"
            )
            for _dt, p in missing:
                console.print(f"[red]   {p}[/red]")
            _list_available_prompts()
            raise typer.Exit(code=2)

    shared_llm = None
    warmup_ms = 0

    if not no_llm:
        if not is_ollama_available(cfg.ollama.base_url):
            console.print(
                Panel.fit(
                    f"[red]Ollama not reachable at {cfg.ollama.base_url}[/red]\n\n"
                    f"  Start it: [cyan]ollama serve[/cyan]\n"
                    f"  Pull model: [cyan]ollama pull {effective_model}[/cyan]\n\n"
                    f"Or run with [cyan]--no-llm[/cyan] to skip LLM extraction.",
                    title="⚠️  Ollama required",
                    style="red",
                )
            )
            raise typer.Exit(code=3)

        if not has_model(effective_model, cfg.ollama.base_url):
            console.print(
                f"[yellow]⚠ Model {effective_model} not found in Ollama.[/yellow]\n"
                f"  Run: [cyan]ollama pull {effective_model}[/cyan]"
            )

        shared_llm = create_llm(
            base_url=cfg.ollama.base_url,
            model=effective_model,
            temperature=effective_temperature,
            num_ctx=cfg.ollama.num_ctx,
            timeout_s=cfg.ollama.timeout_s,
        )
        with console.status("[cyan]Warming up LLM model…[/cyan]"):
            warmup_ms = warm_up_llm(shared_llm)
        if warmup_ms > 0:
            logger.info("LLM warmed up in {} ms", warmup_ms)

    if not path.exists():
        console.print(f"[red]✗ Folder not found: {path}[/red]")
        raise typer.Exit(code=2)

    pdfs = sorted(p for p in path.iterdir() if p.suffix.lower() == ".pdf" and p.is_file())
    if limit is not None and limit > 0:
        pdfs = pdfs[:limit]

    if not pdfs:
        console.print(f"[yellow]No PDF files found in {path}[/yellow]")
        return

    processed_dir = Path("processed")
    review_dir = Path("review")
    rejected_dir = Path("rejected")

    # ---------------------------------------------------------- dry-run
    if dry_run:
        t = Table(title=f"🔍 Dry run – {len(pdfs)} PDF(s)")
        t.add_column("#", justify="right", style="dim")
        t.add_column("File")
        t.add_column("Size", justify="right", style="dim")
        t.add_column("Status", style="dim")
        for i, pdf in enumerate(pdfs, 1):
            did = doc_id_from_path(pdf)
            done = (
                (processed_dir / f"{did}.json").exists()
                or (review_dir / f"{did}.json").exists()
            )
            status = "skip (already done)" if done and not force else "process"
            t.add_row(str(i), pdf.name, f"{pdf.stat().st_size // 1024} KB", status)
        console.print(t)
        return

    ensure_dir(processed_dir)
    ensure_dir(review_dir)
    ensure_dir(rejected_dir)

    stats = {
        "digital": 0, "ocr": 0, "needs_ocr": 0,
        "llm_ok": 0, "llm_fail": 0,
        "validated": 0, "review": 0,
        "skipped": 0, "errors": 0,
        "warmup_ms": warmup_ms,
    }
    rows: list[dict] = []

    with console.status(f"[cyan]Processing {len(pdfs)} PDF(s)…[/cyan]") as status:
        for i, pdf in enumerate(pdfs, 1):
            status.update(f"[cyan]{i}/{len(pdfs)}: {pdf.name}[/cyan]")
            doc_id = doc_id_from_path(pdf)
            p_path = processed_dir / f"{doc_id}.json"
            r_path = review_dir / f"{doc_id}.json"

            if (p_path.exists() or r_path.exists()) and not force:
                stats["skipped"] += 1
                rows.append({
                    "name": pdf.name, "method": "skipped",
                    "llm": "–", "validation": "–",
                    "doc_type": "–" if doc_type == "auto" else doc_type,
                    "number": "–", "amount": "–",
                    "confidence": None,
                })
                continue

            # ---------- Step 1: text extraction
            try:
                text_result = extract_text_pdf(pdf, min_chars=threshold)
            except (PDFExtractionError, FileNotFoundError) as exc:
                logger.error("PDF extraction failed for {}: {}", pdf.name, exc)
                _save_rejected(rejected_dir, doc_id, pdf, str(exc))
                stats["errors"] += 1
                rows.append({
                    "name": pdf.name, "method": "error",
                    "llm": "–", "validation": "–",
                    "doc_type": "–" if doc_type == "auto" else doc_type,
                    "number": "–", "amount": "–",
                    "confidence": None,
                })
                continue

            text = text_result.text
            method = text_result.method
            char_count = text_result.char_count
            page_count = text_result.page_count
            ocr_meta: dict = {}

            # ---------- Step 2: OCR fallback
            if method == "needs_ocr" and not no_ocr:
                status.update(f"[cyan]OCR {i}/{len(pdfs)}: {pdf.name}[/cyan]")
                try:
                    ocr_result = extract_text_ocr(
                        pdf, tesseract_cmd=tess_cmd, lang=effective_lang,
                        dpi=dpi, psm=cfg.ocr.psm,
                    )
                    text = ocr_result.text
                    method = "ocr"
                    char_count = ocr_result.char_count
                    page_count = ocr_result.page_count
                    ocr_meta = {
                        "ocr_dpi": ocr_result.dpi,
                        "ocr_lang": ocr_result.lang,
                        "ocr_avg_confidence": round(ocr_result.avg_confidence, 2),
                        "ocr_page_confidences": [
                            round(c, 2) for c in ocr_result.page_confidences
                        ],
                    }
                except OCRError as exc:
                    logger.warning("OCR failed for {}: {}", pdf.name, exc)
                    ocr_meta = {"ocr_error": str(exc)}

            # ---------- Step 2.5: document type detection (auto mode)
            doc_type_source: str
            doc_type_signals: dict | None = None

            if doc_type == "auto":
                detected, doc_type_signals = classify_document(text)
                effective_doc_type = detected
                doc_type_source = "auto"
                logger.info(
                    "Classified {} as {} (signals: {})",
                    pdf.name, effective_doc_type, doc_type_signals,
                )
            else:
                effective_doc_type = doc_type
                doc_type_source = "explicit"

            # ---------- Step 3: LLM extraction (unified extract_document)
            doc_payload: dict | None = None
            llm_meta: dict | None = None
            validation_meta: dict | None = None
            llm_status = "–"
            llm_error: str | None = None
            target_dir = processed_dir
            stage = "text_extracted"

            if not no_llm and char_count >= cfg.ollama.min_text_chars:
                status.update(f"[cyan]LLM {i}/{len(pdfs)}: {pdf.name}[/cyan]")
                try:
                    # Build kwargs (prompt path resolution: override if --prompt-version set)
                    llm_kwargs: dict = {
                        "base_url": cfg.ollama.base_url,
                        "model": effective_model,
                        "temperature": effective_temperature,
                        "num_ctx": cfg.ollama.num_ctx,
                        "timeout_s": cfg.ollama.timeout_s,
                        "min_text_chars": cfg.ollama.min_text_chars,
                        "llm": shared_llm,
                    }
                    if prompt_version is not None:
                        main_p, fb_p = _prompt_path_for_version(
                            effective_doc_type, prompt_version,
                        )
                        llm_kwargs["prompt_path"] = main_p
                        llm_kwargs["fallback_prompt_path"] = fb_p

                    llm_result = extract_document(
                        text, effective_doc_type, **llm_kwargs,
                    )
                    doc_obj = llm_result.document
                    validate_fn = _get_validate_fn(effective_doc_type)
                    number_field = _get_number_field(effective_doc_type)
                    log_id = getattr(doc_obj, number_field, "?") or "?"

                    doc_payload = doc_obj.model_dump(mode="json")
                    llm_meta = {
                        "model": llm_result.model,
                        "prompt_version": llm_result.prompt_version,
                        "temperature": llm_result.temperature,
                        "retries": llm_result.retries,
                        "fallback_used": llm_result.fallback_used,
                        "duration_ms": llm_result.duration_ms,
                        "raw_response": llm_result.raw_response,
                    }
                    llm_status = "ok"
                    stats["llm_ok"] += 1

                    # ---------- Step 4: validation
                    val = validate_fn(doc_obj, review_threshold=review_thr)
                    validation_meta = {
                        "confidence": val.confidence,
                        "warnings": val.warnings,
                        "needs_review": val.needs_review,
                        "critical_missing": val.critical_missing,
                        "validated_at": datetime.now().isoformat(timespec="seconds"),
                    }

                    if val.needs_review:
                        target_dir = review_dir
                        stage = "needs_review"
                        stats["review"] += 1
                        pdf_copy = review_dir / f"{doc_id}.pdf"
                        if not pdf_copy.exists():
                            shutil.copy2(pdf, pdf_copy)
                        logger.info(
                            "NEEDS REVIEW [{}]: {} ({}): conf={:.2f}, {} warning(s)",
                            effective_doc_type, pdf.name, log_id,
                            val.confidence, len(val.warnings),
                        )
                    else:
                        target_dir = processed_dir
                        stage = "validated"
                        stats["validated"] += 1
                        logger.info(
                            "VALIDATED [{}]: {} ({}): conf={:.2f}",
                            effective_doc_type, pdf.name, log_id, val.confidence,
                        )

                except OllamaUnavailableError as exc:
                    logger.error("Ollama unavailable: {}", exc)
                    llm_error = str(exc)
                    llm_status = "no-ollama"
                    stats["llm_fail"] += 1
                except LLMExtractionError as exc:
                    logger.warning("LLM failed for {}: {}", pdf.name, exc)
                    llm_error = str(exc)
                    llm_status = "fail"
                    stats["llm_fail"] += 1
            elif not no_llm:
                llm_status = "too-short"
                llm_error = f"text too short ({char_count} < {cfg.ollama.min_text_chars})"
            else:
                llm_status = "skipped"

            # ---------- Step 5: build & write payload
            payload = {
                "stage": stage,
                "doc_type": effective_doc_type,
                "doc_type_source": doc_type_source,
                "method": method,
                "doc_id": doc_id,
                "source_path": str(pdf),
                "extracted_at": datetime.now().isoformat(timespec="seconds"),
                "page_count": page_count,
                "char_count": char_count,
                "ocr_required": method == "needs_ocr",
                "text": text,
                **ocr_meta,
                # Always include all 8 doc-type keys (one populated, rest null) –
                # matches ExtractionRecord schema (v1.4).
                "invoice": None,
                "contract": None,
                "quote": None,
                "receipt": None,
                "credit_note": None,
                "purchase_order": None,
                "delivery_note": None,
                "proforma_invoice": None,
            }
            if doc_payload is not None:
                if effective_doc_type in _ALL_DOC_TYPES:
                    payload[effective_doc_type] = doc_payload
                else:
                    # v1.5: custom types stored in `custom` key
                    payload["custom"] = doc_payload
            if doc_type_signals is not None:
                payload["doc_type_signals"] = doc_type_signals
            if llm_meta:
                payload["llm"] = llm_meta
            if validation_meta:
                payload["validation"] = validation_meta
            if llm_error:
                payload["llm_error"] = llm_error

            other_dir = review_dir if target_dir == processed_dir else processed_dir
            _remove_stale(other_dir, doc_id)
            _write_payload(target_dir, doc_id, payload)

            if method == "digital":
                stats["digital"] += 1
            elif method == "ocr":
                stats["ocr"] += 1
            else:
                stats["needs_ocr"] += 1

            # Summary row (number + amount per doc type)
            if doc_payload is not None:
                num_field, amt_field = _get_number_amount_fields(effective_doc_type)
                row_number = doc_payload.get(num_field) or "–"
                row_amount = (
                    doc_payload.get(amt_field) if amt_field else "–"
                ) or "–"
            else:
                row_number = "–"
                row_amount = "–"

            rows.append({
                "name": pdf.name, "method": method, "llm": llm_status,
                "validation": "review" if stage == "needs_review"
                              else ("ok" if stage == "validated" else "–"),
                "doc_type": effective_doc_type,
                "number": row_number,
                "amount": row_amount,
                "confidence": validation_meta["confidence"] if validation_meta else None,
            })

    _print_summary(rows, stats, len(pdfs))


def _save_rejected(rejected_dir: Path, doc_id: str, pdf: Path, error: str) -> None:
    payload = {
        "stage": "rejected",
        "doc_id": doc_id,
        "source_path": str(pdf),
        "error": error,
        "failed_at": datetime.now().isoformat(timespec="seconds"),
    }
    _write_payload(rejected_dir, doc_id, payload)


def _print_summary(rows: list[dict], stats: dict, total: int) -> None:
    t = Table(title=f"📄 Processed {total} PDF(s)")
    t.add_column("File", style="white", overflow="fold")
    t.add_column("Type", style="dim")
    t.add_column("Method")
    t.add_column("LLM")
    t.add_column("Validation")
    t.add_column("Number", style="cyan")
    t.add_column("Amount", justify="right")
    t.add_column("Conf.", justify="right")

    type_colors = {
        "invoice": "blue", "contract": "magenta",
        "quote": "cyan", "receipt": "yellow", "credit_note": "green",
        "purchase_order": "bright_yellow",
        "delivery_note": "bright_cyan",
        "proforma_invoice": "bright_magenta",
    }

    def _type_style(dt: str) -> str:
        if dt in type_colors:
            return type_colors[dt]
        return "bright_cyan"  # custom types

    for r in rows:
        ms = {"digital": "green", "ocr": "cyan", "needs_ocr": "yellow",
              "skipped": "dim", "error": "red"}.get(r["method"], "white")
        ls = {"ok": "green", "fail": "red", "no-ollama": "red",
              "too-short": "yellow", "skipped": "dim", "–": "dim"}.get(r["llm"], "white")
        vs = {"ok": "green", "review": "yellow", "–": "dim"}.get(r["validation"], "white")
        ts = _type_style(r.get("doc_type", ""))
        conf = r.get("confidence")
        conf_s = f"{conf:.2f}" if conf is not None else "–"
        t.add_row(
            r["name"],
            f"[{ts}]{r.get('doc_type', '–')}[/{ts}]",
            f"[{ms}]{r['method']}[/{ms}]",
            f"[{ls}]{r['llm']}[/{ls}]",
            f"[{vs}]{r['validation']}[/{vs}]",
            str(r.get("number", "–")),
            str(r.get("amount", "–")),
            conf_s,
        )
    console.print(t)

    summary = Table.grid(padding=(0, 2))
    summary.add_column(style="cyan")
    summary.add_column()
    summary.add_row("Digital:",      f"[green]{stats['digital']}[/green]")
    summary.add_row("OCR:",          f"[cyan]{stats['ocr']}[/cyan]")
    summary.add_row("Needs OCR:",    f"[yellow]{stats['needs_ocr']}[/yellow]")
    summary.add_row("LLM OK:",       f"[green]{stats['llm_ok']}[/green]")
    summary.add_row("LLM failed:",   f"[red]{stats['llm_fail']}[/red]")
    summary.add_row("Validated:",    f"[green]{stats['validated']}[/green]")
    summary.add_row("Needs review:", f"[yellow]{stats['review']}[/yellow]")
    summary.add_row("Skipped:",      f"[dim]{stats['skipped']}[/dim]")
    summary.add_row("Errors:",       f"[red]{stats['errors']}[/red]")
    if stats.get("warmup_ms", 0) > 0:
        summary.add_row("LLM warm-up:", f"[dim]{stats['warmup_ms']} ms[/dim]")

    # Per-doc-type breakdown (only show types with count > 0)
    type_counts: dict[str, int] = {}
    for r in rows:
        dt = r.get("doc_type")
        if dt:
            type_counts[dt] = type_counts.get(dt, 0) + 1
    for dt in _all_doc_types_including_custom():
        if dt in type_counts:
            label, color = _get_doc_type_label(dt)
            summary.add_row(f"{label}:", f"[{color}]{type_counts[dt]}[/{color}]")

    console.print()
    console.print(summary)

    if stats["review"] > 0:
        console.print(
            f"\n[dim]ℹ {stats['review']} document(s) need review. "
            f"Run: [cyan]invoicebot review list[/cyan][/dim]"
        )

# ---------------------------------------------------------------------- fetch

@app.command()
def fetch(
    limit: int = typer.Option(
        50, "--limit", "-n", help="Maximum emails to scan."
    ),
    folder: str | None = typer.Option(
        None, "--folder", help="Override IMAP folder (default from config)."
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="List matching emails without downloading."
    ),
    auto_process: bool = typer.Option(
        False, "--auto-process", help="Run `process` on inbox/ after fetch."
    ),
    no_mark_read: bool = typer.Option(
        False, "--no-mark-read", help="Do not mark emails as read."
    ),
    no_move: bool = typer.Option(
        False, "--no-move", help="Do not move emails to the Processed folder."
    ),
) -> None:
    """Fetch PDF attachments from an IMAP inbox into inbox/."""
    _bootstrap()
    cfg = get_config()

    if not cfg.imap.user:
        console.print(
            Panel.fit(
                "[red]IMAP not configured.[/red]\n\n"
                "Set in [cyan]config/config.yaml[/cyan]:\n"
                "  [cyan]imap.user[/cyan]: your.email@gmail.com\n\n"
                f"And in [cyan].env[/cyan]:\n"
                f"  [cyan]{cfg.imap.password_env}[/cyan]=your-app-password\n\n"
                "See [cyan]docs/SETUP_GMAIL.md[/cyan] for step-by-step.",
                title="⚠️  IMAP required",
                style="red",
            )
        )
        raise typer.Exit(code=3)

    inbox_dir = Path("inbox")

    try:
        with console.status(
            f"[cyan]Fetching from {cfg.imap.host}…[/cyan]"
        ):
            result = fetch_invoices(
                cfg,
                inbox_dir,
                limit=limit,
                folder=folder,
                dry_run=dry_run,
                mark_as_read=False if no_mark_read else None,
                move_to_processed=not no_move,
            )
    except FetchError as exc:
        console.print(f"[red]✗ {exc}[/red]")
        raise typer.Exit(code=3)

    # ---------------------------------------------------------- summary
    title = "📥 Fetch (dry run)" if dry_run else "📥 Fetch (downloaded)"
    t = Table(title=title)
    t.add_column("Item", style="cyan")
    t.add_column("Value", justify="right")
    t.add_row("Emails scanned",  str(result.emails_scanned))
    t.add_row("Emails matched",  str(result.emails_matched))
    t.add_row("PDFs downloaded", str(len(result.downloaded)))
    t.add_row("Skipped",         str(len(result.skipped)))
    t.add_row("Errors",          str(len(result.errors)))
    console.print(t)

    if result.downloaded and not dry_run:
        console.print("\n[green]Downloaded:[/green]")
        for p in result.downloaded:
            console.print(f"  [green]✓[/green] {p}")

    if result.downloaded and dry_run:
        console.print("\n[yellow]Would download:[/yellow]")
        for p in result.downloaded:
            console.print(f"  [yellow]·[/yellow] {p}")

    if result.skipped:
        console.print("\n[dim]Skipped:[/dim]")
        for name, reason in result.skipped[:10]:
            console.print(f"  [dim]· {name}: {reason}[/dim]")
        if len(result.skipped) > 10:
            console.print(f"  [dim]… and {len(result.skipped) - 10} more[/dim]")

    if result.errors:
        console.print("\n[red]Errors:[/red]")
        for name, err in result.errors[:5]:
            console.print(f"  [red]✗[/red] {name}: {err}")
        if len(result.errors) > 5:
            console.print(f"  [red]… and {len(result.errors) - 5} more[/red]")

    # ---------------------------------------------------------- auto-process
    if auto_process and result.downloaded and not dry_run:
        console.print("\n[cyan]→ Running process on inbox/…[/cyan]")
        rc = subprocess.run(
            [sys.executable, "-m", "invoicebot", "process", str(inbox_dir)],
            check=False,
        ).returncode
        if rc != 0:
            console.print(f"[yellow]⚠ process exited with code {rc}[/yellow]")
            raise typer.Exit(code=rc)

# ---------------------------------------------------------------------- show

def _show_invoice(invoice: dict) -> None:
    t = Table(title=f"🧾 {invoice.get('invoice_number', '–')}")
    t.add_column("Field", style="cyan")
    t.add_column("Value")
    for key in (
        "invoice_number", "invoice_date", "due_date",
        "vendor_name", "vendor_vat_id", "vendor_iban",
        "customer_name", "amount_net", "amount_vat",
        "amount_gross", "vat_rate", "currency", "reference",
    ):
        t.add_row(key, str(invoice.get(key, "–")))
    console.print(t)

    if invoice.get("lines"):
        lt = Table(title="Line Items")
        lt.add_column("#", justify="right", style="dim")
        lt.add_column("Description")
        lt.add_column("Qty", justify="right")
        lt.add_column("Price", justify="right")
        lt.add_column("Total", justify="right")
        for i, line in enumerate(invoice["lines"], 1):
            lt.add_row(
                str(i), line.get("description", "–"),
                str(line.get("quantity", "–")),
                str(line.get("unit_price", "–")),
                str(line.get("total", "–")),
            )
        console.print(lt)


def _show_contract(contract: dict) -> None:
    t = Table(title=f"📄 {contract.get('contract_number', '–')}")
    t.add_column("Field", style="cyan")
    t.add_column("Value")
    for key in (
        "contract_number", "contract_date",
        "effective_date", "end_date",
        "party_a_name", "party_a_vat_id", "party_a_address",
        "party_b_name", "party_b_vat_id", "party_b_address",
        "contract_value", "currency", "payment_terms",
        "contract_type", "termination_terms",
    ):
        t.add_row(key, str(contract.get(key, "–")))
    console.print(t)

    if contract.get("key_obligations"):
        ot = Table(title="Key Obligations")
        ot.add_column("#", justify="right", style="dim")
        ot.add_column("Obligation")
        for i, ob in enumerate(contract["key_obligations"], 1):
            ot.add_row(str(i), ob)
        console.print(ot)


def _show_quote(quote: dict) -> None:
    t = Table(title=f"💬 {quote.get('quote_number', '–')}")
    t.add_column("Field", style="cyan")
    t.add_column("Value")
    for key in (
        "quote_number", "quote_date", "valid_until",
        "vendor_name", "vendor_vat_id", "vendor_address",
        "customer_name", "customer_vat_id", "customer_address",
        "amount_net", "amount_vat", "amount_gross",
        "vat_rate", "currency", "terms",
    ):
        t.add_row(key, str(quote.get(key, "–")))
    console.print(t)

    if quote.get("lines"):
        lt = Table(title="Quote Items")
        lt.add_column("#", justify="right", style="dim")
        lt.add_column("Description")
        lt.add_column("Qty", justify="right")
        lt.add_column("Price", justify="right")
        lt.add_column("Total", justify="right")
        for i, line in enumerate(quote["lines"], 1):
            lt.add_row(
                str(i), line.get("description", "–"),
                str(line.get("quantity", "–")),
                str(line.get("unit_price", "–")),
                str(line.get("total", "–")),
            )
        console.print(lt)


def _show_receipt(receipt: dict) -> None:
    t = Table(title=f"💳 {receipt.get('receipt_number', '–')}")
    t.add_column("Field", style="cyan")
    t.add_column("Value")
    for key in (
        "receipt_number", "receipt_date",
        "payer_name", "payee_name", "payee_vat_id",
        "amount", "currency", "payment_method", "reference",
    ):
        t.add_row(key, str(receipt.get(key, "–")))
    console.print(t)


def _show_credit_note(cn: dict) -> None:
    t = Table(title=f"🔄 {cn.get('credit_number', '–')}")
    t.add_column("Field", style="cyan")
    t.add_column("Value")
    for key in (
        "credit_number", "credit_date",
        "vendor_name", "vendor_vat_id", "vendor_address",
        "customer_name", "customer_vat_id", "customer_address",
        "amount_net", "amount_vat", "amount_gross",
        "vat_rate", "currency",
        "original_invoice_number", "reason",
    ):
        t.add_row(key, str(cn.get(key, "–")))
    console.print(t)

    if cn.get("lines"):
        lt = Table(title="Credit Items")
        lt.add_column("#", justify="right", style="dim")
        lt.add_column("Description")
        lt.add_column("Qty", justify="right")
        lt.add_column("Price", justify="right")
        lt.add_column("Total", justify="right")
        for i, line in enumerate(cn["lines"], 1):
            lt.add_row(
                str(i), line.get("description", "–"),
                str(line.get("quantity", "–")),
                str(line.get("unit_price", "–")),
                str(line.get("total", "–")),
            )
        console.print(lt)

# add 3 _show_ functions

def _show_purchase_order(po: dict) -> None:
    t = Table(title=f" {po.get('po_number', '–')}")
    t.add_column("Field", style="cyan")
    t.add_column("Value")
    for key in (
        "po_number", "po_date", "delivery_date",
        "supplier_name", "supplier_vat_id", "supplier_address",
        "buyer_name", "buyer_vat_id", "buyer_address",
        "amount_net", "amount_vat", "amount_gross", "vat_rate",
        "currency", "terms", "reference",
    ):
        t.add_row(key, str(po.get(key, "–")))
    console.print(t)

    if po.get("lines"):
        lt = Table(title="PO Items")
        lt.add_column("#", justify="right", style="dim")
        lt.add_column("Description")
        lt.add_column("Qty", justify="right")
        lt.add_column("Price", justify="right")
        lt.add_column("Total", justify="right")
        for i, line in enumerate(po["lines"], 1):
            lt.add_row(
                str(i), line.get("description", "–"),
                str(line.get("quantity", "–")),
                str(line.get("unit_price", "–")),
                str(line.get("total", "–")),
            )
        console.print(lt)


def _show_delivery_note(dn: dict) -> None:
    t = Table(title=f" {dn.get('dn_number', '–')}")
    t.add_column("Field", style="cyan")
    t.add_column("Value")
    for key in (
        "dn_number", "dn_date", "delivery_date",
        "vendor_name", "vendor_vat_id", "vendor_address",
        "customer_name", "customer_vat_id", "customer_address",
        "reference", "notes",
    ):
        t.add_row(key, str(dn.get(key, "–")))
    console.print(t)

    if dn.get("lines"):
        lt = Table(title="DN Items")
        lt.add_column("#", justify="right", style="dim")
        lt.add_column("Description")
        lt.add_column("Qty", justify="right")
        lt.add_column("Unit")
        for i, line in enumerate(dn["lines"], 1):
            lt.add_row(
                str(i), line.get("description", "–"),
                str(line.get("quantity", "–")),
                str(line.get("unit", "–")),
            )
        console.print(lt)


def _show_proforma_invoice(pf: dict) -> None:
    t = Table(title=f" {pf.get('proforma_number', '–')}")
    t.add_column("Field", style="cyan")
    t.add_column("Value")
    for key in (
        "proforma_number", "proforma_date", "valid_until",
        "vendor_name", "vendor_vat_id", "vendor_address", "vendor_iban",
        "customer_name", "customer_vat_id", "customer_address",
        "amount_net", "amount_vat", "amount_gross", "vat_rate",
        "currency", "reference", "payment_purpose", "notes",
    ):
        t.add_row(key, str(pf.get(key, "–")))
    console.print(t)

    if pf.get("lines"):
        lt = Table(title="PF Items")
        lt.add_column("#", justify="right", style="dim")
        lt.add_column("Description")
        lt.add_column("Qty", justify="right")
        lt.add_column("Price", justify="right")
        lt.add_column("Total", justify="right")
        for i, line in enumerate(pf["lines"], 1):
            lt.add_row(
                str(i), line.get("description", "–"),
                str(line.get("quantity", "–")),
                str(line.get("unit_price", "–")),
                str(line.get("total", "–")),
            )
        console.print(lt)

def _show_validation(val: dict) -> None:
    vt = Table(title="Validation")
    vt.add_column("Field", style="cyan")
    vt.add_column("Value")
    conf = val.get("confidence", 0)
    conf_style = "green" if conf >= 0.7 else "yellow" if conf >= 0.5 else "red"
    vt.add_row("confidence", f"[{conf_style}]{conf:.3f}[/{conf_style}]")
    vt.add_row("needs_review",
               "[yellow]yes[/yellow]" if val.get("needs_review")
               else "[green]no[/green]")
    if val.get("warnings"):
        vt.add_row("warnings", "\n".join(f"• {w}" for w in val["warnings"]))
    if val.get("critical_missing"):
        vt.add_row("critical missing", ", ".join(val["critical_missing"]))
    if val.get("manually_approved"):
        vt.add_row("approved at", val.get("approved_at", "–"))
    console.print(vt)

def _show_custom(payload: dict, doc_type: str) -> None:
    """Show a custom type record via registry spec."""
    try:
        from invoicebot.models.registry import get_registry
        spec = get_registry().get(doc_type)
        title = f"📄 {spec.display_name}"
    except Exception:
        spec = None
        title = f"📄 {doc_type}"

    number_field = _get_number_field(doc_type)
    number = payload.get(number_field, "") if number_field else ""
    if number:
        title += f" {number}"

    if spec is None:
        # Fallback – just show raw dict
        console.print(title)
        console.print(payload)
        return

    t = Table(title=title)
    t.add_column("Field", style="cyan")
    t.add_column("Value")
    for f in spec.fields:
        if f.type == "list":
            continue  # handled below
        val = payload.get(f.name)
        t.add_row(f.name, str(val) if val is not None else "–")
    console.print(t)

    # List fields
    for f in spec.fields:
        if f.type != "list":
            continue
        lines = payload.get(f.name) or []
        if not lines:
            continue
        lt = Table(title=f.name.replace("_", " ").title())
        lt.add_column("#", justify="right", style="dim")
        for ifname in f.item_fields:
            lt.add_column(ifname.replace("_", " ").title())
        for i, line in enumerate(lines, start=1):
            row = [str(i)]
            for ifname in f.item_fields:
                v = line.get(ifname) if isinstance(line, dict) else None
                row.append(str(v) if v is not None else "–")
            lt.add_row(*row)
        console.print(lt)

@app.command()
def show(doc_id: str = typer.Argument(..., help="Document ID (short hash)")) -> None:
    _bootstrap()
    try:
        data, path = _find_record(doc_id)
    except FileNotFoundError:
        console.print(f"[red]✗ Record not found: {doc_id}[/red]")
        raise typer.Exit(code=2)

    console.print(f"[dim]Location: {path}[/dim]")
    record_doc_type = data.get("doc_type", "invoice")
    console.print(f"[dim]Doc type: {record_doc_type}[/dim]")

    # Dispatch based on doc_type (fallback to whichever payload is populated)
    payload_map = {
        "invoice": ("invoice", _show_invoice),
        "contract": ("contract", _show_contract),
        "quote": ("quote", _show_quote),
        "receipt": ("receipt", _show_receipt),
        "credit_note": ("credit_note", _show_credit_note),
        "purchase_order": ("purchase_order", _show_purchase_order),
        "delivery_note": ("delivery_note", _show_delivery_note),
        "proforma_invoice": ("proforma_invoice", _show_proforma_invoice),
    }

    # Custom type – display via registry spec (record_doc_type not in payload_map
    # AND payload is stored in `custom` dict)
    if record_doc_type not in payload_map and data.get("custom"):
        _show_custom(data["custom"], record_doc_type)
        val = data.get("validation")
        if val:
            _show_validation(val)
        if data.get("llm"):
            console.print(
                f"\n[dim]Model: {data['llm']['model']} · "
                f"Prompt: {data['llm']['prompt_version']} · "
                f"{data['llm']['duration_ms']} ms · "
                f"retries: {data['llm']['retries']}[/dim]"
            )
        return

    # Try the recorded doc_type first; fall back to detecting populated payload
    key, show_fn = payload_map.get(record_doc_type, (None, None))
    payload = data.get(key) if key else None

    if payload is None:
        # Auto-fallback: find whichever payload is populated
        for dt, (k, fn) in payload_map.items():
            if isinstance(data.get(k), dict):
                payload = data[k]
                show_fn = fn
                key = k
                break

    if payload is None:
        console.print(
            f"[yellow]No structured data extracted. Stage: {data.get('stage')}[/yellow]"
        )
        if data.get("llm_error"):
            console.print(f"[dim]LLM error: {data['llm_error']}[/dim]")
        return

    show_fn(payload)

    val = data.get("validation")
    if val:
        _show_validation(val)

    if data.get("llm"):
        console.print(
            f"\n[dim]Model: {data['llm']['model']} · "
            f"Prompt: {data['llm']['prompt_version']} · "
            f"{data['llm']['duration_ms']} ms · "
            f"retries: {data['llm']['retries']}[/dim]"
        )


# ---------------------------------------------------------------------- review commands


@review_app.command("list")
def review_list() -> None:
    """List documents awaiting manual review."""
    _bootstrap()
    review_dir = Path("review")
    jsons = sorted(review_dir.glob("*.json")) if review_dir.exists() else []

    if not jsons:
        console.print("[dim]No documents in review.[/dim]")
        return

    t = Table(title=f"📋 {len(jsons)} document(s) awaiting review")
    t.add_column("Doc ID", style="cyan", no_wrap=True)
    t.add_column("Type", style="dim", no_wrap=True)
    t.add_column("Number", no_wrap=True)
    t.add_column("Party", overflow="fold")
    t.add_column("Amount", justify="right", no_wrap=True)
    t.add_column("Conf.", justify="right", no_wrap=True)
    t.add_column("Warnings", justify="right", no_wrap=True)

    for f in jsons:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue

        rec_type = data.get("doc_type", "invoice")
        val = data.get("validation", {}) or {}
        conf = val.get("confidence", 0.0)
        conf_style = "green" if conf >= 0.7 else "yellow" if conf >= 0.5 else "red"

        # Per-type display fields
        if rec_type == "contract" or isinstance(data.get("contract"), dict):
            c = data.get("contract", {}) or {}
            number = c.get("contract_number", "–")
            party = c.get("party_a_name", "–")
            amount = c.get("contract_value", "–")
        elif rec_type == "quote" or isinstance(data.get("quote"), dict):
            q = data.get("quote", {}) or {}
            number = q.get("quote_number", "–")
            party = q.get("vendor_name", "–")
            amount = q.get("amount_gross", "–")
        elif rec_type == "receipt" or isinstance(data.get("receipt"), dict):
            r = data.get("receipt", {}) or {}
            number = r.get("receipt_number", "–")
            party = r.get("payee_name", "–")
            amount = r.get("amount", "–")
        elif rec_type == "credit_note" or isinstance(data.get("credit_note"), dict):
            cn = data.get("credit_note", {}) or {}
            number = cn.get("credit_number", "–")
            party = cn.get("vendor_name", "–")
            amount = cn.get("amount_gross", "–")
        elif rec_type == "purchase_order" or isinstance(data.get("purchase_order"), dict):
            po = data.get("purchase_order", {}) or {}
            number = po.get("po_number", "–")
            party = po.get("supplier_name", "–")
            amount = po.get("amount_gross", "–")
        elif rec_type == "delivery_note" or isinstance(data.get("delivery_note"), dict):
            dn = data.get("delivery_note", {}) or {}
            number = dn.get("dn_number", "–")
            party = dn.get("vendor_name", "–")
            amount = "–"  # DN has no amount
        elif rec_type == "proforma_invoice" or isinstance(data.get("proforma_invoice"), dict):
            pf = data.get("proforma_invoice", {}) or {}
            number = pf.get("proforma_number", "–")
            party = pf.get("vendor_name", "–")
            amount = pf.get("amount_gross", "–")
        elif isinstance(data.get("custom"), dict):
            # Custom type
            custom = data["custom"]
            num_field = _get_number_field(rec_type)
            number = custom.get(num_field, "–") if num_field else "–"
            # Try to find a name-like field for display
            party = "–"
            for k in ("employee_name", "customer_name", "vendor_name",
                      "title", "service_name"):
                if custom.get(k):
                    party = custom[k]
                    break
            _, amt_field = _get_number_amount_fields(rec_type)
            amount = custom.get(amt_field, "–") if amt_field else "–"
        else:
            inv = data.get("invoice", {}) or {}
            number = inv.get("invoice_number", "–")
            party = inv.get("vendor_name", "–")
            amount = inv.get("amount_gross", "–")

        t.add_row(
            f.stem,
            rec_type,
            number,
            party,
            str(amount),
            f"[{conf_style}]{conf:.2f}[/{conf_style}]",
            str(len(val.get("warnings", []))),
        )
    console.print(t)
    console.print(
        "\n[dim]Use: [cyan]invoicebot review show <doc_id>[/cyan] · "
        "[cyan]approve <doc_id>[/cyan] · [cyan]reject <doc_id>[/cyan][/dim]"
    )


@review_app.command("show")
def review_show(doc_id: str = typer.Argument(..., help="Document ID")) -> None:
    """Show details of a review-pending document."""
    show(doc_id)


@review_app.command("approve")
def review_approve(doc_id: str = typer.Argument(..., help="Document ID")) -> None:
    """Approve a review-pending document → move to processed/."""
    _bootstrap()
    review_dir = Path("review")
    processed_dir = Path("processed")
    r_json = review_dir / f"{doc_id}.json"
    p_json = processed_dir / f"{doc_id}.json"

    if not r_json.exists():
        console.print(f"[red]✗ Not in review/: {doc_id}[/red]")
        raise typer.Exit(code=2)
    if p_json.exists():
        console.print(f"[yellow]⚠ Already in processed/: {doc_id}[/yellow]")
        raise typer.Exit(code=2)

    data = json.loads(r_json.read_text(encoding="utf-8"))
    data["stage"] = "approved"
    val = data.setdefault("validation", {})
    val["needs_review"] = False
    val["manually_approved"] = True
    val["approved_at"] = datetime.now().isoformat(timespec="seconds")

    ensure_dir(processed_dir)
    _write_payload(processed_dir, doc_id, data)
    r_json.unlink()

    # Move PDF if present
    r_pdf = review_dir / f"{doc_id}.pdf"
    if r_pdf.exists():
        r_pdf.rename(processed_dir / f"{doc_id}.pdf")

    console.print(f"[green]✓ Approved: {doc_id} → processed/[/green]")
    logger.info("Review approved: {}", doc_id)


@review_app.command("reject")
def review_reject(
    doc_id: str = typer.Argument(..., help="Document ID"),
    reason: str = typer.Option("", "--reason", "-r", help="Optional reason."),
) -> None:
    """Reject a review-pending document → move to rejected/."""
    _bootstrap()
    review_dir = Path("review")
    rejected_dir = Path("rejected")
    r_json = review_dir / f"{doc_id}.json"

    if not r_json.exists():
        console.print(f"[red]✗ Not in review/: {doc_id}[/red]")
        raise typer.Exit(code=2)

    data = json.loads(r_json.read_text(encoding="utf-8"))
    data["stage"] = "rejected_manually"
    val = data.setdefault("validation", {})
    val["rejected_at"] = datetime.now().isoformat(timespec="seconds")
    if reason:
        val["rejection_reason"] = reason

    ensure_dir(rejected_dir)
    _write_payload(rejected_dir, doc_id, data)
    r_json.unlink()

    r_pdf = review_dir / f"{doc_id}.pdf"
    if r_pdf.exists():
        r_pdf.rename(rejected_dir / f"{doc_id}.pdf")

    console.print(f"[yellow]✓ Rejected: {doc_id} → rejected/[/yellow]")
    logger.info("Review rejected: {} (reason: {})", doc_id, reason or "–")


# ---------------------------------------------------------------------- export (contract+invoice)

@app.command()
def export(
    fmt: str = typer.Option(
        "both", "--format", "-f",
        help="excel | csv | gsheets | both | all",
    ),
    include_review: bool = typer.Option(
        False, "--include-review",
        help="Also include documents from review/.",
    ),
    out: Path | None = typer.Option(
        None, "--out", "-o",
        help="Output directory for excel/csv (default: from config).",
    ),
    name: str | None = typer.Option(
        None, "--name", "-n",
        help="Base filename for excel/csv (default: <prefix>_<timestamp>).",
    ),
    gsheets_dry_run: bool = typer.Option(
        False, "--gsheets-dry-run",
        help="Prepare GSheets rows without sending (with --format gsheets).",
    ),
    gsheets_append: bool = typer.Option(
        False, "--gsheets-append",
        help="Append to existing GSheets data (default: overwrite).",
    ),
    doc_type: str = typer.Option(
        "invoice", "--doc-type",
        help="invoice | contract | quote | receipt | credit_note | all",
    ),
) -> None:
    """Export processed records to Excel, CSV, and/or Google Sheets (v1.3 – 5 types)."""
    _bootstrap()
    cfg = get_config()

    fmt = fmt.lower()
    valid_fmt = {"excel", "csv", "gsheets", "both", "all"}
    if fmt not in valid_fmt:
        console.print(
            f"[red]✗ --format must be one of: {', '.join(sorted(valid_fmt))}[/red]"
        )
        raise typer.Exit(code=2)

    if doc_type not in ("all",) and not _is_valid_doc_type(doc_type):
        console.print(
            f"[red]✗ --doc-type must be a built-in type, a custom type, "
            f"or 'all'[/red]"
        )
        console.print(
            f"[dim]   Known: {', '.join(_all_doc_types_including_custom())} [/dim]"
        )
        raise typer.Exit(code=2)

    if fmt == "both":
        formats = {"excel", "csv"}
    elif fmt == "all":
        formats = {"excel", "csv", "gsheets"}
    else:
        formats = {fmt}

    if doc_type == "all":
        doc_types_to_export = list(_all_doc_types_including_custom())
    else:
        doc_types_to_export = [doc_type]

    # ---------------------------------------------------------- load records per type
    folders = [Path("processed")]
    if include_review:
        folders.append(Path("review"))

    type_records: dict[str, list[dict]] = {}
    for dt in doc_types_to_export:
        type_records[dt] = _load_exportable_records(folders, doc_type=dt)

    total_records = sum(len(r) for r in type_records.values())
    if total_records == 0:
        if doc_type == "all":
            console.print(
                "[yellow]No records to export.[/yellow]\n"
                "[dim]Run [cyan]invoicebot process <folder>[/cyan] first.[/dim]"
            )
        else:
            console.print(
                f"[yellow]No records to export.[/yellow]\n"
                f"[dim]  (no {doc_type} records found)[/dim]\n"
                "[dim]Run [cyan]invoicebot process <folder>[/cyan] first.[/dim]"
            )
        return

    # ---------------------------------------------------------- export loop
    timestamp = datetime.now().strftime("%Y-%m-%d_%H%M")
    excel_dir = out if out is not None else cfg.export.excel_dir
    csv_dir = out if out is not None else cfg.export.csv_dir

    results: list[tuple[str, str, int]] = []

    with console.status(f"[cyan]Exporting {total_records} record(s)…[/cyan]"):
        for dt in doc_types_to_export:
            records = type_records[dt]
            if not records:
                continue

            default_prefix = _get_file_prefix(dt)
            if doc_type == "all":
                this_base = (
                    f"{name}_{default_prefix}" if name
                    else f"{default_prefix}_{timestamp}"
                )
            else:
                this_base = name or f"{default_prefix}_{timestamp}"

            # ---- Excel
            if "excel" in formats:
                try:
                    p = export_to_excel(
                        records,
                        Path(excel_dir) / f"{this_base}.xlsx",
                        doc_type=dt,
                    )
                    label = (
                        f"Excel ({dt})" if doc_type == "all" else "Excel"
                    )
                    results.append((label, str(p.resolve()), len(records)))
                except Exception as exc:
                    logger.exception("Excel export failed ({})", dt)
                    console.print(
                        f"[red]✗ Excel export failed ({dt}): {exc}[/red]"
                    )

            # ---- CSV
            if "csv" in formats:
                try:
                    p = export_to_csv(
                        records,
                        Path(csv_dir) / f"{this_base}.csv",
                        delimiter=cfg.export.csv_delimiter,
                        encoding=cfg.export.csv_encoding,
                        doc_type=dt,
                    )
                    label = (
                        f"CSV ({dt})" if doc_type == "all" else "CSV"
                    )
                    results.append((label, str(p.resolve()), len(records)))
                except Exception as exc:
                    logger.exception("CSV export failed ({})", dt)
                    console.print(
                        f"[red]✗ CSV export failed ({dt}): {exc}[/red]"
                    )

            # ---- Google Sheets
            if "gsheets" in formats:
                try:
                    gs_result = export_to_gsheets(
                        records, cfg,
                        dry_run=gsheets_dry_run,
                        append=gsheets_append,
                        doc_type=dt,
                    )
                    if doc_type == "all":
                        label = (
                            f"GSheets ({dt}, dry)" if gsheets_dry_run
                            else f"GSheets ({dt})"
                        )
                    else:
                        label = (
                            "GSheets (dry)" if gsheets_dry_run else "GSheets"
                        )
                    results.append(
                        (label, gs_result.spreadsheet_url,
                         gs_result.invoices_written)
                    )
                except GSheetsError as exc:
                    console.print(
                        f"[red]✗ GSheets export failed ({dt}): {exc}[/red]"
                    )
                except Exception as exc:
                    logger.exception("GSheets export failed ({})", dt)
                    console.print(
                        f"[red]✗ GSheets export failed ({dt}): {exc}[/red]"
                    )

    if not results:
        raise typer.Exit(code=1)

    # ---------------------------------------------------------- summary
    t = Table(title=f"📤 Exported {total_records} record(s)")
    t.add_column("Format", style="cyan")
    t.add_column("Path / URL", overflow="fold")
    t.add_column("Rows", justify="right", style="green")
    for label, path, n in results:
        t.add_row(label, path, str(n))
    console.print(t)

    # Per-type breakdown
    breakdown_lines: list[str] = []
    for dt in doc_types_to_export:
        records = type_records[dt]
        if not records:
            continue
        if dt == "invoice":
            items = sum(
                len(r.get("invoice", {}).get("lines") or []) for r in records
            )
            breakdown_lines.append(
                f"{len(records)} invoice(s), {items} line item(s)"
            )
        elif dt == "contract":
            items = sum(
                len(r.get("contract", {}).get("key_obligations") or [])
                for r in records
            )
            breakdown_lines.append(
                f"{len(records)} contract(s), {items} obligation(s)"
            )
        elif dt == "quote":
            items = sum(
                len(r.get("quote", {}).get("lines") or []) for r in records
            )
            breakdown_lines.append(
                f"{len(records)} quote(s), {items} line item(s)"
            )
        elif dt == "receipt":
            breakdown_lines.append(f"{len(records)} receipt(s)")
        elif dt == "credit_note":
            items = sum(
                len(r.get("credit_note", {}).get("lines") or [])
                for r in records
            )
            breakdown_lines.append(
                f"{len(records)} credit note(s), {items} line item(s)"
            )
        elif dt == "purchase_order":
            items = sum(
                len(r.get("purchase_order", {}).get("lines") or [])
                for r in records
            )
            breakdown_lines.append(
                f"{len(records)} purchase order(s), {items} line item(s)"
            )
        elif dt == "delivery_note":
            items = sum(
                len(r.get("delivery_note", {}).get("lines") or [])
                for r in records
            )
            breakdown_lines.append(
                f"{len(records)} delivery note(s), {items} line item(s)"
            )
        elif dt == "proforma_invoice":
            items = sum(
                len(r.get("proforma_invoice", {}).get("lines") or [])
                for r in records
            )
            breakdown_lines.append(
                f"{len(records)} pro-forma invoice(s), {items} line item(s)"
            )
        else:
            # Custom type
            items = sum(
                len(r.get("custom", {}).get("lines") or []) for r in records
            )
            breakdown_lines.append(
                f"{len(records)} {dt}(s), {items} line item(s)"
            )
    if breakdown_lines:
        console.print("\n[dim]" + " · ".join(breakdown_lines) + "[/dim]")

# added contract and invoice
def _load_exportable_records(
    folders: list[Path],
    doc_type: str = "invoice",
) -> list[dict]:
    """Load records matching the given doc_type.

    - Built-in type: records where ``record[doc_type]`` is a dict
    - Custom type: records where ``record["custom"]`` is a dict AND
      ``record["doc_type"] == doc_type``
    - "all": records where any built-in OR ``custom`` is a dict
    """
    if doc_type != "all" and doc_type not in _ALL_DOC_TYPES:
        # Might be a custom type
        try:
            from invoicebot.models.registry import get_registry
            registry = get_registry()
            if not registry.has(doc_type) or registry.get(doc_type).is_builtin:
                raise ValueError(f"Unknown doc_type: {doc_type!r}")
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError(f"Unknown doc_type: {doc_type!r}") from exc

    records: list[dict] = []
    skipped_no_doc = 0
    skipped_corrupt = 0
    is_builtin = doc_type in _ALL_DOC_TYPES

    for folder in folders:
        if not folder.exists():
            continue
        for f in sorted(folder.glob("*.json")):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
            except Exception as exc:
                logger.warning("Cannot read record {}: {}", f.name, exc)
                skipped_corrupt += 1
                continue

            if doc_type == "all":
                has_builtin = any(
                    isinstance(data.get(k), dict) for k in _ALL_DOC_TYPES
                )
                has_custom = isinstance(data.get("custom"), dict)
                if not (has_builtin or has_custom):
                    skipped_no_doc += 1
                    continue
            elif is_builtin:
                if not isinstance(data.get(doc_type), dict):
                    skipped_no_doc += 1
                    continue
            else:
                # Custom type
                if not isinstance(data.get("custom"), dict):
                    skipped_no_doc += 1
                    continue
                if data.get("doc_type") != doc_type:
                    skipped_no_doc += 1
                    continue

            records.append(data)

    records.sort(
        key=lambda r: (r.get("extracted_at", ""), r.get("doc_id", "")),
    )

    if skipped_no_doc:
        logger.info(
            "Skipped {} record(s) without matching doc_type", skipped_no_doc,
        )
    if skipped_corrupt:
        logger.warning("Skipped {} corrupt record(s)", skipped_corrupt)

    return records

# ---------------------------------------------------------------------- benchmark
@app.command()
def benchmark(
    count: int = typer.Option(20, "--count", "-n", help="Number of documents to benchmark."),
    seed: int = typer.Option(42, "--seed", "-s", help="Random seed for simulator."),
    threshold: float = typer.Option(
        0.90, "--threshold", "-t",
        help="Pass/fail threshold for critical fields (0.0–1.0).",
    ),
    out: Path = typer.Option(Path("benchmark"), "--out", "-o", help="Output directory."),
    limit: int | None = typer.Option(None, "--limit", "-L", help="Limit processed documents (for smoke runs)."),
    verbose: bool = typer.Option(False, "--verbose", help="Show per-document failure details."),
    doc_type: str = typer.Option(
        "invoice", "--doc-type",
        help="invoice | contract | quote | receipt | credit_note | mixed.",
    ),
) -> None:
    """E2E benchmark: generate → process → compare against ground truth."""
    _bootstrap()
    cfg = get_config()

    if count < 1:
        console.print("[red]✗ --count must be >= 1[/red]")
        raise typer.Exit(code=2)
    if not (0.0 < threshold <= 1.0):
        console.print("[red]✗ --threshold must be in (0.0, 1.0][/red]")
        raise typer.Exit(code=2)
    valid_bench_types = {"mixed"} | set(_all_doc_types_including_custom())
    if doc_type not in valid_bench_types:
        console.print(
            "[red]✗ --doc-type must be a built-in type, a custom type, "
            "or 'mixed'[/red]"
        )
        console.print(
            f"[dim]   Known: {', '.join(sorted(valid_bench_types))}[/dim]"
        )
        raise typer.Exit(code=2)

    # ---------------------------------------------------------- pre-flight
    if not is_ollama_available(cfg.ollama.base_url):
        console.print(
            Panel.fit(
                f"[red]Ollama not reachable at {cfg.ollama.base_url}[/red]\n\n"
                f"  Start: [cyan]ollama serve[/cyan]\n"
                f"  Pull:  [cyan]ollama pull {cfg.ollama.model}[/cyan]",
                title="⚠️  Ollama required",
                style="red",
            )
        )
        raise typer.Exit(code=3)
    if not has_model(cfg.ollama.model, cfg.ollama.base_url):
        console.print(
            f"[red]✗ Model {cfg.ollama.model} not available. "
            f"Run: ollama pull {cfg.ollama.model}[/red]"
        )
        raise typer.Exit(code=3)

    # ---------------------------------------------------------- 1. generate
    out = Path(out)
    ensure_dir(out)
    sim_dir = out / "simulated"
    console.print(
        f"[cyan]1/3[/cyan] Generating [bold]{count}[/bold] {doc_type} "
        f"document(s) → [dim]{sim_dir}[/dim]"
    )
    with console.status("[cyan]Simulating…[/cyan]"):
        generate(
            count=count, out_dir=sim_dir, seed=seed,
            with_scans=False, doc_type=doc_type,
        )

    pdfs = sorted((sim_dir / "pdf").glob("*.pdf"))
    if limit is not None and limit > 0:
        pdfs = pdfs[:limit]
    if not pdfs:
        console.print("[red]✗ No PDFs generated[/red]")
        raise typer.Exit(code=2)

    # ---------------------------------------------------------- 2. process
    console.print(
        f"[cyan]2/3[/cyan] Processing [bold]{len(pdfs)}[/bold] PDF(s) "
        f"via {cfg.ollama.model}"
    )

    results: list[dict] = []
    errors: list[tuple[str, str]] = []
    classification_stats = {"correct": 0, "total": 0}

    # v1.1 / A': single LLM instance reused across the batch.
    shared_llm = create_llm(
        base_url=cfg.ollama.base_url,
        model=cfg.ollama.model,
        temperature=cfg.ollama.temperature,
        num_ctx=cfg.ollama.num_ctx,
        timeout_s=cfg.ollama.timeout_s,
    )

    with console.status(f"[cyan]Processing 0/{len(pdfs)}…[/cyan]") as status:
        for i, pdf in enumerate(pdfs, 1):
            status.update(f"[cyan]Processing {i}/{len(pdfs)}: {pdf.name}[/cyan]")
            try:
                text_result = extract_text_pdf(
                    pdf, min_chars=cfg.pdf.min_text_chars_for_digital,
                )
                if text_result.method != "digital":
                    errors.append((pdf.name, f"needs OCR ({text_result.method})"))
                    continue

                # --- determine which extractor to call
                if doc_type == "mixed":
                    effective_doc_type, signals = classify_document(
                        text_result.text
                    )
                    # Compare classifier to actual ground-truth type
                    expected_dt = _expected_type_from_pdf(pdf)
                    classification_stats["total"] += 1
                    if effective_doc_type == expected_dt:
                        classification_stats["correct"] += 1
                else:
                    effective_doc_type = doc_type

                # --- call the appropriate extractor (unified v1.3)
                llm_result = extract_document(
                    text_result.text, effective_doc_type,
                    base_url=cfg.ollama.base_url,
                    model=cfg.ollama.model,
                    temperature=cfg.ollama.temperature,
                    num_ctx=cfg.ollama.num_ctx,
                    timeout_s=cfg.ollama.timeout_s,
                    min_text_chars=cfg.ollama.min_text_chars,
                    llm=shared_llm,
                )
                predicted = llm_result.document.model_dump(mode="json")

                gt_path = sim_dir / "ground_truth" / f"{pdf.stem}.json"
                if not gt_path.exists():
                    errors.append(
                        (pdf.name, f"ground truth not found: {gt_path.name}")
                    )
                    continue
                gt = json.loads(gt_path.read_text(encoding="utf-8"))

                results.append({
                    "name": pdf.stem,
                    "doc_type": effective_doc_type,
                    "predicted": predicted,
                    "expected": gt,
                    "duration_ms": llm_result.duration_ms,
                    "retries": llm_result.retries,
                    "fallback_used": llm_result.fallback_used,
                })
            except (LLMExtractionError, OllamaUnavailableError) as exc:
                errors.append((pdf.name, str(exc)))
            except Exception as exc:
                errors.append((pdf.name, f"{type(exc).__name__}: {exc}"))

    if not results:
        console.print(
            Panel.fit(
                "[red]No documents could be processed.[/red]\n"
                f"Errors: {len(errors)}",
                title="❌ Benchmark failed",
                style="red",
            )
        )
        for name, err in errors[:5]:
            console.print(f"  [red]•[/red] {name}: {err}")
        raise typer.Exit(code=1)

    # ---------------------------------------------------------- 3. compare
    console.print("[cyan]3/3[/cyan] Comparing against ground truth…")

    per_record: list[dict[str, float]] = []
    for r in results:
        compare_fn = _get_compare_fn(r["doc_type"])
        per_record.append(compare_fn(r["predicted"], r["expected"]))

    agg = aggregate_accuracy(per_record)
    overall = overall_accuracy(agg)

    # Critical fields differ by doc type; use the right set(s)
    if doc_type == "mixed":
        measured_types = {r["doc_type"] for r in results}
        critical = {}
        for dt in measured_types:
            fn = _get_critical_fn(dt)
            for k, v in fn(agg).items():
                if k in agg:
                    critical[k] = v
    else:
        fn = _get_critical_fn(doc_type)
        critical = fn(agg)

    worst_critical = min(critical.values()) if critical else 0.0
    passed = worst_critical >= threshold

    # Optional classifier accuracy (mixed only)
    classifier_accuracy = None
    if doc_type == "mixed" and classification_stats["total"] > 0:
        classifier_accuracy = (
            classification_stats["correct"] / classification_stats["total"]
        )

    # ---------------------------------------------------------- save results
    result_file = out / f"results_seed{seed}_{len(results)}doc_{doc_type}.json"
    result_file.write_text(
        json.dumps({
            "seed": seed,
            "count": len(results),
            "doc_type": doc_type,
            "errors": [{"name": n, "error": e} for n, e in errors],
            "aggregated": agg,
            "overall": overall,
            "critical": critical,
            "threshold": threshold,
            "passed": passed,
            "model": cfg.ollama.model,
            "classifier_accuracy": classifier_accuracy,
            "per_record": [
                {
                    "name": r["name"],
                    "doc_type": r["doc_type"],
                    "duration_ms": r["duration_ms"],
                    "retries": r["retries"],
                    "fallback_used": r["fallback_used"],
                    "fields": per_record[i],
                }
                for i, r in enumerate(results)
            ],
        }, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    # ---------------------------------------------------------- print
    _print_benchmark(
        results, agg, overall, critical, threshold, passed,
        errors, verbose, result_file, doc_type, classifier_accuracy,
    )

    if not passed:
        raise typer.Exit(code=1)


def _print_benchmark(
    results: list[dict],
    agg: dict[str, float],
    overall: float,
    critical: dict[str, float],
    threshold: float,
    passed: bool,
    errors: list[tuple[str, str]],
    verbose: bool,
    result_file: Path,
    doc_type: str = "invoice",
    classifier_accuracy: float | None = None,
) -> None:
    # Which fields are "critical" for display
    if doc_type == "mixed":
        critical_fields_set: set[str] = set()
        for s in _CRITICAL_SET_BY_TYPE.values():
            critical_fields_set |= s
    else:
        critical_fields_set = _get_critical_set(doc_type)

    # --- per-field accuracy table (worst first)
    t = Table(title=f"📊 Field-level accuracy ({len(results)} document(s))")
    t.add_column("Field", style="cyan")
    t.add_column("Accuracy", justify="right")
    t.add_column("", justify="left", style="dim")

    for field in sorted(agg, key=lambda f: (agg[f], f)):
        acc = agg[field]
        color = "green" if acc >= threshold else "yellow" if acc >= 0.7 else "red"
        bar_len = int(acc * 20)
        bar = "█" * bar_len + "░" * (20 - bar_len)
        critical_marker = "🔑" if field in critical_fields_set else "  "
        t.add_row(
            f"{critical_marker} {field}",
            f"[{color}]{acc * 100:5.1f}%[/{color}]",
            f"[{color}]{bar}[/{color}]",
        )
    console.print(t)

    # --- critical fields box
    ct = Table(title=f"🔑 Critical fields (threshold: {threshold * 100:.0f}%)")
    ct.add_column("Field", style="cyan")
    ct.add_column("Accuracy", justify="right")
    ct.add_column("Status")
    for field in sorted(critical):
        acc = critical[field]
        ok = acc >= threshold
        color = "green" if ok else "red"
        ct.add_row(field, f"[{color}]{acc * 100:5.1f}%[/{color}]",
                   f"[{color}]{'✓' if ok else '✗'}[/{color}]")
    console.print(ct)

    # --- classifier accuracy (mixed only)
    if classifier_accuracy is not None:
        color = (
            "green" if classifier_accuracy >= threshold
            else "yellow" if classifier_accuracy >= 0.7
            else "red"
        )
        console.print(
            f"\n[cyan]Doc-type classification:[/cyan] "
            f"[{color}]{classifier_accuracy * 100:.1f}%[/{color}]"
        )

    # --- per-document summary (if verbose)
    if verbose:
        console.print("\n[cyan]Per-document results:[/cyan]")
        vt = Table()
        vt.add_column("Document")
        vt.add_column("Type", style="dim")
        vt.add_column("Overall", justify="right")
        vt.add_column("Duration", justify="right", style="dim")
        vt.add_column("Retries", justify="right", style="dim")
        for r in results:
            compare_fn = _get_compare_fn(r["doc_type"])
            fields = compare_fn(r["predicted"], r["expected"])
            acc = sum(fields.values()) / len(fields)
            color = (
                "green" if acc >= threshold
                else "yellow" if acc >= 0.7
                else "red"
            )
            vt.add_row(
                r["name"],
                r["doc_type"],
                f"[{color}]{acc * 100:5.1f}%[/{color}]",
                f"{r['duration_ms']} ms",
                str(r["retries"]),
            )
        console.print(vt)

    # --- timing
    if results:
        durations = [r["duration_ms"] for r in results]
        avg = sum(durations) / len(durations)
        total_s = sum(durations) / 1000
        console.print(
            f"\n[dim]Timing: avg {avg:.0f} ms/document · "
            f"total {total_s:.1f}s[/dim]"
        )

    # --- errors
    if errors:
        console.print(f"\n[yellow]⚠ {len(errors)} error(s):[/yellow]")
        for name, err in errors[:10]:
            console.print(f"  [red]•[/red] {name}: {err}")
        if len(errors) > 10:
            console.print(f"  [dim]… and {len(errors) - 10} more[/dim]")

    # --- final verdict
    console.print()
    if passed:
        console.print(
            Panel.fit(
                f"[green][bold]✓ PASSED[/bold][/green]\n\n"
                f"Overall accuracy: [bold]{overall * 100:.1f}%[/bold]\n"
                f"Worst critical field: [bold]{min(critical.values()) * 100:.1f}%[/bold] "
                f"(threshold {threshold * 100:.0f}%)\n"
                f"Results saved to: [dim]{result_file}[/dim]",
                title="🎉 Benchmark",
                style="green",
            )
        )
    else:
        worst_field = min(critical, key=critical.get)
        console.print(
            Panel.fit(
                f"[red][bold]✗ FAILED[/bold][/red]\n\n"
                f"Overall accuracy: [bold]{overall * 100:.1f}%[/bold]\n"
                f"Worst critical: [bold]{worst_field}[/bold] "
                f"at {critical[worst_field] * 100:.1f}% "
                f"(threshold {threshold * 100:.0f}%)\n"
                f"Results saved to: [dim]{result_file}[/dim]",
                title="⚠️  Benchmark",
                style="red",
            )
        )
# ---------------------------------------------------------------------- stats

@app.command()
def stats() -> None:
    """Show processing statistics (grouped by stage/method and folder)."""
    _bootstrap()

    def _collect(folder: Path) -> dict[str, int]:
        counts: dict[str, int] = {}
        if not folder.exists():
            return counts
        for f in folder.glob("*.json"):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                stage = data.get("stage", "unknown")
                counts[stage] = counts.get(stage, 0) + 1
            except Exception:
                counts["corrupt"] = counts.get("corrupt", 0) + 1
        return counts

    t = Table(title="📊 SmartDoc statistics")
    t.add_column("Folder", style="dim")
    t.add_column("Stage", style="cyan")
    t.add_column("Count", justify="right", style="green")

    total = 0
    for folder_name in ("processed", "review", "rejected"):
        counts = _collect(Path(folder_name))
        if not counts:
            t.add_row(folder_name, "[dim]–[/dim]", "0")
            continue
        for stage in sorted(counts):
            t.add_row(folder_name, stage, str(counts[stage]))
            total += counts[stage]

    t.add_section()
    t.add_row("[bold]TOTAL[/bold]", "", f"[bold]{total}[/bold]")
    console.print(t)

#-------------------------------------------------------------------------helper functions
def _platform_name() -> str:
    """Return a friendly platform name for the doctor banner."""
    system = platform.system()
    if system == "Windows":
        return f"Windows {platform.release()}"
    if system == "Darwin":
        ver = platform.mac_ver()[0] or platform.release()
        return f"macOS {ver}"
    if system == "Linux":
        try:
            distro = platform.freedesktop_os_release().get(
                "PRETTY_NAME", "Linux"
            )
            return distro
        except (AttributeError, OSError):
            return "Linux"
    return system


def _install_hint(tool: str) -> str:
    """Return a platform-appropriate install hint for a given tool."""
    system = platform.system()
    hints = {
        "tesseract": {
            "Windows": "https://github.com/UB-Mannheim/tesseract/wiki",
            "Linux": "sudo apt install tesseract-ocr tesseract-ocr-slv",
            "Darwin": "brew install tesseract tesseract-lang",
        },
        "poppler": {
            "Windows": (
                "https://github.com/oschwartz10612/poppler-windows/releases"
            ),
            "Linux": "sudo apt install poppler-utils",
            "Darwin": "brew install poppler",
        },
        "ollama": {
            "Windows": "https://ollama.com/download/windows",
            "Linux": "curl -fsSL https://ollama.com/install.sh | sh",
            "Darwin": "brew install ollama",
        },
    }
    return hints.get(tool, {}).get(system, "see docs/TROUBLESHOOTING.md")


def _check_tesseract_langs(tess_cmd: str | None) -> tuple[bool, str]:
    exe = tess_cmd or shutil.which("tesseract")
    if not exe:
        return False, "not found"
    try:
        result = subprocess.run(
            [exe, "--list-langs"],
            capture_output=True, text=True, timeout=5, check=False,
        )
        output = (result.stdout or "") + (result.stderr or "")
        langs = [
            line.strip() for line in output.splitlines()
            if line.strip() and not line.lower().startswith("list")
        ]
        has_slv = "slv" in langs
        has_eng = "eng" in langs
        flags = [f"slv {'✓' if has_slv else '✗'}", f"eng {'✓' if has_eng else '✗'}"]
        return has_slv, f"{len(langs)} lang(s): {', '.join(flags)}"
    except Exception as exc:
        return False, f"error ({exc})"
# ---------------------------------------------------------------------- types

@app.command()
def types(
    verbose: bool = typer.Option(False, "--verbose", "-v",
                                  help="Show field counts + prompt paths"),
    custom_only: bool = typer.Option(False, "--custom",
                                      help="Only custom types"),
    builtin_only: bool = typer.Option(False, "--builtin",
                                       help="Only built-in types"),
) -> None:
    """List all registered document types (built-in + custom)."""
    _bootstrap()
    from invoicebot.models.registry import get_registry

    registry = get_registry()

    if custom_only:
        _print_types_section("Custom", registry.list_custom(), verbose)
        return
    if builtin_only:
        _print_types_section("Built-in", registry.list_builtin(), verbose)
        return

    total = len(registry.list_all())
    console.print(f"[bold cyan]📋 Registered document types ({total})[/bold cyan]")
    _print_types_section("Built-in", registry.list_builtin(), verbose)
    _print_types_section(
        "Custom", registry.list_custom(), verbose,
        note="from config/custom_types/",
    )


def _print_types_section(
    section: str,
    specs: list,
    verbose: bool,
    note: str = "",
) -> None:
    """Print one section of types table."""
    console.print(f"\n[bold]{section}[/bold] ({len(specs)})"
                  + (f" [dim]– {note}[/dim]" if note else ""))

    if not specs:
        console.print("  [dim](none)[/dim]")
        return

    t = Table(show_header=True)
    t.add_column("ID", style="cyan")
    t.add_column("Display Name")
    t.add_column("Fields", justify="right", style="dim")
    if verbose:
        t.add_column("Prompt", style="dim")
        t.add_column("Signals", justify="right", style="dim")

    for spec in specs:
        row = [
            spec.name,
            spec.display_name,
            str(len(spec.fields)) if spec.fields else "–",
        ]
        if verbose:
            row.append(str(spec.prompt_path))
            row.append(str(len(spec.detection_signals)))
        t.add_row(*row)

    console.print(t)

# ---------------------------------------------------------------------- scaffold

@app.command("types-scaffold")
def types_scaffold(
    name: str = typer.Argument(..., help="Custom type name (lowercase identifier)."),
    display_name: str | None = typer.Option(None, "--display-name"),
    force: bool = typer.Option(False, "--force", "-f",
                                help="Overwrite existing files."),
) -> None:
    """Generate starter YAML + prompts for a new custom type."""
    _bootstrap()

    # Validate name
    if not name.isidentifier() or name != name.lower():
        console.print(
            f"[red]✗ Invalid name: {name!r}. "
            f"Must be lowercase Python identifier (e.g. 'my_doc_type').[/red]"
        )
        raise typer.Exit(code=2)

    from invoicebot.models.registry import BUILTIN_TYPE_NAMES
    if name in BUILTIN_TYPE_NAMES:
        console.print(
            f"[red]✗ {name!r} is a built-in type name. Pick a different name.[/red]"
        )
        raise typer.Exit(code=2)

    cfg = get_config()
    custom_types_dir = Path(cfg.custom_types.folder)
    prompts_dir = Path("config/prompts/custom")

    yaml_path = custom_types_dir / f"{name}.yaml"
    prompt_path = prompts_dir / f"{name}_v1.0.txt"
    fallback_path = prompts_dir / f"{name}_simple.txt"

    for p in (yaml_path, prompt_path, fallback_path):
        if p.exists() and not force:
            console.print(
                f"[red]✗ File exists: {p} (use --force to overwrite)[/red]"
            )
            raise typer.Exit(code=2)

    display = display_name or name.replace("_", " ").title()

    custom_types_dir.mkdir(parents=True, exist_ok=True)
    prompts_dir.mkdir(parents=True, exist_ok=True)

    yaml_path.write_text(_scaffold_yaml(name, display), encoding="utf-8")
    prompt_path.write_text(_scaffold_prompt(name, display), encoding="utf-8")
    fallback_path.write_text(_scaffold_simple_prompt(name, display), encoding="utf-8")

    console.print(Panel.fit(
        f"[green]✓ Scaffold created[/green]\n\n"
        f"  YAML:            {yaml_path}\n"
        f"  Prompt:          {prompt_path}\n"
        f"  Fallback prompt: {fallback_path}\n\n"
        f"[bold]Next steps:[/bold]\n"
        f"  1. Edit the YAML to match your document fields\n"
        f"  2. Edit the prompt template\n"
        f"  3. Restart the CLI (registry loads at startup)\n"
        f"  4. Run: invoicebot types\n"
        f"  5. Try: invoicebot simulate --doc-type {name}",
        title="📝 Scaffold",
    ))


def _scaffold_yaml(name: str, display: str) -> str:
    return f'''# SmartDoc v1.5 – Custom document type: {display}
# Generated by `invoicebot types scaffold`

name: {name}
display_name: "{display}"
description: "TODO: describe what this document type represents"

number_field: {name}_number
number_prefix: "DOC-"
number_format: "DOC-YYYY-NNNN"

fields:
  - name: {name}_number
    type: str
    required: true
  - name: {name}_date
    type: date
    required: true
  - name: title
    type: str
    required: true
  - name: amount
    type: decimal
    required: false
  - name: currency
    type: str
    required: false
    default: "EUR"
  - name: notes
    type: str
    required: false
  - name: lines
    type: list
    item_fields: [description, quantity, amount]

critical_fields:
  - {name}_number
  - {name}_date
  - title

rules:
  - type: line_sum
    lines_field: lines
    lines_amount_field: amount
    target_field: amount
  - type: non_negative
    fields: [amount]

detection_signals:
  - "\\\\b{name.replace('_', ' ')}\\\\b"
  - "\\\\b{name}_number\\\\b"

simulator:
  line_count: [1, 5]

prompt_path: "config/prompts/custom/{name}_v1.0.txt"
fallback_prompt_path: "config/prompts/custom/{name}_simple.txt"
'''


def _scaffold_prompt(name: str, display: str) -> str:
    return f'''Extract {display} data from the text below and return ONLY a valid JSON object.

RULES:
1. Return JSON with the exact keys shown in the schema. No extra fields.
2. If a field cannot be found, use null (never invent values).
3. Convert dates to ISO format YYYY-MM-DD.
4. Convert amounts to decimal numbers with a dot.

SCHEMA (edit to match your YAML fields):
{{
  "{name}_number": "string",
  "{name}_date": "YYYY-MM-DD",
  "title": "string",
  "amount": 0.00,
  "currency": "EUR",
  "notes": "string or null",
  "lines": [
    {{"description": "string", "quantity": 0, "amount": 0.00}}
  ]
}}

{display.upper()} TEXT:
---
{{{name}_text}}
---

Return ONLY a JSON object, without markdown tags. JSON:
'''


def _scaffold_simple_prompt(name: str, display: str) -> str:
    return f'''Extract {display} data from the text below. Return ONLY valid JSON.

Fields: {name}_number (required), {name}_date (YYYY-MM-DD, required),
title (required), amount (number), currency (default EUR),
notes (string or null), lines (array of {{description, quantity, amount}}).

Rules:
- Missing → null
- Dates: ISO YYYY-MM-DD.
- Amounts: decimal with dot.

TEXT:
---
{{{name}_text}}
---

JSON:
'''

# ---------------------------------------------------------------------- doctor

@app.command()
def doctor() -> None:
    """Check environment: Python, packages, fonts, Ollama, Tesseract, Poppler."""
    _bootstrap()
    cfg = get_config()
    console.print(Panel.fit(
        f"invoicebot doctor  ·  v{__version__}  ·  {_platform_name()}",
        style="cyan",
    ))

    _line("Python >= 3.11", sys.version_info >= (3, 11), sys.version.split()[0])

    for label, mod in (
        ("reportlab", "reportlab"), ("Pillow", "PIL"),
        ("pdf2image", "pdf2image"), ("pytesseract", "pytesseract"),
        ("pypdf", "pypdf"), ("typer", "typer"),
        ("rich", "rich"), ("pydantic", "pydantic"),
        ("langchain_core", "langchain_core"),
        ("langchain_ollama", "langchain_ollama"),
    ):
        try:
            __import__(mod)
            _line(f"package: {label}", True, "installed")
        except ImportError:
            _line(f"package: {label}", False, "MISSING")

    try:
        reg, bold = find_fonts()
        _line("font (regular)", True, str(reg))
        _line("font (bold)", bold is not None, str(bold) if bold else "using regular")
    except FileNotFoundError as exc:
        _line("font", False, str(exc).splitlines()[0])

    tess_ok = is_tesseract_available()
    tess_cmd = cfg.ocr.tesseract_cmd
    if tess_ok:
        _line("Tesseract", True, tess_cmd or shutil.which("tesseract") or "in PATH")
        slv_ok, lang_info = _check_tesseract_langs(tess_cmd)
        _line("Tesseract languages", slv_ok, lang_info)
    else:
        _line("Tesseract", False, "not installed (needed for OCR)")
        console.print(
            f"    [dim]→ Install: {_install_hint('tesseract')}\n"
            f"    → Or set SMARTDOC_OCR__TESSERACT_CMD in .env[/dim]"
        )

    poppler_ok = is_poppler_available()
    _line("Poppler (pdftoppm)", poppler_ok,
          shutil.which("pdftoppm") or "not in PATH")
    if not poppler_ok:
        console.print(
            f"    [dim]→ Install: {_install_hint('poppler')}[/dim]"
        )

    if is_ollama_available(cfg.ollama.base_url):
        _line("Ollama service", True, cfg.ollama.base_url)
        if has_model(cfg.ollama.model, cfg.ollama.base_url):
            _line(f"Ollama model ({cfg.ollama.model})", True, "available")
        else:
            _line(f"Ollama model ({cfg.ollama.model})", False,
                  f"run: ollama pull {cfg.ollama.model}")
    else:
        _line("Ollama service", False,
              f"unreachable at {cfg.ollama.base_url}")
        console.print(
            f"    [dim]→ Install: {_install_hint('ollama')}\n"
            f"    → Start: ollama serve[/dim]"
        )

    _line("prompt (main)", cfg.ollama.prompt_path.exists(), str(cfg.ollama.prompt_path))
    _line("prompt (fallback)", cfg.ollama.fallback_prompt_path.exists(),
          str(cfg.ollama.fallback_prompt_path))

    # --- IMAP
    if cfg.imap.user:
        _line("IMAP user", True, cfg.imap.user)
        password = os.environ.get(cfg.imap.password_env)
        if password:
            _line("IMAP password", True, f"from {cfg.imap.password_env}")
            try:
                from imap_tools import MailBox as _MailBox
                with _MailBox(
                    cfg.imap.host, port=cfg.imap.port
                ).login(
                    cfg.imap.user, password, initial_folder=cfg.imap.folder
                ) as mb:
                    folders = [f.name for f in mb.folder.list()]
                _line("IMAP connection", True, f"{cfg.imap.host}:{cfg.imap.port}")
                _line(
                    "IMAP folders", True,
                    ", ".join(folders[:8]) + (" …" if len(folders) > 8 else ""),
                )
            except Exception as exc:
                _line(
                    "IMAP connection", False,
                    f"{type(exc).__name__}: {exc}",
                )
        else:
            _line(
                "IMAP password", False,
                f"env var {cfg.imap.password_env} not set (see docs/SETUP_GMAIL.md)",
            )
    else:
        _line("IMAP", False, "not configured (see docs/SETUP_GMAIL.md)")

    # --- Custom types
    try:
        from invoicebot.models.registry import get_registry
        registry = get_registry()
        custom = registry.custom_types()
        folder = Path(get_config().custom_types.folder)
        folder_ok = folder.exists()
        _line(
            "Custom types folder", folder_ok,
            f"{folder} ({len(list(folder.glob('*.yaml'))) if folder_ok else 0} yaml)",
        )
        if custom:
            _line(
                "Custom types loaded", True,
                f"{len(custom)}: {', '.join(custom)}",
            )
        else:
            _line("Custom types loaded", True, "(none – add YAMLs to config/custom_types/)")
    except Exception as exc:
        _line("Custom types", False, f"{type(exc).__name__}: {exc}")

    _line("config file", Path("config/config.yaml").exists(), "config/config.yaml")
    _line(".env file", Path(".env").exists(), ".env (optional)")

    # --- GSHEET     
    if cfg.gsheets.spreadsheet_id:
        creds_path = Path(cfg.gsheets.credentials_path)
        creds_ok = creds_path.exists()
        _line("GSheets credentials", creds_ok, str(creds_path))

        if creds_ok:
            try:
                import json as _json
                creds_data = _json.loads(creds_path.read_text(encoding="utf-8"))
                email = creds_data.get("client_email", "")
                if email:
                    _line("GSheets service account", True, email)
                else:
                    _line("GSheets service account", False, "client_email missing")
            except Exception as exc:
                _line(
                    "GSheets service account", False,
                    f"cannot parse JSON: {type(exc).__name__}",
                )

            # Try a live connection (only when configured)
            try:
                from google.oauth2.service_account import (
                    Credentials as _GSCreds,
                )
                from gspread import authorize as _gsauthorize

                _creds = _GSCreds.from_service_account_file(
                    str(creds_path),
                    scopes=["https://www.googleapis.com/auth/spreadsheets"],
                )
                _client = _gsauthorize(_creds)
                _sh = _client.open_by_key(cfg.gsheets.spreadsheet_id)
                _ws_names = [ws.title for ws in _sh.worksheets()]
                _line("GSheets connection", True, _sh.title)
                _line(
                    "GSheets worksheets", True,
                    ", ".join(_ws_names) if _ws_names else "(none)",
                )
            except Exception as exc:
                _line(
                    "GSheets connection", False,
                    f"{type(exc).__name__}: {exc}",
                )
                    
        else:
            _line(
                "GSheets credentials", False,
                f"file not found: {creds_path} (see docs/SETUP_GOOGLE_SHEETS.md)",
            )
    else:
        _line(
            "GSheets", False,
            "not configured (see docs/SETUP_GOOGLE_SHEETS.md)",
        )


def main() -> None:
    app()


if __name__ == "__main__":
    main()
