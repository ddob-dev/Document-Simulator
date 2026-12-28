# Troubleshooting – Smart Document Simulator v1.4

Step-by-step. If it doesn't help, send the output of `invoicebot doctor` and the last lines of `logs/smartdoc.log`.

---

## 1. `invoicebot doctor` shows red

### 1.1 Python < 3.11

```
✗ Python >= 3.11             3.10.11
```

**Solution:**
1. Install Python 3.11+ from [python.org](https://www.python.org/downloads/)
2. During installation check **"Add Python to PATH"**
3. Close and reopen PowerShell
4. Verify: `python --version`

### 1.2 Missing package (e.g. `langchain-ollama MISSING`)

**Solution:**
```powershell
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]" --no-cache-dir
```

### 1.3 Font missing

```
✗ font                       No TTF font with Slovene (č š ž) support found
```

**Solution (easiest):**
1. Download [DejaVuSans.ttf](https://github.com/dejavu-fonts/dejavu-fonts/releases) and `DejaVuSans-Bold.ttf`
2. Save to `config/fonts/`
3. Re-run `invoicebot doctor`

**Alternative:** If you have Arial/Calibri, `fonts.py` finds them automatically in `C:/Windows/Fonts/`.

### 1.4 Tesseract missing

```
✗ Tesseract                  not installed (needed for OCR)
```

**Solution:**
1. Install [Tesseract for Windows](https://github.com/UB-Mannheim/tesseract/wiki)
2. In the installer **check "Slovenian"** (and "English" if not yet)
3. Add to `PATH` **or** in `.env`:
   ```dotenv
   SMARTDOC_OCR__TESSERACT_CMD=C:/Program Files/Tesseract-OCR/tesseract.exe
   ```
4. Verify: `tesseract --list-langs` – should list `slv` and `eng`

### 1.5 Tesseract language `slv` missing

```
✗ Tesseract languages        5 lang(s): slv ✗, eng ✓
```

**Solution:**
1. Open `C:\Program Files\Tesseract-OCR\tessdata\`
2. Check if `slv.traineddata` exists
3. If not: reinstall Tesseract or download [slv.traineddata](https://github.com/tesseract-ocr/tessdata/blob/main/slv.traineddata) into `tessdata/`

### 1.6 Poppler missing

```
✗ Poppler (pdftoppm)         not in PATH (needed for OCR)
```

**Solution:**
1. Download [poppler-windows](https://github.com/oschwartz10612/poppler-windows/releases) (e.g. `Release-24.02.0-0.zip`)
2. Extract to `C:\poppler\`
3. Add `C:\poppler\Library\bin\` to `PATH`:
   - **System-wide:** Start → "Environment Variables" → `Path` → New → paste path
   - **Current session:** `$env:PATH += ";C:\poppler\Library\bin"`
4. Close and reopen PowerShell
5. Verify: `pdftoppm -h` (should show help)

### 1.7 Ollama unreachable

```
✗ Ollama service             unreachable at http://localhost:11434
```

**Solution:**
1. Install [Ollama for Windows](https://ollama.com/download/windows)
2. Open a **new terminal** and run: `ollama serve`
3. Leave it running (don't close!)
4. In another terminal: `ollama pull qwen2.5:7b`
5. Verify: `ollama list` – should show `qwen2.5:7b`

### 1.8 Model missing

```
✗ Ollama model (qwen2.5:7b)  model not pulled (run: ollama pull qwen2.5:7b)
```

**Solution:**
```powershell
ollama pull qwen2.5:7b
```

Takes 5–10 minutes, downloads ~4.7 GB.

---

## 2. Processing errors

### 2.1 `PDF extraction failed`

**Cause:** Corrupted or encrypted PDF.

**Solution:**
1. Open the PDF in Acrobat/Chrome – does it open?
2. If encrypted: remove the password
3. If corrupted: try downloading again

### 2.2 `Needs OCR` but OCR fails

**Cause:** Tesseract/Poppler not properly installed or missing `slv.traineddata`.

**Solution:**
```powershell
invoicebot doctor | Select-String -Pattern "Tesseract|Poppler"
```

Follow steps in 1.4 – 1.6.

### 2.3 `LLM extraction failed after 3 attempts`

**Causes and solutions:**

| Cause | Solution |
|---|---|
| Model hallucinates | Check prompt; increase `num_ctx` to 16384 |
| Text too long (> 8k tokens) | Handle page by page (future) |
| Model not loaded | `ollama list` and `ollama pull qwen2.5:7b` |
| Not enough RAM | Close apps; 8 GB min, 16 GB recommended |

### 2.4 Processing is very slow

**Cause:** CPU-only LLM.

**Solutions:**
1. **Shorter `num_ctx`** – open `config/config.yaml`, reduce from 8192 to 4096:
   ```yaml
   ollama:
     num_ctx: 4096
   ```
2. **Smaller model** – e.g. `qwen2.5:3b` (faster, less accurate):
   ```powershell
   ollama pull qwen2.5:3b
   ```
   and in `config.yaml` → `model: qwen2.5:3b`
3. **GPU acceleration** – Ollama for Windows supports NVIDIA GPU; if you have one, it will auto-accelerate

---

## 3. Review workflow

### 3.1 All documents go to `review/`

**Cause:** `--review-threshold` too high or genuinely bad extraction.

**Check:**
```powershell
invoicebot show <doc_id>
```

Look at `validation.confidence` and `validation.warnings`. If warnings make sense, that's expected – approve manually.

If warnings are false (e.g. everything correct but conf=0.6), check:
- Are amounts actually correct?
- Is `vendor_vat_id` correctly formatted?

### 3.2 `review approve` reports "already in processed"

**Cause:** Same `doc_id` already exists in `processed/`.

**Solution:**
```powershell
Remove-Item processed\<doc_id>.json
invoicebot review approve <doc_id>
```

---

## 4. Export

### 4.1 Excel doesn't open correctly

**Cause:** Excel is locking the file because it's open in another window.

**Solution:** Close Excel and re-run `invoicebot export`.

### 4.2 CSV: special characters garbled

**Cause:** You opened it in another editor (e.g. Notepad) without BOM.

**Check:**
```powershell
$bytes = [System.IO.File]::ReadAllBytes("output\invoices_xxx.csv")[0..2]
$bytes  # should be: 239 187 191 (UTF-8 BOM)
```

**Solution:** Open in Excel (double-click) – BOM is read correctly.

### 4.3 Excel merges all columns into one

**Cause:** Excel defaults to comma `,` as delimiter; our CSV uses `;`.

**Solution (Windows):**
1. Open Excel (empty)
2. Data → From Text/CSV → choose the file
3. Delimiter: **Semicolon**
4. Encoding: **UTF-8**
5. Load

**Alternative:** Open in LibreOffice Calc – detects `;` automatically.

---

## 5. IMAP fetch (`invoicebot fetch`)

### 5.1 `IMAP not configured`


✗ IMAP    not configured (see docs/SETUP_GMAIL.md)


**Cause:** `imap.user` is empty in `config/config.yaml`.

**Solution:** follow [SETUP_GMAIL.md](SETUP_GMAIL.md).

### 5.2 `IMAP password not found in environment variable`

```
FetchError: IMAP password not found in environment variable
`SMARTDOC_IMAP__PASSWORD`. Add it to .env or export it.
```

**Cause:** the env var is not set in the current PowerShell session.

**Solution:**
- **Persistent:** add `SMARTDOC_IMAP__PASSWORD=xxxxxxxx` to `.env` in the project root
- **Temporary:** `$env:SMARTDOC_IMAP__PASSWORD = "xxxxxxxx"` in PowerShell
- **Check:** `Get-Content .env | Select-String IMAP` or `$env:SMARTDOC_IMAP__PASSWORD`

### 5.3 `IMAP connection/login failed: ...`

**Common causes:**

| Error | Cause | Solution |
|---|---|---|
| `AUTHENTICATIONFAILED` | Wrong password, or regular password instead of App Password | Regenerate App Password (see SETUP_GMAIL.md); ensure no spaces |
| `unsupported operand type(s) for \|` | Old imap-tools version | `pip install --upgrade "imap-tools>=1.7"` |
| `Timeout` | Wrong host/port or firewall | Verify `imap.host` and `imap.port` (993 for IMAPS) |
| `Folder not found` | Wrong `imap.folder` | Check the exact folder name in your email client |

### 5.4 `No PDF attachments` / all emails skipped

**Cause:** filters are too strict.

**Solution:** in `config.yaml`:
- Set `filter_from: []` (accept all senders)
- Set `filter_subject_contains: []` (accept all subjects)
- Re-run `invoicebot fetch --dry-run` to see what matches

### 5.5 Duplicates not skipped

**Cause:** the PDF content changed between runs (even 1 byte makes a new SHA-256).

**Check:** look at `processed/` and `review/` for `doc_id`; two PDFs with the
same invoice but slightly different bytes will both be processed.

**Solution:** this is expected behavior. If duplicates slip through,
re-run `invoicebot process inbox` (idempotent) and then move duplicates
manually.

---

## 6. Google Sheets export (`invoicebot export --format gsheets`)

### 6.1 `Google Sheets not configured`

```
GSheetsError: Google Sheets not configured. Set `gsheets.spreadsheet_id` ...
```

**Cause:** `gsheets.spreadsheet_id` is empty in `config/config.yaml`.

**Solution:** follow [SETUP_GOOGLE_SHEETS.md](SETUP_GOOGLE_SHEETS.md).

### 6.2 `Service account JSON not found`

```
GSheetsError: Service account JSON not found: config/gsheets_service_account.json
```

**Cause:** the JSON key was not downloaded or is in the wrong location.

**Solution:** in Google Cloud Console → IAM → Service accounts → your account
→ Keys → Add Key → JSON. Save the file to `config/gsheets_service_account.json`.

### 6.3 `Cannot connect to Google Sheets: ... 403 ...`

**Cause:** the sheet is not shared with the service account email.

**Solution:**
1. Open `config/gsheets_service_account.json` and copy `client_email`
   (e.g. `smartdoc-exporter@smartdoc-123456.iam.gserviceaccount.com`)
2. In Google Sheets → Share → paste the email → Editor permission
3. Re-run `invoicebot export --format gsheets --gsheets-dry-run` to verify

### 6.4 `Spreadsheet not found`

**Cause:** wrong `spreadsheet_id` in `config.yaml`.

**Solution:** copy the ID from the Google Sheets URL:
```
https://docs.google.com/spreadsheets/d/THIS_IS_THE_ID/edit
```

### 6.5 Worksheet `Invoices` / `Line Items` missing

**Cause:** old SmartDoc tried to open an existing worksheet by name.

**Solution:** SmartDoc v1.1 **auto-creates** missing worksheets.
If creation fails, check that the service account has Editor permission
on the spreadsheet.

### 6.6 Existing data is overwritten

**Cause:** default mode overwrites.

**Solution:** use `--gsheets-append` to keep existing rows:
```powershell
invoicebot export --format gsheets --gsheets-append
```

---

## 7. Contracts (v1.2)

### 7.1 Contract extraction returns fabricated data

**Symptoms:**
- `party_a_name` = "Tech Solutions Inc." instead of real company name from PDF
- `contract_number` = "CT123456" instead of actual number
- Multiple contracts get the same fabricated values

**Cause:** LLM has no PDF text to work with (placeholder not substituted, or prompt too complex).

**Fix:**
1. Check that `_render_prompt()` in `llm_extractor.py` replaces **both** placeholders:
   ```python
   def _render_prompt(template: str, text: str) -> str:
       result = template.replace("{invoice_text}", text)
       result = result.replace("{contract_text}", text)
       return result
   ```
2. Check that `extract_contract` uses `_SYSTEM_PROMPT_CONTRACT` (not `_SYSTEM_PROMPT_INVOICE`).
3. Run `python diag.py` (if present) to inspect the raw LLM response vs ground truth.

### 7.2 Auto-detection classifies contract as invoice

**Cause:** Classifier uses English keyword signals. Slovenian-language contracts may not have enough English signals → tie-break → invoice (default).

**Fix:** Use explicit `--doc-type contract`:

```powershell
invoicebot process inbox --doc-type contract
```

**Or:** Add more English-signal keywords to your contract PDFs (section headers like "Contract", "Parties", "Termination").

### 7.3 Mixed benchmark reports low overall accuracy

**Symptoms:**
- Invoice benchmark: 94 %
- Contract benchmark: 100 %
- Mixed benchmark: **~52 %**

**Cause (fixed in v1.2):** `aggregate_accuracy()` was using only `per_record[0].keys()` and averaging missing fields as 0.0. With mixed records, contract fields were penalized by invoice records (and vice versa).

**Check:** Verify `aggregate_accuracy` in `utils/comparison.py` unions all field sets:

```python
all_fields: set[str] = set()
for r in per_record:
    all_fields.update(r.keys())

result = {}
for field in all_fields:
    values = [r[field] for r in per_record if field in r]
    if values:
        result[field] = sum(values) / len(values)
```

**After fix:** mixed benchmark should be ~98 %.

### 7.4 `--prompt-version v2.0` fails with "not found"

**Cause:** File `config/prompts/{doc_type}_v2.0.txt` does not exist.

**Check:**

```powershell
invoicebot process inbox --prompt-version v2.0
```

Output shows a list of available prompts. Copy one to your new name:

```powershell
Copy-Item config\prompts\invoice_v1.0.txt config\prompts\invoice_v2.0.txt
# edit invoice_v2.0.txt
invoicebot process inbox --prompt-version v2.0
```

### 7.5 `--model llama3.1:8b` fails with "model not found"

**Cause:** Model not pulled in Ollama.

**Fix:**

```powershell
ollama pull llama3.1:8b
invoicebot process inbox --model llama3.1:8b
```

---

## 8. Cross-platform (Linux / macOS)

### 8.1 `./run.sh: Permission denied`

**Cause:** Script not marked executable.

**Fix:**

```bash
chmod +x run.sh
```

### 8.2 `invoicebot: command not found`

**Cause:** venv not activated, or package not installed.

**Fix:**

```bash
source .venv/bin/activate
pip install -e ".[dev]"
```

### 8.3 `doctor` shows "Tesseract not installed" on Linux

**Fix (Ubuntu/Debian):**

```bash
sudo apt update
sudo apt install tesseract-ocr tesseract-ocr-slv poppler-utils
```

**Fix (macOS):**

```bash
brew install tesseract tesseract-lang poppler
```

### 8.4 `doctor` shows "Ollama unreachable" on Linux

**Fix:**

```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama serve
```

### 8.5 Different path separators between Windows and Linux

**Cause:** Windows uses `\`, Linux/macOS use `/`.

**Fix:** SmartDoc uses `pathlib` everywhere – paths in config work on all platforms. If you have a manual path in `.env` with backslashes, change to forward slashes:

```dotenv
# Windows
SMARTDOC_OCR__TESSERACT_CMD=C:/Program Files/Tesseract-OCR/tesseract.exe
# Linux
SMARTDOC_OCR__TESSERACT_CMD=/usr/bin/tesseract
# macOS (Apple Silicon)
SMARTDOC_OCR__TESSERACT_CMD=/opt/homebrew/bin/tesseract
```

---

## 9. Purchase Orders, Delivery Notes, Pro-forma Invoices v1.4

### 9.1 Auto-detection picks "invoice" for a Pro-forma

**Cause:** Pro-forma invoices often contain the word "invoice" → both signals match. Tie-break: invoice wins (safer default).

**Solution:** Use explicit `--doc-type`:

```powershell
invoicebot process inbox --doc-type proforma_invoice
```

**Or** check the `doc_type_signals` in the record JSON:

```powershell
$r = Get-Content processed\<doc_id>.json -Raw | ConvertFrom-Json
$r.doc_type_signals
```

Look at `proforma_invoice_signals` vs `invoice_signals`. If they're equal (tie → invoice), pro-forma must have **stronger** signals. In practice, pro-formas should have "PRO-FORMA" / "PROFORMA" in the header (multiple occurrences).

### 9.2 Purchase Order classified as Quote (or vice versa)

**Cause:** Both PO and Quote have `supplier`/`vendor` names and line items.

**Check `doc_type_signals`**:
- PO has `purchase order`, `PO number`, `buyer`, `supplier`
- Quote has `quote`, `quotation`, `valid until`, `terms`

**Solution:** Explicit `--doc-type purchase_order` or `--doc-type quote`.

### 9.3 Delivery Note PDF has no prices – is something wrong?

**No, this is by design.** Delivery notes are **logistics documents** – they contain:
- `dn_number`, `dn_date`, `delivery_date`
- `vendor_name`, `customer_name`
- `reference` (PO or invoice number)
- `lines`: ONLY `description`, `quantity`, `unit`
- `notes`

**No `amount_net`, `amount_vat`, `amount_gross`, `unit_price`, `total`** – these do not belong on a delivery note. If you need amounts, look at the referenced invoice or PO.

### 9.4 `simulate --doc-type mixed` produces different count than expected

**Cause (v1.4):** `mixed` now cycles through **8 types** (was 5 in v1.3).

**Consequence:**
- `count=8` → 1 of each type (invoice, contract, quote, receipt, credit_note, purchase_order, delivery_note, proforma_invoice)
- `count=16` → 2 of each
- `count=5` → first 5 types (invoice through credit_note); new types NOT included

**Solution:** Use `count=8`, `16`, `24`, ... if you expect all types.

**Migration from v1.3:** if you had tests with `count=10` expecting 5-type cycle, update to `count=16` (8-type cycle).

### 9.5 `--doc-type all` produces fewer than 8 files

**Cause:** `--doc-type all` exports **only types that have records** in `processed/`.

**Check:**
```powershell
invoicebot stats
```

**Solution:** Process documents of all 8 types first, then re-export. Or verify with:
```powershell
Get-ChildItem output\*.xlsx | Sort-Object Name
```

Only the present types produce files.

### 9.6 Purchase Order roles are swapped compared to Quote

**Cause:** Purchase order is issued by a **buyer** to a **supplier**. Quote is issued by a **vendor** to a **customer**. Naming is different on purpose:
- PO: `buyer_name` (issuer), `supplier_name` (receiver)
- Quote: `vendor_name` (issuer), `customer_name` (receiver)

**Check in the extracted PO:** `buyer_name` should be the company that ISSUED the PO (the one who wants to buy). `supplier_name` should be the company that RECEIVES it (the one selling goods).

If swapped, the LLM may have misread the roles. Verify the PDF text and adjust the prompt or add explicit `--doc-type`.

### 9.7 `proforma_invoice` validator warning on `valid_until`

**Cause:** `valid_until < proforma_date` – the payment deadline is before the issue date.

**Check:**
```powershell
invoicebot show <doc_id>
```

Look at `validation.warnings`: `"Valid-until date is before pro-forma date"`.

**Solution:** This is a legitimate warning. Either:
- Fix the extracted data (if it's a model error) – use `review` workflow
- Or verify the PDF – maybe the "valid until" field was misread

### 9.8 `delivery_note_validator` warning "No line items extracted"

**Cause:** DN should have at least one line (goods delivered).

**Solution:** If the DN really has no lines (e.g. some delivery notes just confirm "delivered as per PO"), you can:
- Accept it – it will go to `review/` with `confidence 0.90` (still above 0.7 threshold)
- Or add `--review-threshold 0.95` if you want stricter review

### 9.9 Broken YAML for custom types (v1.5 preview)

Not yet applicable in v1.4 – custom document types are **v1.5 feature**.

---

## 10. – Multi-type troubleshooting

### 10.1 Auto-detection picks the wrong type

**Cause:** The multi-class classifier uses **English keyword signals**. If
a quote is in Slovenian (e.g. "Ponudba" instead of "Quote"), it might classify
as invoice (tie-break).

**Check:** `doc_type_signals` in the record JSON shows all 5 counts:

```powershell
$r = Get-Content processed\<doc_id>.json -Raw | ConvertFrom-Json
$r.doc_type_signals
```

**Solution:** Use explicit `--doc-type`:

```powershell
invoicebot process inbox --doc-type quote
```

### 10.2 Receipt export fails (missing sheet)

**Symptom:** `KeyError: 'Receipt Items'` or similar in GSheets export.

**Cause:** Receipts have **no items sheet** – only a single `Receipts` sheet/tab.

**Check:** Your GSheets template config should have `worksheet_receipts: "Receipts"`
but no `worksheet_receipt_items`.

**Solution:** Verify `config/config.yaml`:
```yaml
gsheets:
  worksheet_receipts: "Receipts"
  # worksheet_receipt_items does NOT exist for receipts
```

### 10.3 `receipt_number` is null after extraction

**Cause:** The receipt prompt marks `receipt_number` as **REQUIRED**. If the
LLM returns `null`, the validator treats it as a critical missing field.

**Check:** Look at `validation.warnings` in the record JSON:
```json
"warnings": ["Missing critical field: receipt_number"]
```

**Solution:**
- The receipt PDF may genuinely lack a receipt number (some informal receipts).
  In that case, the document will go to `review/` (correct behavior).
- Or add `"receipt_number"` as a visible label to the PDF.

### 10.4 `--doc-type all` produces fewer files than expected

**Cause:** `--doc-type all` exports **only types that have records** in `processed/`.

**Check:** `invoicebot stats` – see counts per doc type.

**Solution:** Process documents of the missing types first, then re-export.

### 10.5 Mixed benchmark reports `doc_type: ???` for some records

**Cause:** Classifier tie-break picked invoice by default.

**Solution:** This is expected behavior (safe default). Look at `doc_type_signals`
in the verbose output to understand which signals matched.

### 10.6 v1.2 tests fail after v1.3 upgrade (if you have custom tests)

**Breaking changes to be aware of:**

| Change | Impact | Fix |
|---|---|---|
| `simulate --doc-type mixed` now cycles **5 types** (was 2) | Old tests expecting 2-type alternation fail | Update to expect 5-type cycle |
| `classify_document()` signals dict has **5 keys** (was 2) | Tests with `signals == {...}` (exact dict equality) fail | Check individual keys instead, or use `set(signals.keys())` |
| `ExtractionRecord` has 5 optional fields (was 2) | Tests using `record.quote` etc. need to know new fields | Backwards-compat: old records load with `None` defaults |

All **v1.2 CLI commands** still work unchanged. These are **test-level** changes
for code that reads internal structures.

---

## 11. Benchmark

### 11.1 `pytest -m slow` reports `Ollama not available`

This is **expected** if Ollama isn't running or the model isn't loaded. Tests are skipped (skipif).

**Solution if you want to run them:**
```powershell
ollama serve   # in one terminal
ollama pull qwen2.5:7b
pytest -m slow
```

### 11.2 Benchmark drops below 90%

**Possible causes:**
- Smaller model (e.g. 3B) → use 7B
- Modified prompt → revert changes
- Different seed → try `--seed 42` (reference)
- Too low `num_ctx` → 8192+ recommended

**Check `benchmark/results_*.json`** for field-by-field details.

---

## 12. What if nothing helps

1. **Clean everything and start over:**
   ```powershell
   Remove-Item processed\*, review\*, rejected\*, output\* -Force -ErrorAction SilentlyContinue
   Remove-Item simulated\* -Recurse -Force -ErrorAction SilentlyContinue
   ```

2. **Reinstall the package:**
   ```powershell
   pip uninstall -y invoicebot
   pip install -e ".[dev]" --no-cache-dir --force-reinstall
   ```

3. **Collect diagnostics:**
   ```powershell
   invoicebot doctor | Out-File diagnostic.txt
   Get-Content logs\smartdoc.log -Tail 100 | Out-File -Append diagnostic.txt
   ```

4. **Send `diagnostic.txt`** to the developer.

---

