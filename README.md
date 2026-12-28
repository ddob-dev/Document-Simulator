# Smart Document Simulator (invoicebot)

> **Local AI assistant for automated PDF invoice processing** – reads digital and scanned PDFs, extracts key data with a local LLM (Qwen 2.5), validates it, and exports to Excel/CSV.

[![Python](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Ollama](https://img.shields.io/badge/LLM-Qwen%202.5%207B-purple.svg)](https://ollama.com)

**All data stays local.** No cloud, no telemetry, no external calls.

---

## > Features (v1.4)

-  **PDF reading** – digital (pypdf) and scanned (Tesseract OCR, `slv+eng`)
-  **Eight document types** – invoices, contracts, quotes, receipts, credit notes, **purchase orders**, **delivery notes**, **pro-forma invoices** (auto-detected or explicit)
-  **LLM extraction** – Qwen 2.5 7B via Ollama, structured JSON with Pydantic schema per doc type
-  **Validation** – business rules per doc type, confidence score, automatic review routing
-  **Review workflow** – low-confidence documents go to `review/`, manual approve/reject (8-type aware)
-  **Export** – Excel (2 sheets per type, or 1 for receipts), CSV, **or Google Sheets** (live)
-  **IMAP fetch** – download PDF attachments from a Gmail/IMAP inbox into `inbox/` (idempotent, filterable)
-  **Benchmark** – field-by-field accuracy for any type, or 8-type mixed with classifier accuracy
-  **Simulator** – generate all 8 document types with fictional `TI` country code, plus ground-truth JSON
-  **Cross-platform** – Windows, Linux, macOS (with `run.ps1` / `run.sh`)
-  **CLI overrides** – `--model`, `--temperature`, `--prompt-version`, `--lang`
-  **Privacy** – everything local by default, no external calls; IMAP/GSheets are explicit opt-ins

> **Note:** Synthetic invoices use a **fictional** country code `TI` for
> tax IDs and IBANs, so generated demo data cannot be mistaken for real
> documents. Actual Slovenian PDF invoices are still supported for processing.

---

## > Quick start (Windows)

### 1. Prerequisites

| Tool | Purpose | Download |
|---|---|---|
| Python 3.11+ | Runtime | [python.org](https://www.python.org/downloads/) |
| Ollama (Windows) | LLM runtime | [ollama.com](https://ollama.com) |
| Tesseract OCR + `slv` language | OCR | [UB-Mannheim](https://github.com/UB-Mannheim/tesseract/wiki) |
| Poppler for Windows | PDF → image | [poppler-windows](https://github.com/oschwartz10612/poppler-windows/releases) |

**After installing Ollama**, run in a terminal:

```powershell
ollama pull qwen2.5:7b
```

**After installing Tesseract** – in the installer wizard **check "Slovenian"**.

**Poppler** – extract the archive to e.g. `C:\poppler\` and add `C:\poppler\Library\bin\` to `PATH`.

### 2. Install the project

```powershell
git clone <repo> smartdoc
cd smartdoc

python -m venv .venv
.\.venv\Scripts\Activate.ps1

pip install -e ".[dev]"
copy .env.example .env
```

### 3. Verify environment

```powershell
invoicebot doctor
```

All critical items must be green (`✓`):
- Python, packages, fonts
- Tesseract + `slv` language
- Poppler
- Ollama + `qwen2.5:7b`
- Prompt files

### 4. First run

```powershell
# Generate 10 synthetic invoices
invoicebot simulate --count 10 --seed 42

# Process them
invoicebot process simulated/pdf --limit 3

# Export to Excel/CSV
invoicebot export
```

Files appear in `output/invoices_<timestamp>.xlsx` and `.csv`.

---

## > Usage

### Simulator

```powershell
invoicebot simulate --count 50 --seed 42                            # invoices (default)
invoicebot simulate --count 20 --seed 7 --with-scans                # + OCR test
invoicebot simulate --count 10 --template B                         # single layout
invoicebot simulate --count 10 --doc-type contract                  # contracts only
invoicebot simulate --count 10 --doc-type quote                     # quotes only
invoicebot simulate --count 10 --doc-type receipt                   # receipts only
invoicebot simulate --count 10 --doc-type credit_note               # credit notes only
invoicebot simulate --count 10 --doc-type purchase_order            # purchase orders only
invoicebot simulate --count 10 --doc-type delivery_note             # delivery notes only
invoicebot simulate --count 10 --doc-type proforma_invoice          # pro-forma invoices only
invoicebot simulate --count 40 --doc-type mixed --seed 42           # 8-type cycle (inv→con→qte→rcp→crn→po→dn→pf)
```

### Processing

```powershell
# Basic – all PDFs in folder (auto-detect document type)
invoicebot process inbox

# Explicit document type (skip auto-detection)
invoicebot process inbox --doc-type invoice
invoicebot process inbox --doc-type contract
invoicebot process inbox --doc-type quote
invoicebot process inbox --doc-type receipt
invoicebot process inbox --doc-type credit_note
invoicebot process inbox --doc-type purchase_order
invoicebot process inbox --doc-type delivery_note
invoicebot process inbox --doc-type proforma_invoice

# Only first 5 (fast testing)
invoicebot process inbox --limit 5

# Without LLM (text only – for debugging)
invoicebot process inbox --no-llm

# Without OCR fallback
invoicebot process inbox --no-ocr

# Reprocess already-processed files too
invoicebot process inbox --force

# Only show what would be processed
invoicebot process inbox --dry-run

# CLI overrides (v1.2)
invoicebot process inbox --model llama3.1:8b --limit 2
invoicebot process inbox --temperature 0.3
invoicebot process inbox --prompt-version v2.0
```

### Fetch from IMAP (v1.1)

```powershell
# 1. Configure Gmail App Password (see docs/SETUP_GMAIL.md)
#    Add to .env: SMARTDOC_IMAP__PASSWORD=xxxxxxxxxxxxxxxx

# 2. Verify
invoicebot doctor | Select-String "IMAP"

# 3. Dry run – list emails that would be fetched
invoicebot fetch --limit 5 --dry-run

# 4. Fetch + process in one step
invoicebot fetch --limit 5 --auto-process
```

### Export to Google Sheets (v1.1)

```powershell
# 1. Configure service account (see docs/SETUP_GOOGLE_SHEETS.md)
#    Add spreadsheet_id to config.yaml

# 2. Dry run – prepare rows, don't send
invoicebot export --format gsheets --gsheets-dry-run

# 3. Live export (overwrites worksheets)
invoicebot export --format gsheets

# 4. All formats at once
invoicebot export --format all
```

### Review

```powershell
invoicebot review list                    # documents in review/
invoicebot review show <doc_id>           # details
invoicebot review approve <doc_id>        # move to processed/
invoicebot review reject <doc_id> -r "bad OCR"
```

### Export

```powershell
invoicebot export                                  # Excel + CSV (invoices only)
invoicebot export --format excel                   # Excel only
invoicebot export --format csv                     # CSV only
invoicebot export --format gsheets                 # Google Sheets
invoicebot export --format all                     # Excel + CSV + GSheets
invoicebot export --doc-type contract              # contracts only
invoicebot export --doc-type quote                 # quotes only
invoicebot export --doc-type receipt               # receipts only
invoicebot export --doc-type credit_note           # credit notes only
invoicebot export --doc-type purchase_order        # purchase orders only
invoicebot export --doc-type delivery_note         # delivery notes only
invoicebot export --doc-type proforma_invoice      # pro-forma invoices only
invoicebot export --doc-type all                   # all 8 types (separate files per type)
invoicebot export --include-review                 # + review/ documents
invoicebot export --name my_export --out C:\temp   # custom name/path
```

### Benchmark

```powershell
# Quick smoke test (5 invoices, ~2 min on CPU)
invoicebot benchmark --count 5 --seed 7 --threshold 0.75 --verbose

# Full test (20 invoices, ~5–10 min)
invoicebot benchmark --count 20 --seed 42 --threshold 0.90
```

### Statistics and diagnostics

```powershell
invoicebot stats
invoicebot doctor
invoicebot show <doc_id>
```

---

## > Folder structure

```
smartdoc/
├── inbox/                ← incoming PDFs
├── processed/            ← successfully processed (JSON files)
├── review/               ← low confidence (JSON files + PDF files)
├── rejected/             ← errors (JSON files)
├── output/               ← Excel/CSV exports
├── logs/                 ← log files
├── simulated/            ← simulator output (pdf and pdf_scanned + ground truth JSON files) 
├── config/
│   ├── config.yaml
│   ├── prompts/          ← LLM prompts
│   └── fonts/            ← TTF fonts (DejaVuSans)
├── src/invoicebot/
│   ├── cli.py
│   ├── config.py
│   ├── logging.py
│   ├── fetchers/         ← v1.1: IMAP email fetch
│   │   ├── __init__.py
│   │   └── imap_fetcher.py
│   ├── extractors/
│   ├── validators/
│   ├── exporters/
│   │   ├── _common.py    ← v1.1: shared row logic
│   │   ├── excel.py
│   │   ├── csv.py
│   │   └── gsheets.py    ← v1.1: Google Sheets
│   ├── simulator/
│   └── utils/
```

Each processed document gets a **JSON record** in `processed/` or `review/`:

```json
{
  "stage": "validated",
  "method": "digital",
  "doc_id": "a1b2c3d4e5f6a7b8",
  "source_path": "inbox/RAC-2024-0001.pdf",
  "extracted_at": "2025-03-15T10:30:00",
  "text": "...",
  "invoice": { "invoice_number": "RAC-2024-0001", ... },
  "llm": { "model": "qwen2.5:7b", "duration_ms": 15234, ... },
  "validation": { "confidence": 1.0, "needs_review": false, ... }
}
```

---

## > Configuration

All settings in `config/config.yaml`; override via **environment variables** in `.env`:

```dotenv
# .env (copied from .env.example)
SMARTDOC_OLLAMA__MODEL=qwen2.5:7b
SMARTDOC_OCR__TESSERACT_CMD=C:/Program Files/Tesseract-OCR/tesseract.exe
SMARTDOC_LOGGING__LEVEL=INFO
```

Format: `SMARTDOC_<SECTION>__<FIELD>` (double underscore for nesting).

**Precedence (highest → lowest):**
1. Constructor arguments
2. Env variables (`SMARTDOC_*`)
3. `.env` file
4. `config/config.yaml`
5. Defaults in code

```markdown
### IMAP and Google Sheets (v1.1, optional)

```yaml
# config/config.yaml – IMAP (see docs/SETUP_GMAIL.md)
imap:
  host: "imap.gmail.com"
  port: 993
  user: "your.email@gmail.com"
  password_env: "SMARTDOC_IMAP__PASSWORD"
  folder: "INBOX"
  processed_folder: "Processed"
  filter_from: []
  filter_subject_contains: ["invoice", "račun", "rechnung"]
  mark_as_read: true

# config/config.yaml – Google Sheets (see docs/SETUP_GOOGLE_SHEETS.md)
gsheets:
  credentials_path: "config/gsheets_service_account.json"
  spreadsheet_id: ""
  worksheet_invoices: "Invoices"
  worksheet_lines: "Line Items"
```

```dotenv
# .env
SMARTDOC_IMAP__PASSWORD=your-app-password
```

---

## > Tests

```powershell
# Fast tests (no Ollama, ~10s)
pytest -m "not slow"

# Only E2E (slow, requires Ollama, ~5–10 min)
pytest -m slow

# All
pytest
```

Tests cover:
- Simulator (PDF + ground-truth consistency)
- PDF reading (digital)
- OCR (scanned, skipif no Tesseract)
- LLM (mock + real)
- Validation (all rules)
- Export (structure, BOM, formats)
- Review workflow
- E2E benchmark (20 invoices, >90% critical fields)

---

## > Troubleshooting

See [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

**Most common:**

| Error | Solution |
|---|---|
| `Ollama not reachable` | Run `ollama serve` in another terminal |
| `Model not found` | `ollama pull qwen2.5:7b` |
| `Poppler not found` | Add `poppler/Library/bin` to `PATH`, reopen PowerShell |
| `Tesseract lang slv missing` | Reinstall Tesseract, check "Slovenian" |
| `No TTF font with č š ž` | Download `DejaVuSans.ttf` to `config/fonts/` |
| `LLM JSON validation failed` | Check `config/prompts/invoice_v1.0.txt`; increase `num_ctx` |

---

## > Documentation

- [User Guide](docs/USER_GUIDE.md) – step-by-step for accountants
- [Architecture](docs/ARCHITECTURE.md) – technical overview
- [Troubleshooting](docs/TROUBLESHOOTING.md) – common issues
- [CHANGELOG](CHANGELOG.md) – versions
- [Prompts](examples/sample_prompts.md) – how to customize the LLM
- [Gmail setup](docs/SETUP_GMAIL.md) – IMAP App Password
- [Google Sheets setup](docs/SETUP_GOOGLE_SHEETS.md) – service account
- [v1.1 Charter](docs/CHARTER_v1.1.md) – scope and decisions
- [v1.1 Architecture](docs/ADD_v1.1.md) – technical design

---

## > Tech stack

| Layer | Technology |
|---|---|
| Language | Python 3.11+ |
| CLI | Typer + Rich |
| Config | pydantic-settings + YAML |
| PDF reading | pypdf |
| OCR | Tesseract + pdf2image + pytesseract |
| LLM | LangChain + Ollama (Qwen 2.5 7B) |
| Models | Pydantic v2 |
| Excel | openpyxl |
| CSV | stdlib csv (UTF-8 BOM) |
| Logging | loguru |
| Tests | pytest + pytest-mock |
| Simulator | ReportLab + Faker |

---

## > Privacy and security

- **All data stays local** – Ollama runs on `localhost`
- **No telemetry** – `LANGCHAIN_TRACING_V2=false`
- **Logs** do not contain full invoice text
- **`.env`** not in git (in `.gitignore`)
- **Sensitive folders** (`inbox/`, `processed/`, `review/`, `rejected/`, `output/`, `logs/`, `simulated/`) in `.gitignore`

---

## > Performance

On an average laptop (CPU only, no GPU):

| Step | Time |
|---|---|
| Digital PDF extraction | 50–200 ms |
| OCR (1 page, 300 DPI) | 2–5 s |
| LLM (Qwen 2.5 7B, CPU) | 10–30 s |
| **Total per document** | **~15–40 s** |

For 50 PDFs: **~10–20 min** (CPU) or **~1–2 min** (GPU).

---

## > Roadmap

### v1.0 (MVP)
- Simulator, PDF reading, OCR, LLM extraction
- Validation, review workflow
- Excel + CSV export
- Benchmark

### v1.1 – "Automated & Connected"
- IMAP email import (`invoicebot fetch`) – Gmail ready
- Google Sheets export (`invoicebot export --format gsheets`)
- Fictional `TI` country code for simulator data (public-release safety)
- LLM instance reuse + warm-up (code quality)
- Full English translation

###  v1.2 – "Invoices and Contracts"
- **Contracts support** – new document type, prompts, validator, exporters
- **Auto-detection** – classifier distinguishes invoice vs contract
- **Cross-platform** – Linux/macOS support (`run.sh`, platform-aware hints)
- **CLI overrides** – `--model`, `--temperature`, `--prompt-version`, `--lang`
- Contract benchmark: **100 %** on critical fields
- Invoice benchmark: **94.4 %**
- Mixed benchmark: **~98 %**

###  v1.3 – "Complete Document Set"
- **5 document types** – invoice, contract, quote, receipt, credit note
- **Multi-class auto-detection** – 5 types with tie-break priority
- **Unified extraction** – single `extract_document()` interface
- **Config-driven exporters** – Excel, CSV, GSheets for all 5 types
- **Benchmark for all 5 types** – per-type and 5-type mixed

###  v1.4 (current) – "Business Document Flow"
- **8 document types** – adds **purchase orders**, **delivery notes**, **pro-forma invoices**
- **8-type multi-class auto-detection**
- **Delivery notes** – logistics-only, no prices by design
- **Purchase orders** – buyer/supplier roles reversed vs. quotes
- **Pro-forma invoices** – pre-invoice payment requests
- **Config-driven exporters** – Excel, CSV, GSheets for all 8 types
- **Benchmark for all 8 types** – per-type and 8-type mixed

###  v1.5 (planned)
- **Custom document types** – YAML-defined user types (meta-feature)

###  v2.0 (planned)
- Web UI (FastAPI + React)
- Accounting software integrations
- Multi-language OCR (German, Italian)
- Parallel processing (revisit)

### Backlog
- Parallel processing – Ollama `OLLAMA_NUM_PARALLEL` benefits are hardware-dependent; moved out of v1.1

---

## > License

[MIT](LICENSE) © 2026 ddob-dev

---

## > Acknowledgments

- [Ollama](https://ollama.com) – local LLM runtime
- [Qwen](https://qwenlm.github.io/) – open LLM model
- [LangChain](https://www.langchain.com/) – LLM orchestration
- [Tesseract](https://github.com/tesseract-ocr/tesseract) – OCR engine
- [ReportLab](https://www.reportlab.com/) – PDF generation
