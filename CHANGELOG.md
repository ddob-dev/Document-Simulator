# Changelog

All notable changes to the SmartDoc project (package `invoicebot`).

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) · [SemVer](https://semver.org/).

---

## [1.1.0] – 2026-12-18

### Release: Automated & Connected

Fetch invoices directly from Gmail, export to Google Sheets, and cleaner LLM handling.

All v1.0 commands continue to work unchanged (100 % backwards compatible).

#### Added

**Feature B – IMAP email import (`invoicebot fetch`)**
- New command: `invoicebot fetch` with flags `--limit`, `--folder`, `--dry-run`, `--auto-process`, `--no-mark-read`, `--no-move`
- New package: `src/invoicebot/fetchers/imap_fetcher.py` using `imap-tools>=1.7`
- Downloads PDF attachments from an IMAP folder into `inbox/`
- Filters: `imap.filter_from` (sender list), `imap.filter_subject_contains` (subject keywords)
- Marks emails as read + moves them to `imap.processed_folder` (auto-created)
- **Idempotent** via SHA-256 of PDF content (matches pipeline `doc_id`)
- **Password never in config** – read from env var (`SMARTDOC_IMAP__PASSWORD`)
- **`--auto-process`** flag runs `process inbox` immediately after fetch
- 3-stage subject-filter fallback for compatibility across imap-tools versions:
  `OR(...)` → `|` operator → client-side filtering
- `doctor` extended: IMAP host/port, password presence, live connection, folder list

**Feature C – Google Sheets export (`invoicebot export --format gsheets`)**
- New module: `src/invoicebot/exporters/gsheets.py` using `gspread>=6.0` + `google-auth>=2.30`
- Two worksheets: `Invoices` (headers) and `Line Items` (line items, FK via `doc_id`)
- **Same column order as Excel** – enforced by shared `exporters/_common.py`
- Authentication: **service account JSON** (path in `config.yaml`), no OAuth browser flow
- `--gsheets-dry-run` – build rows, print summary, don't call API
- `--gsheets-append` – append to existing data (default: overwrite)
- Auto-creates missing worksheets, freezes first row
- `export --format` now accepts: `excel | csv | gsheets | both | all`
  - `both` = Excel + CSV (default, unchanged from v1.0)
  - `all` = Excel + CSV + GSheets
- `doctor` extended: credentials file, service account email, live connection, worksheet list

**Shared exporter infrastructure**
- New `src/invoicebot/exporters/_common.py` – row-building logic used by both Excel and GSheets
- Guarantees identical column structure between the two outputs

#### Changed

**Fictional country code `TI` for simulator data** (public-release safety)
- Simulator now generates **fictional** `TI` country code for VAT IDs and IBANs
  instead of `SI`. Generated demo data cannot be mistaken for real Slovenian
  documents. Check-digit algorithms are preserved (VAT mod-11, IBAN mod-97),
  so all generated IDs remain internally consistent.
- Function names renamed in `simulator/validators.py`:
  - `generate_si_vat` → `generate_ti_vat`
  - `validate_si_vat` → `validate_ti_vat`
  - `generate_si_iban` → `generate_ti_iban`
  - `validate_si_iban` → `validate_ti_iban`
- Payment reference prefix: `SI00` → `TI00`
- IBAN country numeric expansion: `281800` (SI) → `291800` (TI: T=29, I=18)
- Tests, prompts, and docs updated accordingly
- **Slovenian proper nouns remain unchanged** (city names, streets, `d.o.o.`, etc.)

**Default export filename**
- `racuni_<timestamp>.xlsx/.csv` → **`invoices_<timestamp>.xlsx/.csv`**
  (from the earlier English translation pass)

#### Performance (Feature A' – LLM instance reuse)

- `extract_invoice()` now accepts an optional `llm=` parameter
- `process` and `benchmark` build a single `ChatOllama` instance per batch
  via `create_llm()` (with explicit `keep_alive="30m"`)
- `process` performs an explicit `warm_up_llm()` before processing; visible
  in the summary as `LLM warm-up: N ms`

**Measured impact** (benchmark: 5 invoices, seed 7, CPU-only, Windows):

| Metric | v1.0 | v1.1 | Delta |
|---|---|---|---|
| avg ms/invoice | 3 576 | 3 534 | −1.2 % |
| total time | 17.9 s | 17.7 s | −0.2 s |

**Interpretation:** < 5 % improvement. Ollama keeps the model loaded for 5 min
by default, so there is no cold-start overhead to eliminate in typical batch
runs. **A' is shipped as a code-quality improvement** (cleaner API, explicit
`keep_alive`, visible warm-up), not as a measurable throughput optimization.

#### Dependencies

- `imap-tools>=1.7` (Feature B)
- `gspread>=6.0`, `google-auth>=2.30` (Feature C)

#### Security

- IMAP password: **env var only** (`SMARTDOC_IMAP__PASSWORD`), never in `config.yaml`
- Google service account JSON: `config/gsheets_service_account.json` in `.gitignore`
- Logs sanitized: no passwords, tokens, email addresses, or message contents
- Both features are **opt-in**: default config has `imap.user: ""` and `gsheets.spreadsheet_id: ""` – the tool stays 100 % local until enabled

#### Tests

- **155 fast tests passing** (3 slow E2E tests deselected when `-m "not slow"`)
- New test files: `test_imap_fetcher.py` (13 tests), `test_cli_fetch.py` (3 tests), `test_gsheets_exporter.py` (8 tests)
- 2 new CLI export tests: `test_export_format_gsheets_dry_run`, `test_export_format_all`

#### Documentation

- `docs/CHARTER_v1.1.md` – project charter
- `docs/ADD_v1.1.md` – architecture design document
- `docs/SETUP_GMAIL.md` – Gmail App Password + IMAP setup
- `docs/SETUP_GOOGLE_SHEETS.md` – Google Cloud project + service account setup
- Updated: `README.md`, `docs/USER_GUIDE.md`, `docs/ARCHITECTURE.md`, `docs/TROUBLESHOOTING.md`

#### Backwards compatibility

- All v1.0 CLI commands, flags, and config keys work unchanged
- All v1.0 JSON records are valid input for v1.1 (schema unchanged)
- `extract_invoice()` with no `llm=` parameter behaves as v1.0
- `invoicebot export` without `--format` behaves as v1.0 (Excel + CSV)
- `invoicebot export --format excel/csv` works unchanged

#### Known limitations

- **No parallel processing** – moved to backlog (Ollama parallelization increases RAM; CPU-only benefit questionable)
- IMAP tested against Gmail only; other providers should work via imap-tools but are not covered by CI
- GSheets export uses `USER_ENTERED` mode – formulas in values would be interpreted; the current schema contains no user-controlled formulas
- Contracts (new document type) not yet supported
---


## [1.0.0] – 2026-12-10

### First stable release – MVP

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
