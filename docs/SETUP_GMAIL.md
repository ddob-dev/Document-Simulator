# Setting up Gmail for SmartDoc

SmartDoc uses IMAP to download PDF attachments from a Gmail inbox.
Gmail requires an **App Password** (not your regular Google password)
when 2-Step Verification is enabled.

## 1. Enable 2-Step Verification

If not already enabled:

1. Go to [https://myaccount.google.com/security](https://myaccount.google.com/security)
2. Under "How you sign in to Google", select **2-Step Verification**
3. Follow the prompts to enable it

## 2. Generate an App Password

1. Go to [https://myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords)
2. If prompted, sign in again
3. Under "Select app", choose **Mail**
4. Under "Select device", choose **Other (Custom name)** and enter `SmartDoc`
5. Click **Generate**
6. Copy the **16-character password** (e.g. `abcd efgh ijkl mnop`)

> **Important:** This password is shown only once. Store it securely.

## 3. Configure SmartDoc

### Option A – environment variable (recommended)

Create or edit `.env` in the project root:

```dotenv
SMARTDOC_IMAP__PASSWORD=abcdefghijklmnop
```

(Remove spaces from the app password.)

### Option B – PowerShell session (temporary)

```powershell
$env:SMARTDOC_IMAP__PASSWORD = "abcdefghijklmnop"
```

This is temporary – the variable disappears when you close PowerShell.

## 4. Configure `config/config.yaml`

```yaml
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
```

- **`user`** – your full Gmail address
- **`filter_from`** – optional list of sender emails; empty = accept all
- **`filter_subject_contains`** – only download attachments from emails whose subject contains one of these words

---

## 5. Create the `Processed` folder

In Gmail:

1. Click **+ Create new label** (left sidebar)
2. Name it `Processed`
3. SmartDoc will move emails here after downloading their PDFs

---

## 6. Test the connection

```powershell
invoicebot doctor
```

Look for:

```
✓ IMAP connection           imap.gmail.com:993
✓ IMAP folders              INBOX, Processed
```

Then try a dry run:

```powershell
invoicebot fetch --dry-run
```

You should see a list of emails that **would** be downloaded, without
actually downloading anything.

---

## 7. Run the fetch

```powershell
invoicebot fetch --limit 10
```

This will:

1. Connect to Gmail via IMAP
2. Find emails in `INBOX` matching your filters
3. Download PDF attachments to `inbox/`
4. Mark emails as read
5. Move emails to `Processed/`

Then process them:

```powershell
invoicebot process inbox
```

Or combine both:

```powershell
invoicebot fetch --limit 10 --auto-process
```

---

## Troubleshooting

| Error | Solution |
|---|---|
| `IMAP login failed` | Check that 2-Step Verification is enabled and you're using an App Password, not your regular password |
| `App Password not accepted` | Regenerate a new App Password; make sure there are no spaces |
| `Processed folder not found` | Create the label `Processed` in Gmail |
| `No emails match filters` | Check `filter_subject_contains`; try `filter_from: []` to accept all senders |