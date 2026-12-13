# Troubleshooting – Smart Document Simulator v1.0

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

## 5. Benchmark

### 5.1 `pytest -m slow` reports `Ollama not available`

This is **expected** if Ollama isn't running or the model isn't loaded. Tests are skipped (skipif).

**Solution if you want to run them:**
```powershell
ollama serve   # in one terminal
ollama pull qwen2.5:7b
pytest -m slow
```

### 5.2 Benchmark drops below 90%

**Possible causes:**
- Smaller model (e.g. 3B) → use 7B
- Modified prompt → revert changes
- Different seed → try `--seed 42` (reference)
- Too low `num_ctx` → 8192+ recommended

**Check `benchmark/results_*.json`** for field-by-field details.

---

## 6. What if nothing helps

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

## Contact

For help: (enter contact)
