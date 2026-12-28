# Architecture – Smart Document Simulator v1.4

Technical overview. 

---

## Overview

SmartDoc is a **modular monolith** with a **pipe-and-filter** style:

```
PDF → [text extraction] → [OCR if needed] → [LLM] → [validation]
    → [routing: processed | review | rejected] → [export]
```

Everything runs **locally** – no microservices, no cloud.

---

## Layers

### 1. Presentation (CLI)

- **`cli.py`** – Typer commands: `simulate`, `process`, `export`, `review`, `benchmark`, `stats`, `doctor`, `show`
- Colored output via **Rich**
- Config loaded once per invocation

### 2. Application (pipeline)

- **Pipeline** is not a separate module – it's built into `cli.process()`. Sequence:
  1. `extract_text_pdf` (M4)
  2. `extract_text_ocr` (M5) – fallback
  3. `extract_invoice` (M6)
  4. `validate_invoice` (M7)
  5. Routing to `processed/` / `review/` / `rejected/`
  6. `export_to_excel` / `export_to_csv` (M8)

### 3. Data (models + storage)

- **Pydantic models**: `Invoice`, `InvoiceLine`, `ExtractionRecord`
- **JSON files** as the primary store (one record = one `.json` in a folder)
- **No database** – `processed/<doc_id>.json` is the single source of truth
- **Excel/CSV** generated on demand from JSON

---

## Modules

```
src/invoicebot/
├── cli.py                  # CLI commands
├── config.py               # pydantic-settings + YAML
├── logging.py              # loguru setup
├── models/
│   ├── invoice.py          # Invoice, InvoiceLine
│   ├── contract.py         # Contract
│   ├── quote.py            # Quote, QuoteLine          ← v1.3
│   ├── receipt.py          # Receipt                   ← v1.3
│   ├── credit_note.py      # CreditNote, CreditLine    ← v1.3
│   ├── purchase_order.py   # PurchaseOrder, POLine     ← v1.4
│   ├── delivery_note.py    # DeliveryNote, DNLine      ← v1.4 (NO prices)
│   ├── proforma_invoice.py # ProformaInvoice, PFLine   ← v1.4
│   └── record.py           # ExtractionRecord (audit)
├── fetchers/               # ← v1.1
│   └── imap_fetcher.py
├── extractors/
│   ├── pdf_text.py         # pypdf
│   ├── ocr.py              # Tesseract + Poppler
│   ├── llm_extractor.py    # LangChain + Ollama (invoice + contract)
│   └── doc_classifier.py   # multi-class (8 types)      ← v1.4
├── validators/
│   ├── invoice_validator.py
│   ├── contract_validator.py
│   ├── quote_validator.py       # ← v1.3
│   ├── receipt_validator.py     # ← v1.3
│   ├── credit_note_validator.py # ← v1.3
│   ├── purchase_order_validator.py    # ← v1.4
│   ├── delivery_note_validator.py     # ← v1.4 (no amounts)
│   └── proforma_invoice_validator.py  # ← v1.4
├── exporters/
│   ├── _common.py          # 5 field sets
│   ├── excel.py            # config-driven (5 types)
│   ├── csv.py              # config-driven (5 types)
│   └── gsheets.py          # config-driven (5 types)
├── simulator/
│   ├── generator.py        # orchestrator
│   ├── data.py             # Faker + custom lists
│   ├── templates.py        # 3 ReportLab layouts
│   ├── contract_templates.py   # ← v1.2: contract ReportLab template
│   ├── scanner.py          # PDF degradation
│   ├── validators.py       # Fictional TI VAT (mod 11) & IBAN (mod 97)
│   ├── quote_templates.py           # ← v1.3
│   ├── receipt_templates.py         # ← v1.3
│   ├── credit_note_templates.py     # ← v1.3
│   ├── purchase_order_templates.py  # ← v1.4
│   ├── delivery_note_templates.py   # ← v1.4
│   ├── proforma_invoice_templates.py # ← v1.4
│   ├── fonts.py            # TTF discovery
│   └── manifest.py         # manifest.json
└── utils/
    ├── hashing.py          # SHA-256, doc_id
    ├── text_clean.py       # normalization
    ├── files.py            # pathlib helpers
    └── comparison.py       # ground-truth comparison (M9)
```

---

## Data model

### `Invoice` (main)

```python
class Invoice(BaseModel):
    invoice_number: str
    invoice_date: date
    due_date: date | None
    vendor_name: str
    vendor_vat_id: str | None
    vendor_address: str | None
    vendor_iban: str | None
    customer_name: str | None
    customer_vat_id: str | None
    amount_net: Decimal
    amount_vat: Decimal
    amount_gross: Decimal
    vat_rate: Decimal | None
    currency: str = "EUR"
    lines: list[InvoiceLine] = []
    reference: str | None
    payment_purpose: str | None
    notes: str | None
```

### `Contract` (v1.2)

```python
class Contract(BaseModel):
    contract_number: str | None
    contract_date: date | None
    effective_date: date | None
    end_date: date | None
    party_a_name: str                    # REQUIRED
    party_a_vat_id: str | None
    party_a_address: str | None
    party_b_name: str                    # REQUIRED
    party_b_vat_id: str | None
    party_b_address: str | None
    contract_value: Decimal | None
    currency: str = "EUR"
    payment_terms: int | None            # days
    contract_type: str | None
    key_obligations: list[str] = []
    termination_terms: str | None
```

`ExtractionRecord` wraps either an `Invoice` or a `Contract` – exactly one is populated:

```python
class ExtractionRecord(BaseModel):
    doc_type: Literal["invoice", "contract"] = "invoice"   # v1.2+ (additive)
    invoice: Invoice | None = None
    contract: Contract | None = None
    # ... rest unchanged
```

### JSON record (on disk)

Each processed document → `processed/<doc_id>.json`:

```json
{
  "stage": "validated",
  "method": "digital",
  "doc_id": "a1b2c3d4e5f6a7b8",
  "source_path": "inbox/RAC-2024-0001.pdf",
  "extracted_at": "2025-03-15T10:30:00",
  "text": "...",
  "invoice": { ... },
  "llm": { "model": "qwen2.5:7b", "duration_ms": 15234 },
  "validation": { "confidence": 1.0, "warnings": [], "needs_review": false }
}
```

**doc_id = SHA-256(PDF)[:16]** – idempotency and deduplication.

---

## External dependencies

| System | Protocol | Purpose |
|---|---|---|
| **Ollama** | HTTP `POST /api/chat` | LLM inference (Qwen 2.5 7B) |
| **Tesseract** | Subprocess | OCR |
| **Poppler** (`pdftoppm`) | Subprocess | PDF → image |

All three are **local** and checked by `invoicebot doctor`.

---

## Key decisions (ADR)

| # | Decision | Rationale |
|---|---|---|
| 1 | **No SQLite** in v1 | Less complexity; JSON files suffice |
| 2 | **Idempotency** via SHA-256 | Prevents duplicate processing |
| 3 | **Fail-soft** pipeline | One error doesn't stop the batch |
| 4 | **Human-in-the-loop** | Review folder for suspicious documents |
| 5 | **`format="json"`** in Ollama | Forces structured output |
| 6 | **Fallback prompt** | Handles cases where the main prompt fails |
| 7 | **UTF-8 BOM** in CSV | Windows Excel compatibility |
| 8 | **Two sheets** in Excel | Normalized structure |
| 9 | **`pathlib`** everywhere | Windows/Unix compatibility |
| 10 | **Retry with temp 0.1** | Improves success rate on "stuck" LLM |
| 11 | **IMAP via imap-tools** (not raw imaplib) | Simpler API, handles MIME/attachments |
| 12 | **GSheets via service account** (not OAuth flow) | No browser interaction; best for CLI/headless use |
| 13 | **Shared `_common.py`** for Excel + GSheets | Guarantees identical column structure |
| 14 | **`TI` fictional country code** in simulator | Public-release safety; no collision with real IDs |
| 15 | **Single `ChatOllama` per batch** (A') | Cleaner code, explicit `keep_alive`; measured < 5 % throughput gain |
| 16 | **No parallel processing** (v1.1) | Ollama `OLLAMA_NUM_PARALLEL` benefits are hardware-dependent; deferred |
| 17 | **Contract layout – sequential, not 2-column** | pypdf interleaves columns causing LLM ambiguity; explicit labels (`Name:`, `VAT ID:`, `Address:`) enable reliable extraction |
| 18 | **Separate system prompts per doc_type** | v1.1 shared prompt ("invoice assistant") confused LLM on contracts |
| 19 | **`_render_prompt` supports both placeholders** | `{invoice_text}` and `{contract_text}` – avoids literal placeholder leaks |
| 20 | **Structured output via `format_schema` for contracts** | Ollama constrained decoding reduces fabrication |
| 21 | **Auto-detection – invoice tie-break** | Safer default (invoices are primary use case); Slovenian contracts need explicit `--doc-type` |
| 22 | **`aggregate_accuracy` unions field sets** | Mixed doc-type benchmark requires per-field averaging over records that contain the field |
| 23 | **CLI overrides recorded in audit JSON** | Reproducibility – know which model/prompt/temperature produced each record |
| 24 | **Cross-platform – `pathlib` + `platform.system()`** | Install hints vary per OS; `run.sh` mirrors `run.ps1` |
| 25 | **`receipt_number` is required** | Legally mandated on real receipts; not optional |
| 26 | **Receipt = single sheet/tab** | No line items – simpler output; exports only `Receipts` (no items sheet) |
| 27 | **`vat_rate` in CreditNote** | Needed for consistency with invoice; credit notes may have mixed rates per line |
| 28 | **Multi-class classifier – tie-break priority** | invoice > contract > quote > receipt > credit_note (most common first); all-zero → invoice |
| 29 | **Unified `extract_document()` interface** | Consolidates ~250 lines of duplicated code; keeps `extract_invoice` / `extract_contract` as thin wrappers for back-compat |
| 30 | **Config-driven exporters** | `_EXCEL_CONFIG`, `_CSV_CONFIG`, `_GSHEETS_CONFIG` dicts – adding a 6th doc type is a config entry, not new code |
| 31 | **Delivery Note – NO prices by design** | DN is a logistics document (what/when/how many), not a financial one; no `amount_net/vat/gross`, no line prices |
| 32 | **DNLine = description/quantity/unit only** | Consistent with §31 – prices belong on invoices/POs; DN items export has 6 columns only |
| 33 | **DN validator has no amount rules** | No `amount_sum`, no `line_sum`, no `vat_rate` check; only critical fields + lines non-empty + date order + VAT ID |
| 34 | **PO buyer/supplier roles reversed vs Quote** | PO is issued by the **buyer** to a supplier (quote is the reverse) – prompt clarifies roles; `buyer_name` ≠ `vendor_name` naming |
| 35 | **Pro-forma tie-break: invoice wins** | Pro-formas often contain the word "invoice" → ties with invoice → invoice wins (safer); pro-formas must have stronger pro-forma signals ("PRO-FORMA" header) |
| 36 | **8-type mixed cycle order** | invoice → contract → quote → receipt → credit_note → purchase_order → delivery_note → proforma_invoice (frequency order for business docs) |

---

## How to add a new document type (e.g. contracts in v1.1)

1. Add model `Contract` in `models/contract.py`
2. Add prompt `config/prompts/contract_v1.0.txt`
3. Extend `extract_invoice` to `extract_document(text, doc_type="contract")`
4. Add `validators/contract_validator.py` with its own rules
5. Extend `export_to_excel` with a new sheet `Contracts`
6. Add E2E test in `tests/test_contract_e2e.py`

**Nothing else needs to change in existing modules** – this is the power of the modular design.

---

## How to customize the prompt

1. Open `config/prompts/invoice_v1.0.txt`
2. Modify rules / add examples
3. Run benchmark to compare:

```powershell
invoicebot benchmark --count 10 --seed 42
```

4. If better, keep it; if worse, revert (use git).

Details in [examples/sample_prompts.md](../examples/sample_prompts.md).

---

## Where to look for what

| Need | Look at |
|---|---|
| Change configuration | `config/config.yaml`, `.env` |
| Change prompt | `config/prompts/invoice_v1.0.txt` |
| Add validator | `validators/invoice_validator.py` |
| Change Excel columns | `exporters/excel.py` (`HEADER_FIELDS`) |
| Change CSV columns | `exporters/csv.py` (`CSV_FIELDS`) |
| Add CLI command | `cli.py` (`@app.command()`) |
| Logs | `logs/smartdoc.log` |
