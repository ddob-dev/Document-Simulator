# User Guide – Smart Document Simulator v1.1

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
