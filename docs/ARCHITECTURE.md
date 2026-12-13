# Architecture – Smart Document Simulator v1.0

Technical overview. For the full architecture, see [SMARTDOC-ADD-001] (internal document).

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
│   └── record.py           # ExtractionRecord (audit)
├── extractors/
│   ├── pdf_text.py         # pypdf
│   ├── ocr.py              # Tesseract + Poppler
│   └── llm_extractor.py    # LangChain + Ollama
├── validators/
│   └── invoice_validator.py # 6 rules + confidence
├── exporters/
│   ├── excel.py            # 2 sheets
│   └── csv.py              # UTF-8 BOM, ';'
├── simulator/
│   ├── generator.py        # orchestrator
│   ├── data.py             # Faker + custom lists
│   ├── templates.py        # 3 ReportLab layouts
│   ├── scanner.py          # PDF degradation
│   ├── validators.py       # Fictional TI VAT (mod 11) & IBAN (mod 97)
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
