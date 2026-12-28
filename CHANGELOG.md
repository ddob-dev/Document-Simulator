# Changelog

All notable changes to the SmartDoc project (package `invoicebot`).

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) · [SemVer](https://semver.org/).

---

## [1.4.0] – 2025-12-28

### Release: Business Document Flow

Three new standard document types (purchase order, delivery note, pro-forma invoice), 8-type multi-class auto-detection, extended exporters, comparison, and benchmarks.

All v1.3 commands continue to work unchanged (100 % backwards compatible).

#### Added

**Feature A – Purchase Orders (new document type)**
- New model: `PurchaseOrder` (17 fields) + `POLine`
  - Roles: `buyer_name` (issuer) vs `supplier_name` (receiver) – reversed compared to Quote
- New prompt: `config/prompts/purchase_order_v1.0.txt` + `purchase_order_simple.txt`
- New validator: `validators/purchase_order_validator.py` – 9 rules
  - Critical: `po_number`, `po_date`, `supplier_name`, `buyer_name`, `amount_gross`
  - Warnings: amount sums, line sums, `delivery_date >= po_date`, VAT ID (supplier + buyer), VAT rate
- New simulator: `simulator/purchase_order_templates.py` (orange banner `#d35400`)
  - `invoicebot simulate --doc-type purchase_order`
  - Prefix `PO-YYYY-NNNN`
  - Sequential Buyer/Supplier blocks with labels (`Buyer (issuer of PO):` / `Supplier (receives PO):`)
- Exporters: Excel sheets `Purchase Orders` + `PO Items`; CSV with `lines_json`; GSheets tabs

**Feature B – Delivery Notes (new document type – logistics, NO PRICES)**
- New model: `DeliveryNote` (12 fields – **no amount fields**) + `DNLine`
  - `DNLine` has ONLY `description`, `quantity`, `unit` – no `unit_price`, no `total`
  - Design decision: delivery notes are logistics documents; prices live on invoices
- New prompt: `config/prompts/delivery_note_v1.0.txt` + `delivery_note_simple.txt`
  - Explicit warning: `⚠ NO PRICES – do not include prices, amounts, or totals in lines`
- New validator: `validators/delivery_note_validator.py` – 5 rules + no amount rules
  - Critical: `dn_number`, `dn_date`, `vendor_name`, `customer_name`
  - Warnings: `lines` non-empty, `delivery_date >= dn_date`, VAT ID (vendor + customer)
  - **NO** amount checks (DN has no amounts)
- New simulator: `simulator/delivery_note_templates.py` (teal banner `#16a085`)
  - `invoicebot simulate --doc-type delivery_note`
  - Prefix `DN-YYYY-NNNN`
  - Items table: `Description | Quantity | Unit` (no price columns)
  - Notes field (`Handle with care` etc.)
- Exporters: Excel sheets `Delivery Notes` + `DN Items` (**6 columns only**); CSV with `lines_json` (no prices); GSheets tabs

**Feature C – Pro-forma Invoices (new document type)**
- New model: `ProformaInvoice` (20 fields) + `PFLine`
  - Pre-invoice payment request with `valid_until`, `payment_purpose`, `vendor_iban`
- New prompt: `config/prompts/proforma_invoice_v1.0.txt` + `proforma_invoice_simple.txt`
- New validator: `validators/proforma_invoice_validator.py` – 9 rules (mirror of invoice + `valid_until`)
  - Critical: `proforma_number`, `proforma_date`, `vendor_name`, `customer_name`, `amount_gross`
  - Warnings: amount sums, line sums, `valid_until >= proforma_date`, VAT ID, VAT rate
- New simulator: `simulator/proforma_invoice_templates.py` (amber banner `#f39c12` – distinct from regular INVOICE blue)
  - `invoicebot simulate --doc-type proforma_invoice`
  - Prefix `PF-YYYY-NNNN`
- Exporters: Excel sheets `Pro-forma Invoices` + `PF Items`; CSV with `lines_json`; GSheets tabs

**Feature D – Multi-class auto-detection (8 types)**
- Extended `extractors/doc_classifier.py`:
  - 8 signal pattern sets (invoice, contract, quote, receipt, credit_note, purchase_order, delivery_note, proforma_invoice)
  - `classify_document()` returns 8-key dict `{..._signals}`
  - Tie-break priority: invoice > contract > quote > receipt > credit_note > purchase_order > delivery_note > proforma_invoice
  - All-zero default: invoice (safe)
- Records include `doc_type_signals` with all 8 counts

**Feature E – Unified extraction extension**
- `extractors/llm_extractor.py`:
  - 3 new `_SYSTEM_PROMPT_*` (PO, DN, PF)
  - `_MODEL_BY_TYPE`, `_SYSTEM_PROMPT_BY_TYPE`, `_NUMBER_FIELD_BY_TYPE` extended to 8 entries
  - `DocType` Literal extended to 8 values
  - `_render_prompt` supports 3 new placeholders (`{purchase_order_text}`, `{delivery_note_text}`, `{proforma_invoice_text}`)
- `ExtractionRecord` – 3 new optional fields + `DocType` Literal (8 values)
- Fully backwards-compatible: v1.1/v1.2/v1.3 records load with `None` defaults

**Feature F – Exporters + comparison + benchmark for 8 types**
- `exporters/_common.py`:
  - 3 new field sets: `PURCHASE_ORDER_HEADER_FIELDS` (25 cols), `DELIVERY_NOTE_HEADER_FIELDS` (20 cols – no amounts), `PROFORMA_INVOICE_HEADER_FIELDS` (27 cols)
  - 3 new item sets: `PURCHASE_ORDER_ITEM_FIELDS` (7), `DELIVERY_NOTE_ITEM_FIELDS` (**6 – no prices**), `PROFORMA_INVOICE_ITEM_FIELDS` (7)
  - 6 new builder functions
- `exporters/excel.py` – `_EXCEL_CONFIG` extended to 8 entries
  - DN: `amount_fields: ()` (no numeric amount formatting)
  - DN items: only `quantity` formatted (no `unit_price`/`total`)
- `exporters/csv.py` – `_CSV_CONFIG` extended to 8 entries + 3 new row builders
  - DN CSV: no `amount_gross`, `lines_json` without prices
- `exporters/gsheets.py` – `_GSHEETS_CONFIG` extended to 8 entries
- `utils/comparison.py`:
  - `compare_purchase_order()`, `compare_delivery_note()`, `compare_proforma_invoice()`
  - `PO_CRITICAL_FIELDS`, `DN_CRITICAL_FIELDS`, `PF_CRITICAL_FIELDS`
  - `purchase_order_critical_accuracy()`, `delivery_note_critical_accuracy()`, `proforma_invoice_critical_accuracy()`
  - **DN comparator**: uses `line_description`, `line_quantity`, `line_unit` (NO `line_total`)
  - **DN comparator**: no `amount_*` fields (verified by test)
- `cli.py benchmark`:
  - `--doc-type {..., purchase_order, delivery_note, proforma_invoice, mixed}`
  - Mixed = 8-type cycle (invoice → contract → quote → receipt → credit_note → purchase_order → delivery_note → proforma_invoice)
  - `_COMPARE_FN_BY_TYPE`, `_CRITICAL_FN_BY_TYPE`, `_CRITICAL_SET_BY_TYPE`, `_PREFIX_TO_DOCTYPE` – 8 entries each
- `cli.py export`:
  - `--doc-type {..., purchase_order, delivery_note, proforma_invoice, all}`
  - `--doc-type all` → 8 files per format (only types with records)
- `cli.py process`:
  - `--doc-type {auto, invoice, contract, quote, receipt, credit_note, purchase_order, delivery_note, proforma_invoice}`
  - Payload includes all 8 keys (one populated, rest `null`)
  - `_ALL_DOC_TYPES`, `_VALIDATE_BY_TYPE`, `_NUMBER_FIELD_BY_TYPE`, `_NUMBER_AMOUNT_FIELDS_BY_TYPE`, `_DOC_TYPE_LABELS`, `_FILE_PREFIX_BY_TYPE` – 8 entries each
  - `_NUMBER_AMOUNT_FIELDS_BY_TYPE["delivery_note"] = ("dn_number", None)` – DN has no amount
- `cli.py show`:
  - 3 new helpers: `_show_purchase_order()`, `_show_delivery_note()`, `_show_proforma_invoice()`
  - `payload_map` extended to 8
- `cli.py review list`:
  - 8-type display (DN shows `–` for amount)
- `cli.py simulate`:
  - `--doc-type` accepts all 8 + `mixed`
  - 8-type mixed cycle
- `config.py` + `config.yaml`:
  - 6 new GSheets worksheet names (`worksheet_purchase_orders`, `worksheet_purchase_order_items`, `worksheet_delivery_notes`, `worksheet_delivery_note_items`, `worksheet_proforma_invoices`, `worksheet_proforma_invoice_items`)

#### Changed

**`simulator/generator.py`** – 8-type support
- 3 new builders: `_build_purchase_order_data`, `_build_delivery_note_data`, `_build_proforma_invoice_data`
- New prefixes: `PO-`, `DN-`, `PF-`
- `_DOC_TYPE_CYCLE` extended from 5 to 8 types
- **Breaking change to `mixed` semantics:** mixed mode now cycles through all 8 types (was: 5 types in v1.3)
  - Impact: existing tests with `mixed` and count=10 updated to count=16 (or other multiples of 8)
- Refactored `_build_lines()` and `_compute_totals()` helper functions (DRY)

**`simulator/data.py`** – new pools
- `_PO_TERMS_POOL` + `random_po_terms()` (Net 30, FOB destination, etc.)
- `_DN_UNITS_POOL` + `random_dn_unit()` (pcs, kg, box, pallet, liter, meter, pack)
- `_DN_NOTES_POOL` + `random_dn_notes()` (Handle with care, Deliver to loading dock B, etc.)

**`extractors/doc_classifier.py`** – multi-class
- Extended from 5 to 8 signal sets
- `_TIE_BREAK_ORDER` extended to 8 types
- Breaking change: `signals` dict now has **8 keys** (was 5)
  - Impact: existing tests updated (individual key checks still work)

**`models/record.py`** – `ExtractionRecord` extended
- `doc_type` Literal extended to 8 values
- 3 new optional fields: `purchase_order`, `delivery_note`, `proforma_invoice` (all `| None = None`)
- Backwards compatible with v1.1/v1.2/v1.3 records

**`validators/__init__.py`** – exports updated
- Now exports 8 validators + shared `ValidationResult`

#### Fixed

- **`cli.py simulate` validation** – extended from 5 types to 8 (was blocking PO/DN/PF in simulate)
- **`test_extract_document.py` `prompt_files` fixture** – was creating only 5 prompts, now creates all 8
- **`test_cli_process_8types.py` hardcoded DN unit** – replaced with ground-truth comparison (generator produces random units)

#### Tests

- **~725 fast tests** (was ~523 in v1.3, +202 new)
- New test files:
  - `test_purchase_order_model.py` (~8)
  - `test_delivery_note_model.py` (~11)
  - `test_proforma_invoice_model.py` (~8)
  - `test_purchase_order_validator.py` (~20)
  - `test_delivery_note_validator.py` (~17)
  - `test_proforma_invoice_validator.py` (~20)
  - `test_purchase_order_simulator.py` (~4)
  - `test_delivery_note_simulator.py` (~4)
  - `test_proforma_invoice_simulator.py` (~4)
  - `test_doc_classifier_8types.py` (~17)
  - `test_cli_process_8types.py` (~11)
  - `test_cli_export_8types.py` (~6)
  - `test_cli_benchmark_8types.py` (~4)
- Extended: `test_models.py` (+4), `test_prompts.py` (+30), `test_exporters.py` (+10), `test_comparison.py` (+19), `test_cli_simulate_all.py` (+3)
- Updated: `test_doc_classifier.py` (2), `test_doc_classifier_multiclass.py` (1), `test_contract_simulator.py` (1), `test_cli_simulate_all.py` (2)

#### Documentation

- `docs/CHARTER_v1.4.md`
- `docs/ADD_v1.4.md`
- Updated: `README.md`, `docs/USER_GUIDE.md`, `docs/ARCHITECTURE.md`, `docs/TROUBLESHOOTING.md`

#### Backwards compatibility

- All v1.3 commands, flags, config keys work unchanged
- All v1.3 JSON records load correctly (`doc_type` defaults to `"invoice"`, new fields default to `None`)
- `extract_invoice()`, `extract_contract()` etc. signatures + return types unchanged
- `_render_prompt(template, text)` with 2 args works for all templates (all 8 placeholders supported)
- `invoicebot export` without `--doc-type` still exports invoices only
- `invoicebot simulate` without `--doc-type` still generates invoices only
- `invoicebot process` without `--doc-type` auto-detects (invoice tie-break)
- **One behavioural change:** `simulate --doc-type mixed` now produces 8-type cycle (was 5-type)

#### Known limitations

- **Multi-class classifier uses English keyword signals only** – Slovenian-language POs/DNs/PFs may need explicit `--doc-type`
- **Delivery Note has NO prices** by design – if you need amounts from a DN, reference the invoice/PO separately
- **Pro-forma vs invoice tie-break** – pro-formas must have explicit "pro-forma" wording; tie goes to invoice (safer)
- **`credit_date >= original_invoice_date` rule** (ADD v1.2 §5.3) still not implemented (deferred to v2.0)
- **Custom document types** (YAML-defined) – **deferred to v1.5**
- **No parallel processing** – still single-threaded

---

## [1.3.0] – 2025-12-22

### Release: Complete Document Set

Three new document types (quote, receipt, credit note), multi-class auto-detection, unified extraction interface.

All v1.2 commands continue to work unchanged (100 % backwards compatible).

#### Added

**Feature A – Quotes (new document type)**
- New model: `Quote` (16 fields) + `QuoteLine`
- New prompt: `config/prompts/quote_v1.0.txt` + `quote_simple.txt` (fallback)
- New validator: `validators/quote_validator.py` – 9 rules
  - Critical: `quote_number`, `quote_date`, `vendor_name`, `customer_name`, `amount_gross`
  - Warnings: amount sums, line sums, `valid_until` ordering, VAT ID format, VAT rate
- New simulator: `simulator/quote_templates.py` (ReportLab layout)
  - `invoicebot simulate --doc-type quote`
  - Prefix `QTE-YYYY-NNNN`
- Exporters: Excel sheets `Quotes` + `Quote Items`; CSV with `lines_json`; GSheets tabs `Quotes` + `Quote Items`

**Feature B – Receipts (new document type)**
- New model: `Receipt` (9 fields – **no line items**)
  - `receipt_number` is **REQUIRED** (legally mandated)
- New prompt: `config/prompts/receipt_v1.0.txt` + `receipt_simple.txt`
- New validator: `validators/receipt_validator.py` – 5 critical + VAT ID + payment method info
- New simulator: `simulator/receipt_templates.py`
  - Single-column layout (no line items)
  - Prefix `RCP-YYYY-NNNN`
  - Payer is person name (Faker), payee is company
- Exporters: **single sheet** `Receipts` in Excel; **single tab** in GSheets (no items sheet)

**Feature C – Credit Notes (new document type)**
- New model: `CreditNote` (16 fields) + `CreditLine`
  - Includes `vat_rate`, `original_invoice_number`, `reason`
- New prompt: `config/prompts/credit_note_v1.0.txt` + `credit_note_simple.txt`
- New validator: `validators/credit_note_validator.py` – 9 rules
- New simulator: `simulator/credit_note_templates.py` (purple banner to distinguish)
  - Prefix `CRN-YYYY-NNNN`
- Exporters: Excel sheets `Credit Notes` + `Credit Note Items`; CSV with `lines_json`; GSheets tabs `Credit Notes` + `Credit Note Items`

**Feature D – Multi-class auto-detection (5 types)**
- Extended `extractors/doc_classifier.py`:
  - 5 signal pattern sets (invoice, contract, quote, receipt, credit_note)
  - `classify_document()` returns 5-key dict `{invoice_signals, contract_signals, quote_signals, receipt_signals, credit_note_signals}`
  - Tie-break priority: invoice > contract > quote > receipt > credit_note
  - All-zero default: invoice (safe)
- Records include `doc_type_signals` with all 5 counts (for debugging)

**Feature E – Unified extraction interface**
- New function: `extract_document(text, doc_type, ...)` – single generic extractor for all 5 types
- New dataclass: `DocumentResult` (replaces `LLMResult` / `ContractResult` internally)
- `_MODEL_BY_TYPE`, `_SYSTEM_PROMPT_BY_TYPE`, `_NUMBER_FIELD_BY_TYPE` registries
- Prompt path resolution: default `config/prompts/{doc_type}_v1.0.txt` (or `_simple.txt`)
- `extract_invoice()` and `extract_contract()` kept as **thin wrappers** – signatures + return types unchanged (backwards compat)
- ~250 lines of duplicated code consolidated into one function

**Feature F – Exporters + benchmark for all 5 types**
- `exporters/_common.py`: 5 new field sets
  - `QUOTE_HEADER_FIELDS` / `QUOTE_ITEM_FIELDS` (24 + 7 columns)
  - `RECEIPT_HEADER_FIELDS` (17 columns – no items)
  - `CREDIT_NOTE_HEADER_FIELDS` / `CREDIT_NOTE_ITEM_FIELDS` (24 + 7 columns)
- `exporters/excel.py`: **config-driven** via `_EXCEL_CONFIG` dict (5 entries)
  - Receipt → single sheet; others → 2 sheets
- `exporters/csv.py`: **config-driven** via `_CSV_CONFIG` dict (5 entries)
  - `lines_json` for quote/credit_note; no lines for receipt
- `exporters/gsheets.py`: **config-driven** via `_GSHEETS_CONFIG` dict (5 entries)
  - Receipt → single tab; others → 2 tabs
- `utils/comparison.py`:
  - `compare_quote()`, `compare_receipt()`, `compare_credit_note()`
  - `QUOTE_CRITICAL_FIELDS`, `RECEIPT_CRITICAL_FIELDS`, `CREDIT_NOTE_CRITICAL_FIELDS`
  - `quote_critical_accuracy()`, `receipt_critical_accuracy()`, `credit_note_critical_accuracy()`
- `cli.py benchmark`:
  - `--doc-type {invoice, contract, quote, receipt, credit_note, mixed}`
  - Mixed = 5-type cycle (invoice → contract → quote → receipt → credit_note)
  - Reports classifier accuracy in mixed mode
  - Per-record `doc_type` in verbose output
- `cli.py export`:
  - `--doc-type {invoice, contract, quote, receipt, credit_note, all}`
  - `--doc-type all` → 5 files per format (only types with records)
  - File naming: `quotes_<ts>.xlsx`, `receipts_<ts>.xlsx`, `credit_notes_<ts>.xlsx`
- `cli.py process`:
  - `--doc-type {auto, invoice, contract, quote, receipt, credit_note}`
  - Uses unified `extract_document()` for all 5 types
  - Payload includes all 5 keys (one populated, rest `null`)
  - `--prompt-version` validation for all 5 types
- `cli.py show`:
  - New helpers: `_show_quote()`, `_show_receipt()`, `_show_credit_note()`
  - Auto-fallback to populated payload if `doc_type` mismatches
- `cli.py review list`:
  - 5-type display (per-type number + party + amount)
  - Fixed `no_wrap` on `Doc ID` column to prevent truncation
- `cli.py simulate`:
  - `--doc-type {invoice, contract, quote, receipt, credit_note, mixed}`
  - Mixed = 5-type cycle
- `config.py` + `config.yaml`:
  - 5 new GSheets worksheet names (`worksheet_quotes`, `worksheet_quote_items`, `worksheet_receipts`, `worksheet_credit_notes`, `worksheet_credit_note_items`)

#### Changed

**`simulator/generator.py`** – 5-type support
- New builders: `_build_quote_data`, `_build_receipt_data`, `_build_credit_note_data`
- New prefixes: `QTE-`, `RCP-`, `CRN-`
- `_DOC_TYPE_CYCLE = (invoice, contract, quote, receipt, credit_note)` for mixed mode
- **Breaking change to `mixed` semantics:** mixed mode now cycles through all 5 types (was: invoice + contract alternation in v1.2)
  - Impact: 2 test updates (documented in tests)

**`simulator/data.py`** – new pools
- `_QUOTE_TERMS_POOL` + `random_quote_terms()`
- `_PAYMENT_METHODS_POOL` + `random_payment_method()`
- `_CREDIT_REASONS_POOL` + `random_credit_reason()`
- `_FIRST_NAMES` / `_LAST_NAMES` + `random_person_name()` (for receipt payer)

**`extractors/doc_classifier.py`** – multi-class
- Replaced 2-signal structure with 5-signal dict
- New `_TIE_BREAK_ORDER` constant
- Breaking change: `signals` dict now has **5 keys** (was 2)
  - Impact: existing tests using `signals["invoice_signals"]` / `signals["contract_signals"]` still work (additional keys are ignored)

**`models/record.py`** – `ExtractionRecord` extended
- `doc_type: Literal["invoice", "contract", "quote", "receipt", "credit_note"]` (was: 2 types)
- New optional fields: `quote`, `receipt`, `credit_note` (all `| None = None`)
- Fully backwards compatible with v1.1/v1.2 records

**`validators/__init__.py`** – exports updated
- Now exports 5 validators + shared `ValidationResult`

#### Fixed

- **`receipt_number` is required** – legally mandated on real receipts (was initially proposed as optional in ADD; user feedback corrected this before implementation)
- **`vat_rate` added to `CreditNote`** – after charter review (initially proposed without)
- **`review_list` column truncation** – `Doc ID` column was truncated by Rich when 7 columns exceeded terminal width; `no_wrap=True` on Doc ID + Type + Number columns prevents this

#### Tests

- **~523 fast tests** (was ~460 in v1.2, +63 new)
- New test files:
  - `test_quote_model.py` (9 tests)
  - `test_receipt_model.py` (9 tests)
  - `test_credit_note_model.py` (10 tests)
  - `test_quote_validator.py` (~20 tests)
  - `test_receipt_validator.py` (~18 tests)
  - `test_credit_note_validator.py` (~24 tests)
  - `test_quote_simulator.py` (4 tests)
  - `test_receipt_simulator.py` (4 tests)
  - `test_credit_note_simulator.py` (4 tests)
  - `test_doc_classifier_multiclass.py` (~17 tests)
  - `test_extract_document.py` (~22 tests)
  - `test_cli_simulate_all.py` (11 tests)
  - `test_cli_benchmark.py` (10 tests)
  - `test_cli_export_all.py` (9 tests)
- Extended: `test_models.py` (+4), `test_comparison.py` (+21), `test_exporters.py` (+17), `test_gsheets_exporter.py` (+5)
- Updated: `test_doc_classifier.py` (2 tests – 5-key dict), `test_contract_simulator.py` (1 test – mixed 5-type), `test_cli_process_contract.py` (extract_document mocks)

#### Documentation

- `docs/CHARTER_v1.3.md`
- `docs/ADD_v1.3.md`
- Updated: `README.md`, `docs/USER_GUIDE.md`, `docs/ARCHITECTURE.md`, `docs/TROUBLESHOOTING.md`, `docs/DEMO.md`

#### Backwards compatibility

- All v1.2 commands, flags, config keys work unchanged
- All v1.2 JSON records load correctly (`doc_type` defaults to `"invoice"`, new fields default to `None`)
- `extract_invoice()` and `extract_contract()` signatures + return types unchanged
- `_render_prompt(template, text)` with 2 args works for all templates (all 5 placeholders supported)
- `invoicebot export` without `--doc-type` still exports invoices only
- `invoicebot simulate` without `--doc-type` still generates invoices only
- `invoicebot process` without `--doc-type` auto-detects (invoice tie-break)
- **One behavioural change**: `simulate --doc-type mixed` now produces 5-type cycle (was 2-type)

#### Known limitations

- **Multi-class classifier uses English keyword signals only** – Slovenian-language quotes/receipts/credit notes may need explicit `--doc-type`
- **Credit note validator**: `credit_date >= original_invoice_date` rule (ADD §5.3) not implemented (model has no `original_invoice_date` field – only `original_invoice_number`); deferred to v2.0 integration
- **Receipt extraction** relies on English labels – multilingual receipts may need explicit `--doc-type receipt`
- **`format_schema` needs Ollama ≥ 0.5** – older versions fall back to generic JSON mode
- **No parallel processing** – still single-threaded (Ollama parallelization rationale unchanged from v1.1)

---

## [1.2.0] – 2026-12-20

### Release: Invoices and contracts

Contracts support, auto-detection, cross-platform (Linux/macOS), and CLI overrides.

All v1.1 commands continue to work unchanged (100 % backwards compatible).

#### Added

**Feature A – Contracts support (new document type)**
- New Pydantic model: `Contract` (16 fields: contract_number, contract_date, effective_date, end_date, party_a_*, party_b_*, contract_value, currency, payment_terms, contract_type, key_obligations, termination_terms)
- New prompt: `config/prompts/contract_v1.0.txt` + `contract_simple.txt` (fallback)
- New validator: `validators/contract_validator.py` – 9 rules
  - Critical: `party_a_name`, `party_b_name`
  - Warnings: date ordering, effective gap > 30 days, negative value, payment_terms out of range (0–365), VAT ID format, missing obligations
- New simulator: `simulator/contract_templates.py` (ReportLab layout)
  - `invoicebot simulate --doc-type {invoice, contract, mixed}`
  - Prefix `CON-YYYY-NNNN` for contracts (vs `RAC-` for invoices)
  - Contract-specific fields: `contract_type`, `key_obligations`, `termination_terms`, `payment_terms` (days)
- `ExtractionRecord` extended (backwards compatible): `doc_type: Literal["invoice", "contract"]`, `invoice: Invoice | None`, `contract: Contract | None`
- `process --doc-type {auto, invoice, contract}` (default: **auto**)
- New extractor: `extractors/llm_extractor.py::extract_contract()` + `ContractResult`
- Exporters extended for contracts:
  - Excel: sheets `Contracts` + `Contract Items` (one row per obligation)
  - CSV: `obligations_json` column (mirror of invoice `lines_json`)
  - GSheets: tabs `Contracts` + `Contract Items`
  - `export --doc-type {invoice, contract, all}`
- Benchmark for contracts: `benchmark --doc-type {invoice, contract, mixed}`
  - `compare_contract()` + `CONTRACT_CRITICAL_FIELDS` in `utils/comparison.py`
  - Critical fields: `contract_number`, `effective_date`, `party_a_name`, `party_b_name`, `contract_value`
- New CLI command: `invoicebot show <doc_id>` handles both invoice and contract records

**Feature D – Document auto-detection**
- New module: `extractors/doc_classifier.py`
- Heuristic classifier using English keyword signals (invoice vs contract)
- Tie-break: invoice (safer default)
- Records include `doc_type_signals` for debugging:
  `{"invoice_signals": int, "contract_signals": int}`
- `process --doc-type auto` (default) – auto-detects from PDF text
- `benchmark --doc-type mixed` – reports classifier accuracy alongside extraction accuracy
- Explicit `--doc-type invoice/contract` overrides auto-detection

**Feature B – Cross-platform support (Linux / macOS)**
- New launcher script: `run.sh` (bash mirror of `run.ps1`)
- `doctor` banner shows platform: `invoicebot doctor  ·  v1.2.0  ·  Ubuntu 22.04 LTS`
- Platform-aware install hints:
  - Tesseract: `apt install` (Linux), `brew install` (macOS), UB-Mannheim URL (Windows)
  - Poppler: `apt install poppler-utils`, `brew install poppler`, poppler-windows URL
  - Ollama: install script (Linux), brew (macOS), ollama.com (Windows)
- `_platform_name()` and `_install_hint()` helpers in `cli.py`
- Optional GitHub Actions CI matrix (`.github/workflows/ci.yml`) – Windows/Ubuntu/macOS

**Feature C – CLI overrides**
- `process --model <name>` – override Ollama model (e.g. `llama3.1:8b`)
- `process --temperature <float>` – override LLM temperature
- `process --prompt-version <ver>` – e.g. `v2.0` → `config/prompts/{doc_type}_v2.0.txt`
  - Fail-fast validation: missing prompt file → exit code 2 with list of available prompts
- `process --lang <tesseract-lang>` – override OCR language (e.g. `deu+eng`, `ita+eng`)
  - Beats `--ocr-lang` if both given
- All overrides recorded in JSON audit (llm.model, llm.temperature, llm.prompt_version, ocr_lang)
- Overrides logged for audit trail (`logs/smartdoc.log`)

#### Changed

**Simulator – sequential contract layout**
- Party A / Party B sections rendered sequentially (not as 2-column table)
- Each field has an explicit label: `Name:`, `VAT ID:`, `Address:`
- Required for reliable LLM extraction – pypdf cannot preserve column ambiguity

**LLM extractor – system prompt split**
- `_SYSTEM_PROMPT_INVOICE` and `_SYSTEM_PROMPT_CONTRACT` (previously a single shared `_SYSTEM_PROMPT`)
- Fixes LLM confusion when extracting contracts (previously system prompt always said "invoice")
- `_SYSTEM_PROMPT` kept as backwards-compat alias for `_SYSTEM_PROMPT_INVOICE`

**`_render_prompt()` – supports both placeholders**
- Now replaces both `{invoice_text}` and `{contract_text}`
- Critical bug fix: contract prompt previously received literal `{contract_text}` (no PDF text!)
- Previously caused LLM to fabricate contract values from training data

**`_build()` in `extract_invoice` – Invoice schema**
- Was incorrectly using `Contract.model_json_schema()` (copy-paste bug)
- Now correctly uses `Invoice.model_json_schema()`

**`_build()` in `extract_contract` – Contract schema**
- Added `format_schema=Contract.model_json_schema()` for structured output
- Constrained decoding reduces fabrication

**`aggregate_accuracy()` – mixed doc-type support**
- Now unions field sets across all records (was: only `per_record[0].keys()`)
- Averages each field only over records that contain it
- Fixes mixed benchmark: previously invoice fields were missing from aggregate and contract fields were penalized by invoice records (52.9 % → ~98 %)

**Contract validator**
- Critical fields: `party_a_name`, `party_b_name` only (all others nullable)
- 9 validation rules

**`export` – file naming**
- `invoices_<timestamp>.xlsx/.csv` for invoices
- `contracts_<timestamp>.xlsx/.csv` for contracts
- With `--doc-type all`: both files generated per format

#### Fixed

- **LLM fabricating contract data**: `_render_prompt()` was not substituting `{contract_text}` – contract prompt received literal placeholder, so LLM had no PDF text and fabricated values from training data
- **System prompt mismatch**: `extract_contract` was using invoice system prompt ("You are a precise invoice data extraction assistant") causing model confusion
- **Mixed benchmark aggregation**: `aggregate_accuracy()` mixed invoice and contract field sets, causing contract fields to be penalized by invoice records (52.9 % instead of ~98 %)
- **`extract_invoice._build` wrong schema**: was using `Contract.model_json_schema()` instead of `Invoice.model_json_schema()`
- **Contract layout ambiguity**: 2-column Party A/B rendering caused pypdf to interleave values, making LLM unable to distinguish parties → fabricated "Supplier Inc." / "Customer Co."

#### Tests

- **~230 fast tests** (was ~180 in v1.1)
- New test files:
  - `test_contract_model.py` (5 tests)
  - `test_contract_validator.py` (17 tests)
  - `test_contract_simulator.py` (9 tests)
  - `test_doc_classifier.py` (8 tests)
  - `test_cli_process_contract.py` (8 tests)
  - `test_cli_export_contract.py` (7 tests)
  - `test_platform.py` (15 tests)
  - `test_cli_overrides.py` (12 tests)
  - `test_cli_simulate_contract.py` (4 tests)
- Extended: `test_comparison.py` (+12 contract tests), `test_exporters.py` (+12), `test_gsheets_exporter.py` (+5), `test_llm_extractor.py` (+3 contract tests), `test_cli_export.py` (+2 gsheets tests)

#### Documentation

- `docs/CHARTER_v1.2.md`
- `docs/ADD_v1.2.md`
- Updated: `README.md`, `docs/USER_GUIDE.md`, `docs/ARCHITECTURE.md`, `docs/TROUBLESHOOTING.md`
- New: `docs/DEMO.md`, `docs/DEMO_AUTOMATION.md` (from v1.1)
- `demo.ps1` (from v1.1)

#### Backwards compatibility

- All v1.1 commands, flags, config keys work unchanged
- All v1.1 JSON records load correctly (`doc_type` defaults to `"invoice"`)
- Old records without `doc_type`/`contract` fields are handled gracefully
- `invoicebot export` without `--doc-type` still exports invoices only
- `invoicebot simulate` without `--doc-type` still generates invoices only
- `extract_invoice(text)` works unchanged
- `_SYSTEM_PROMPT` alias kept for any external callers

#### Known limitations

- **Contracts require English-labeled PDFs** – auto-classifier uses English keyword signals; Slovenian-language contracts need explicit `--doc-type contract`
- **Contract extraction is 100 % on simulator** – real-world contracts with unusual layouts may be lower
- **No parallel processing** – still single-threaded (Ollama parallelization cost/benefit documented in v1.1)
- **`format_schema` needs Ollama ≥ 0.5** – older Ollama versions may ignore structured output (falls back to generic JSON)
- **`prompt_version` resolution is filesystem-based** – `v2.0` looks for `{doc_type}_v2.0.txt`; custom prompts must follow this naming convention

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
