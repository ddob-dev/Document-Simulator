# Changelog

All notable changes to the SmartDoc project (package `invoicebot`).

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) · [SemVer](https://semver.org/).

---

## [1.0.0] – 2026-12-10

### 🎉 First stable release – MVP

Complete pipeline from PDF to Excel/CSV export, entirely local, no cloud.

#### Added

**M2.5 – PDF Simulator**
- 3 ReportLab invoice templates (A/B/C)
- Realistic Slovenian companies (Faker + custom lists)
- Validated SI VAT ID (mod 11) and IBAN (mod 97)
- Scanned variants (`--with-scans`) with rotation, blur, and noise
- Ground-truth JSON + `manifest.json` (seed, version, entries)
- Determinism via `--seed`

**M3 – Skeleton and infrastructure**
- Config via `pydantic-settings` (YAML + `.env` + env vars, with precedence)
- Rotating logging via loguru
- Pydantic models `Invoice`, `InvoiceLine`, `ExtractionRecord`
- Utilities (hashing, text_clean, files)
- CLI: `simulate`, `process` (stub), `export` (stub), `review` (stub), `stats`, `doctor`

**M4 – PDF reading**
- Digital extraction via `pypdf`
- Detection of `digital` vs `needs_ocr` (threshold from config)
- Text normalization
- Idempotency via SHA-256 (`doc_id`)

**M5 – OCR**
- Tesseract + pdf2image (Poppler) for scanned PDFs
- `slv+eng` languages, `--psm 6`, 300 DPI
- OCR metadata (dpi, lang, avg_confidence, per-page confidences)
- Automatic fallback in `process`; `--no-ocr` to disable
- `doctor` checks Tesseract, `slv` language, and Poppler

**M6 – LLM extraction**
- LangChain + Ollama (`ChatOllama` with `format="json"`)
- Qwen 2.5 7B model
- Prompt `invoice_v1.0.txt` + fallback `invoice_simple.txt`
- Retry (temp 0.0 → 0.1) + fallback prompt
- Strict validation via Pydantic `Invoice`
- Raw `raw_response` stored for audit
- `--no-llm` and `--limit N` (for quick testing)
- New CLI command `show <doc_id>`

**M7 – Validation and review**
- `validators/invoice_validator.py` with 6 rules:
  - Net + VAT = gross (±0.01)
  - Sum of lines = net (±0.01)
  - Due date ≥ issue date
  - VAT ID format
  - Standard VAT rate
  - Critical fields present
- Confidence score with penalties
- Automatic routing `processed/` vs `review/`
- `review list`, `show`, `approve`, `reject` (with audit)
- `--review-threshold` override

**M8 – Excel + CSV export**
- Excel with 2 sheets: `Invoices` (header) + `Line Items` (lines with `doc_id` FK)
- Frozen header, auto width, colored header
- Numeric format for amounts, date format for dates
- CSV with UTF-8 BOM, `;` delimiter (Slovenian Excel compatible)
- `lines_json` as JSON in a cell
- `--include-review`, `--out`, `--name`

**M9 – Benchmark**
- `utils/comparison.py` – field-by-field comparison against ground truth
- Tolerance for amounts (±0.01), normalization of `None`/`""`
- Line-level partial accuracy
- `invoicebot benchmark --count N --seed S --threshold T`
- Colored table with field-by-field accuracy
- Critical fields marked
- `--verbose`, `--limit`
- Results saved to `benchmark/results_*.json`
- E2E tests with 20 invoices (>90% critical fields)

**M10 – Documentation**
- Complete README, User Guide, Architecture, Troubleshooting
- CHANGELOG, LICENSE (MIT), .editorconfig
- Windows helper `run.ps1`

**i18n – English translation (Round 1–3)**
- All prompts, CLI messages, documentation, and code comments translated to English
- Slovenian proper nouns (company names, cities, legal forms, VAT/IBAN formats) kept as-is
- Tool still processes Slovenian invoices correctly – just speaks English

#### Known limitations

- **Invoices only** (contracts in v1.2)
- **Windows only** (v1.0); Linux/macOS in v1.2
- **Excel/CSV only** (no Google Sheets in v1.1)
- LLM **~10–30 s / document** on CPU
- Only **Slovenian and English** documents supported

#### Security

- All data stays **local** (Ollama + Tesseract + Poppler)
- No telemetry
- `.env` in `.gitignore`

### Performance

- **Feature A' – LLM instance reuse.** `extract_invoice()` now accepts an
  optional `llm=` parameter, and `process` / `benchmark` build a single
  `ChatOllama` instance per batch via `create_llm()`. `process` also performs
  an explicit warm-up (`warm_up_llm()`) so the model is loaded before the
  first document; this is shown in the summary as "LLM warm-up: N ms".

  _Measured impact (benchmark 5 invoices, seed 7, CPU-only):_
  - v1.0 baseline: ~91 s total
  - v1.1 with A': ~88 s total

  On typical hardware the change is < 5 % (Ollama keeps the model loaded
  for 5 min by default), so A' is primarily a **code-quality improvement**
  with predictable warm-up visibility, not a throughput gain.
  
---

## [Unreleased]
### Changed

- Simulator now uses a **fictional country code `TI`** for VAT IDs and IBANs
  instead of `SI`. Generated demo data cannot be mistaken for real Slovenian
  tax IDs or bank accounts. The check-digit algorithms (VAT mod-11,
  IBAN mod-97) are preserved, so all generated IDs remain internally
  consistent. Function names renamed: `generate_si_vat` → `generate_ti_vat`,
  `validate_si_vat` → `validate_ti_vat`, `generate_si_iban` → `generate_ti_iban`,
  `validate_si_iban` → `validate_ti_iban`. Payment reference prefix also
  changed from `SI00` to `TI00`.

### Planned for v1.1

- Parallel processing
- IMAP email import
- Google Sheets export

### Planned for v1.2

- Contracts support
- Linux/macOS support
- SQLite for state (optional)

### Planned for v2.0

- Web UI (FastAPI + React)
- Accounting software integrations
- Automated ledger entry
- Multi-language UI
