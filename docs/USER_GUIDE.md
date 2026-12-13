# User Guide – Smart Document Simulator v1.0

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
📄 Processed 12 PDF(s)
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
📋 2 document(s) awaiting review
┌──────────────────┬───────────────┬───────────────┬────────┬───────┐
│ Doc ID           │ Invoice#      │ Vendor        │ Gross  │ Conf. │
├──────────────────┼───────────────┼───────────────┼────────┼───────┤
│ a3f7b9c1e4d5f6a7 │ RAC-2024-0002 │ Jadran d.o.o. │ 189.30 │ 0.60  │
│ b4e8c0d2f5e6a7b8 │ RAC-2024-0012 │ ACME d.d.     │ 45.00  │ 0.65  │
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

## Contact

For questions or suggestions: (enter contact)
