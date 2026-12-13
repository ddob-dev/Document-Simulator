# 📝 Customizing LLM prompts

The prompt is the strongest lever for improving accuracy. Here are some tips and examples.

---

## Where the prompts are

```
config/prompts/
├── invoice_v1.0.txt        # main prompt
└── invoice_simple.txt      # fallback (simpler)
```

## How to test a change

```powershell
# 1. Run benchmark with current prompt
invoicebot benchmark --count 10 --seed 42 > before.txt

# 2. Edit the prompt
notepad config\prompts\invoice_v1.0.txt

# 3. Re-run benchmark
invoicebot benchmark --count 10 --seed 42 > after.txt

# 4. Compare
Compare-Object (Get-Content before.txt) (Get-Content after.txt)
```

For a serious comparison use the **same seed** (`--seed 42`) – same invoices, fair comparison.

---

## What makes a good prompt

### 1. Clear, numbered rules

```
RULES:
1. Return JSON matching the schema below.
2. If a field cannot be found, use null.
3. Convert amounts to decimal numbers with a dot (e.g. "1,234.56" → 1234.56).
```

### 2. Example (few-shot)

Show the model what a correct answer looks like:

```json
{
  "invoice_number": "RAC-2025-0001",
  "amount_net": 100.00,
  "vat_rate": 22.0
}
```

### 3. Warnings about pitfalls

```
- Dates may be written as "15. 3. 2025" → convert to "2025-03-15".
- VAT ID should have the SI prefix (e.g. SI12345678).
- The sum of line items must equal the net amount.
```

### 4. Output lock

```
Return ONLY JSON, without markdown tags, without explanations.
```

---

## Example: stricter amount validation

**Before:**
```
Convert amounts to numbers.
```

**After:**
```
Convert amounts to numbers with a dot as the decimal separator, without
thousands separators and without currency symbols. Amount "1.234,56 €" → 1234.56.
If the invoice is missing VAT, compute it from net and rate.
If net is missing, compute it from gross and VAT rate.
```

---

## Example: additional fields

If you want an extra field `po_number` (purchase order):

1. Add to the schema in the prompt:
   ```json
   {
     ...
     "po_number": "string or null",
     ...
   }
   ```

2. Add to the Pydantic model in `models/invoice.py`:
   ```python
   po_number: str | None = None
   ```

3. Add to Excel in `exporters/excel.py` `HEADER_FIELDS`:
   ```python
   ("po_number", "po_number"),
   ```

4. Re-run benchmark – if improved, keep; otherwise revert.

---

## Common mistakes

| Mistake | Cause | Solution |
|---|---|---|
| Model returns prose + JSON | No output lock | Add "Return ONLY JSON, no markdown" |
| Wrong decimal point | Confusion between `,` and `.` | Explicit: `"1,234.56" → 1234.56` |
| Dates in wrong format | No example | Add example: `"15. 3. 2025" → "2025-03-15"` |
| Missing fields as `""` | No rule | "If missing, use null, not empty string" |
| Invented values | No warning | "Do not invent – if absent, use null" |

---

## Advanced: prompt with multiple examples

For **very diverse** invoices, you can include 2–3 different examples:

```
EXAMPLE 1 (simple invoice):
Input: ...
Output: {...}

EXAMPLE 2 (multi-line invoice):
Input: ...
Output: {...}

EXAMPLE 3 (invoice with discount):
Input: ...
Output: {...}
```

But this **lengthens the prompt** and increases context usage. Use only if the basic prompt fails on specific cases.

---

## When to change the prompt vs. the model

| Symptom | What to try |
|---|---|
| Model consistently "misses" the same field | Change prompt |
| Model returns invalid JSON | Add "Return ONLY JSON" |
| Model is too slow | Smaller model (`qwen2.5:3b`) |
| Model doesn't understand Slovenian | Check model language support (Qwen 2.5 supports) |
| Generally poor accuracy | Prompt first, then model |