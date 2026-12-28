# User Guide – Smart Document Simulator v1.4

For **accountants and administrators**. No technical knowledge required.

---

## What SmartDoc does for you

Every day you receive PDF invoices. Instead of manually copying them into Excel, you put them in the `inbox/` folder, run **one command**, and SmartDoc:

1. Reads all PDFs (digital and scanned)
2. Extracts data: invoice number, date, vendor, amounts, line items
3. Validates correctness (e.g. that the sum matches)
4. Saves to **Excel** and **CSV**, ready for your accounting software
5. If something looks suspicious, saves the document to **review** – you approve or reject

**Your data stays on your computer.** Nothing goes to the cloud.

---

## First time – setup (once)

### 1. Installation

Ask IT or follow [README](../README.md#-quick-start-windows) – about 15 minutes.

### 2. Verification

Open PowerShell in the SmartDoc folder and run:

```powershell
.\run.ps1 doctor
```

All critical items must be **green ✓**. If anything is red, see [TROUBLESHOOTING](TROUBLESHOOTING.md).

## Fetching invoices from Gmail (v1.1)

If your invoices arrive by email, SmartDoc can download them directly
from Gmail, so you don't have to copy PDFs into `inbox/` manually.

### One-time setup

1. Create a Gmail **App Password** – see [SETUP_GMAIL.md](SETUP_GMAIL.md)
2. In `config/config.yaml`, set `imap.user` to your Gmail address
3. In `.env`, add `SMARTDOC_IMAP__PASSWORD=your-app-password`
4. Create a Gmail label `Processed` (used to archive fetched emails)
5. Verify with `.\run.ps1 doctor` – IMAP section must be green ✓

### Daily use

```powershell
# See what would be fetched (nothing actually downloaded)
.\run.ps1 fetch --limit 10 --dry-run

# Fetch AND process in one step
.\run.ps1 fetch --limit 10 --auto-process
```

SmartDoc will:
- Download only **PDF attachments** from matching emails
- Skip invoices that were already processed (idempotent)
- Mark fetched emails as read and move them to the `Processed` label

To filter only certain senders, set `imap.filter_from` in `config.yaml`,
e.g. `["supplier@example.com", "billing@another.si"]`.

---

## Exporting to Google Sheets (v1.1)

Instead of emailing an Excel file, you can push results directly to a
shared Google Sheet.

### One-time setup

1. Create a Google Cloud project and a service account – see
   [SETUP_GOOGLE_SHEETS.md](SETUP_GOOGLE_SHEETS.md)
2. Save the JSON key to `config/gsheets_service_account.json`
3. Create a Google Sheet with two tabs: `Invoices` and `Line Items`
4. Share the sheet with the service account email (Editor permission)
5. In `config/config.yaml`, set `gsheets.spreadsheet_id`
6. Verify with `.\run.ps1 doctor` – GSheets section must be green ✓

### Daily use

```powershell
# Dry run – show what would be sent
.\run.ps1 export --format gsheets --gsheets-dry-run

# Live export (overwrites both tabs)
.\run.ps1 export --format gsheets

# Append (keeps existing rows, adds new ones at bottom)
.\run.ps1 export --format gsheets --gsheets-append

# All formats at once (Excel + CSV + GSheets)
.\run.ps1 export --format all
```

The `Invoices` and `Line Items` tabs use **the same column structure as
the Excel export**, so anyone looking at the Excel file will see the
same layout in Google Sheets.

---

## Contracts (v1.2)

SmartDoc can process **contracts** as well as invoices – same pipeline, different fields.

### What SmartDoc extracts from a contract

| Field | Example |
|---|---|
| Contract number | `CON-2024-0001` |
| Contract date | `2024-01-24` |
| Effective date | `2024-02-01` |
| End date | `2025-01-26` |
| Party A (supplier) name, VAT ID, address | `Hyperion engineering Ltd.`, `TI13389084`, `Crown Square 8, 1100-148 Lisbon` |
| Party B (customer) name, VAT ID, address | `Nova Sole Trader`, `TI51161559`, `Highgate Street 246, 28001 Madrid` |
| Contract value | `50187.15` |
| Currency | `EUR` |
| Payment terms (days) | `90` |
| Contract type | `maintenance` |
| Key obligations | bullet list from the contract |
| Termination terms | text from the contract |

### Auto-detection (default)

SmartDoc **automatically detects** whether a PDF is an invoice or a contract by analyzing the text. You don't need to do anything differently:

```powershell
.\run.ps1 process inbox
```

The output table shows a `Type` column with `invoice` or `contract`.

### Explicit document type

If auto-detection gets it wrong (e.g. a Slovenian-language contract), tell it explicitly:

```powershell
.\run.ps1 process inbox --doc-type contract
.\run.ps1 process inbox --doc-type invoice
```

### Export contracts

```powershell
.\run.ps1 export --doc-type contract              # contracts only
.\run.ps1 export --doc-type all                   # invoices + contracts
.\run.ps1 export --doc-type contract --format gsheets
```

Excel file `contracts_<timestamp>.xlsx` has two sheets:
- **Contracts**: one row per contract (24 columns)
- **Contract Items**: one row per obligation (linked to the contract via `doc_id`)

### Review workflow – same as invoices

Low-confidence contracts land in `review/` with a PDF copy, just like invoices:

```powershell
.\run.ps1 review list
.\run.ps1 review show <doc_id>       # shows Contract details
.\run.ps1 review approve <doc_id>
.\run.ps1 review reject <doc_id> -r "wrong amount"
```

---

## Quotes (v1.3)

SmartDoc can extract quotes (quotations, proposals). Very similar to invoices
with a `valid_until` date and `terms` field.

```powershell
# Auto-detect works – drop quotes in inbox and run process
.\run.ps1 process inbox

# Or explicit
.\run.ps1 process inbox --doc-type quote

# Export quotes to Excel
.\run.ps1 export --doc-type quote
```

**What's extracted:**
- `quote_number`, `quote_date`, `valid_until` (date the offer expires)
- Vendor + customer details (name, VAT ID, address)
- Amounts (net, VAT, gross, VAT rate, currency)
- Line items
- `terms` (payment terms / offer conditions)

---

## Receipts (v1.3)

Receipts are simple **proofs of payment** – no line items, minimal fields.
The **`receipt_number` is mandatory** (legally required on real receipts).

```powershell
.\run.ps1 process inbox --doc-type receipt
.\run.ps1 export --doc-type receipt
```

**What's extracted:**
- `receipt_number`, `receipt_date` (both required)
- `payer_name` (person who paid), `payee_name` (person/company who received)
- `amount`, `currency`
- `payment_method` (cash, card, bank_transfer, cheque, other)
- `reference` (invoice number being paid, if any)

**Export format:** receipt produces **only ONE Excel sheet** (`Receipts`) and
**only ONE Google Sheets tab** – no items sheet, because receipts have no line items.

---

## Credit Notes (v1.3)

Credit notes are corrections/reversals of invoices. They reference the original
invoice and give a reason.

```powershell
.\run.ps1 process inbox --doc-type credit_note
.\run.ps1 export --doc-type credit_note
```

**What's extracted:**
- `credit_number`, `credit_date`
- Vendor + customer details
- Amounts (net, VAT, gross, **VAT rate**, currency)
- `original_invoice_number` (the invoice being corrected)
- `reason` (return, discount, correction, other)
- Line items

**Export format:** `Credit Notes` + `Credit Note Items` sheets (same structure as invoices).

---

## Purchase Orders (v1.4)

SmartDoc can extract purchase orders (POs) – B2B documents issued by a
**buyer** to a **supplier**. Similar to quotes, but the roles are reversed.

```powershell
# Auto-detect works – drop POs in inbox and run process
.\run.ps1 process inbox

# Or explicit
.\run.ps1 process inbox --doc-type purchase_order

# Export POs to Excel
.\run.ps1 export --doc-type purchase_order
```

**What's extracted:**
- `po_number`, `po_date`, `delivery_date` (requested delivery date)
- **Buyer** (issuer of the PO): `buyer_name`, `buyer_vat_id`, `buyer_address`
- **Supplier** (receiver): `supplier_name`, `supplier_vat_id`, `supplier_address`
- Amounts (net, VAT, gross, VAT rate, currency)
- Line items
- `terms` (Net 30, FOB destination, etc.)
- `reference` (internal reference, if any)

**⚠ Roles note:** Unlike quotes (where vendor issues, customer receives),
in a PO the **buyer issues** and **supplier receives**. This mirrors real
B2B purchasing.

---

## Delivery Notes (v1.4) – logistics, NO prices

Delivery notes are **logistics documents** confirming goods shipment.
They have **no prices** – only what was delivered, how much, and in what units.

```powershell
.\run.ps1 process inbox --doc-type delivery_note
.\run.ps1 export --doc-type delivery_note
```

**What's extracted:**
- `dn_number`, `dn_date`, `delivery_date`
- `vendor_name` (who ships), `customer_name` (who receives)
- `reference` (PO or invoice number this delivery is for)
- `lines`: each has ONLY `description`, `quantity`, `unit` (pcs, kg, box, ...)
- `notes` (shipping instructions)

**No prices:** Delivery notes are logistics – not invoices. SmartDoc
deliberately does NOT extract `amount_net`, `amount_vat`, `amount_gross`,
or line prices. If you need amounts, look at the referenced invoice/PO.

**Export format:** `Delivery Notes` + `DN Items` (6 columns only – description, quantity, unit).

---

## Pro-forma Invoices (v1.4)

Pro-forma invoices are **pre-invoice payment requests** – issued before
goods/services are delivered. Similar to regular invoices but with a
validity date and payment purpose.

```powershell
.\run.ps1 process inbox --doc-type proforma_invoice
.\run.ps1 export --doc-type proforma_invoice
```

**What's extracted:**
- `proforma_number`, `proforma_date`, `valid_until` (payment deadline)
- Vendor (issuer) with IBAN
- Customer (recipient)
- Amounts (net, VAT, gross, VAT rate, currency)
- Line items
- `reference`, `payment_purpose`, `notes`

**Difference from Invoice:**
- `proforma_number` (not `invoice_number`)
- `valid_until` (payment deadline)
- `payment_purpose` (explicit purpose text)

**Export format:** `Pro-forma Invoices` + `PF Items` (same structure as invoices).

---

## Multi-class auto-detection (v1.3)

Since v1.4, SmartDoc auto-detects all **8 document types**:

```
invoice → contract → quote → receipt → credit_note
       → purchase_order → delivery_note → proforma_invoice
```

**Tie-break priority** (when signals are equal):
invoice > contract > quote > receipt > credit_note > purchase_order > delivery_note > proforma_invoice.

**Note on pro-forma vs invoice:** if a pro-forma PDF says "Pro-forma invoice"
AND also contains "Invoice", both signals match. Since invoice wins the tie-break
(safer default), pro-formas must have **stronger** pro-forma signals (multiple
occurrences of "pro-forma", "proforma") to be classified correctly. In practice,
pro-formas explicitly say "PRO-FORMA" in the header, which gives them a clear edge.

**When auto-detection fails** (e.g. Slovenian-language quotes without English
keywords), use explicit `--doc-type`:

```powershell
.\run.ps1 process inbox --doc-type quote
```

**Debug signals** – each processed record contains `doc_type_signals`:

```powershell
$first = Get-ChildItem processed\*.json | Select-Object -First 1
$data = Get-Content $first.FullName -Raw | ConvertFrom-Json
$data.doc_type_signals
# → { invoice_signals: 1, contract_signals: 0, quote_signals: 5, ... }
```

The type with the highest count wins.

---

## CLI overrides (v1.2)

You can override config settings per-invocation without editing `config.yaml`:

```powershell
# Try a different LLM model
.\run.ps1 process inbox --model llama3.1:8b --limit 3

# Try a different temperature
.\run.ps1 process inbox --temperature 0.3

# Try a different prompt version (must exist: config/prompts/invoice_v2.0.txt)
.\run.ps1 process inbox --prompt-version v2.0

# OCR in a different language (e.g. for German invoices)
.\run.ps1 process inbox --lang deu+eng
```

Every override is **recorded in the JSON audit** (see `processed/<doc_id>.json` → `llm.model`, `llm.temperature`, `llm.prompt_version`, `ocr_lang`).

**Use case:** compare two models on the same batch of invoices. Example:

```powershell
.\run.ps1 process inbox_1 --model qwen2.5:7b --limit 5
.\run.ps1 export --name qwen_7b --out output\compare

.\run.ps1 process inbox_2 --model llama3.1:8b --limit 5
.\run.ps1 export --name llama_8b --out output\compare
```

Then compare the two Excel files side by side.

---

## Daily workflow

### Step 1: Put PDFs in the `inbox/` folder

- Copy all received invoices (PDF) to the `inbox/` folder
- Can be several dozen at once
- File names don't matter

### Step 2: Run processing

In PowerShell:

```powershell
.\run.ps1 process inbox
```

You'll see progress – takes **~15–40 seconds per document**.

At the end you get a summary:

```
 Processed 12 PDF(s)
┌────────────────────┬─────────┬──────┬────────────┬────────────────┬────────┐
│ File               │ Method  │ LLM  │ Validation │ Invoice#       │ Gross  │
├────────────────────┼─────────┼──────┼────────────┼────────────────┼────────┤
│ RAC-001.pdf        │ digital │ ok   │ ok         │ RAC-2024-0001  │ 358.50 │
│ RAC-002.pdf        │ digital │ ok   │ review     │ RAC-2024-0002  │ 189.30 │
│ scan-003.pdf       │ ocr     │ ok   │ ok         │ RAC-2024-0003  │ 542.20 │
│ ...
└────────────────────┴─────────┴──────┴────────────┴────────────────┴────────┘

Digital:      8
OCR:          3
Validated:    10
Needs review: 2
Errors:       0
```

### Step 3: Review suspicious documents (if any in review)

```powershell
.\run.ps1 review list
```

You'll see a table of documents SmartDoc couldn't read reliably:

```
 2 document(s) awaiting review
┌──────────────────┬───────────────┬───────────────┬────────┬───────┐
│ Doc ID           │ Invoice#      │ Vendor        │ Gross  │ Conf. │
├──────────────────┼───────────────┼───────────────┼────────┼───────┤
│ a3f7b9c1e4d5f6a7 │ RAC-2024-0002 │ Fantasy doo   │ 189.30 │ 0.60  │
│ b4e8c0d2f5e6a7b8 │ RAC-2024-0012 │ FAKE d.d.     │ 45.00  │ 0.65  │
└──────────────────┴───────────────┴───────────────┴────────┴───────┘
```

For each document:

**A) View details:**

```powershell
.\run.ps1 review show a3f7b9c1e4d5f6a7
```

A table opens with all fields + warnings + path to the PDF for manual comparison.

**B) Open the PDF and compare** – the PDF is at `review/<doc_id>.pdf`.

**C) Decision:**

- **Looks good** → approve:
  ```powershell
  .\run.ps1 review approve a3f7b9c1e4d5f6a7
  ```
- **Wrong** → reject with reason:
  ```powershell
  .\run.ps1 review reject a3f7b9c1e4d5f6a7 -r "Wrong amount"
  ```

### Step 4: Export to Excel

```powershell
.\run.ps1 export
```

In the `output/` folder you get two files:

- **`invoices_2025-03-15_1200.xlsx`** – Excel with two sheets:
  - **Invoices**: one row per invoice (23 columns)
  - **Line Items**: all line items linked back to the invoice
- **`invoices_2025-03-15_1200.csv`** – CSV for import into another program

**Double-click the `.xlsx` – it opens in Excel.** Columns are ready, amounts formatted (e.g. `1,234.56 €`), dates as real dates.

### Step 5: Clean the `inbox/` folder

After successful export, move the PDFs to an archive (e.g. `archive/2025-03/`). SmartDoc doesn't need them anymore – `processed/` holds all the data.

---

## FAQ

### How long does processing take?

Average **15–40 seconds per document** (depends on invoice length). 10 invoices ≈ **5 minutes**.

### What if the PDF is scanned (a photo of paper)?

SmartDoc detects this automatically and runs OCR. Works, but can be slower (2–5 s extra) and less accurate. We recommend scanning at **at least 300 DPI**.

### What does "confidence" mean in the table?

From **0.0 to 1.0** – how reliably SmartDoc read the data:
- **≥ 0.7** (green) – probably correct, goes to `processed/`
- **< 0.7** (yellow) – check manually, goes to `review/`
- **< 0.5** (red) – almost certainly wrong

### Can I use SmartDoc for foreign invoices?

Currently supports **Slovenian and English** invoices. Other languages (German, Italian) are on the roadmap.

### What if I make a mistake with `approve`/`reject`?

Just move the JSON back:

```powershell
Move-Item processed\<doc_id>.json review\
```

or vice versa.

### How do I delete all data?

Simply delete the folders `processed/`, `review/`, `rejected/`, `output/`, `logs/`, and `inbox/`. SmartDoc has no database – everything is in files.

### Are my data sent to the internet?

**No.** Everything runs locally on your computer. Models are on disk, processing in RAM.

### Can I use it without internet?

**Yes.** After initial setup (model download), SmartDoc works completely offline.

---

## What if something doesn't work?

1. Run `.\run.ps1 doctor` and check what's red
2. Check [TROUBLESHOOTING](TROUBLESHOOTING.md)
3. Look at the last lines in `logs/smartdoc.log`

---
