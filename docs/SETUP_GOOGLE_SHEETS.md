# Setting up Google Sheets export for SmartDoc

SmartDoc can export processed invoices directly to a Google Sheet.
This uses a **service account** – no OAuth browser flow, no user interaction.

## 1. Create a Google Cloud project

1. Go to [https://console.cloud.google.com/](https://console.cloud.google.com/)
2. Click **Select a project** → **New Project**
3. Name it `smartdoc` and click **Create**
4. Wait for the project to be created, then select it

## 2. Enable the Google Sheets API

1. In the left menu, go to **APIs & Services** → **Library**
2. Search for **Google Sheets API**
3. Click **Enable**

## 3. Create a service account

1. Go to **APIs & Services** → **Credentials**
2. Click **+ Create Credentials** → **Service account**
3. Name: `smartdoc-exporter`
4. Click **Create and Continue**
5. Skip the optional steps, click **Done**

## 4. Create a JSON key

1. In the **Service accounts** list, click the one you just created
2. Go to the **Keys** tab
3. Click **Add Key** → **Create new key**
4. Choose **JSON** → **Create**
5. A `.json` file is downloaded – **rename it** to `gsheets_service_account.json`
6. Move it to `config/gsheets_service_account.json`

> **Security:** This file grants access to your Google Sheets. Add it to `.gitignore`:
> ```
> config/gsheets_service_account.json
> ```

## 5. Create the target Google Sheet

1. Go to [https://sheets.google.com](https://sheets.google.com)
2. Create a new spreadsheet, name it e.g. `SmartDoc Invoices`
3. Copy the **spreadsheet ID** from the URL:
   
   https://docs.google.com/spreadsheets/d/1AbCdEfGhIjKlMnOpQrStUvWxYz1234567890/edit
                                          ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
                                          this is the spreadsheet ID
   
4. Create two worksheets (tabs at the bottom):
   - `Invoices`
   - `Line Items`

## 6. Share the sheet with the service account

1. Open the service account JSON file – find the `client_email` field
   (looks like `smartdoc-exporter@smartdoc-123456.iam.gserviceaccount.com`)
2. In Google Sheets, click **Share**
3. Paste the service account email
4. Set permission to **Editor**
5. Uncheck "Notify people" (the service account has no inbox)
6. Click **Share**

---

## 7. Configure `config/config.yaml`

```yaml
gsheets:
  credentials_path: "config/gsheets_service_account.json"
  spreadsheet_id: "1AbCdEfGhIjKlMnOpQrStUvWxYz1234567890"
  worksheet_invoices: "Invoices"
  worksheet_lines: "Line Items"
```

---

## 8. Test the connection

```powershell
invoicebot doctor
```

Look for:

```
✓ Google Sheets credentials   config/gsheets_service_account.json
✓ Google Sheets API           reachable
✓ Google Sheet                SmartDoc Invoices
```

Then a dry run:

```powershell
invoicebot export --format gsheets --dry-run
```

You'll see a summary of rows that **would** be written, without sending anything.

---

## 9. Export for real

```powershell
invoicebot export --format gsheets
```

This will:

1. Read all records from `processed/`
2. Write the `Invoices` worksheet (one row per invoice)
3. Write the `Line Items` worksheet (one row per line item)
4. Preserve the header row and freeze it

---

## Troubleshooting

| Error | Solution |
|---|---|
| `Service account not found` | Check the path in `config.yaml`; make sure the JSON file exists |
| `403 Forbidden` | The sheet is not shared with the service account email |
| `Spreadsheet not found` | Check the `spreadsheet_id` in `config.yaml` |
| `Worksheet not found` | Create the `Invoices` and `Line Items` tabs manually |
| `Google Sheets API has not been used` | Enable the API in Google Cloud Console (step 2) |