"""Tests for invoicebot.simulator (M2.5)."""

from __future__ import annotations

import json
import shutil
from decimal import Decimal
from pathlib import Path

import pytest

from invoicebot.simulator.generator import generate
from invoicebot.simulator.validators import (
    generate_ti_iban,
    generate_ti_vat,
    validate_ti_iban,
    validate_ti_vat,
)


# ---------------------------------------------------------------- helpers


def _has_poppler() -> bool:
    """Check if Poppler (pdftoppm) is available in PATH.

    Defined at the TOP of the module so it can be used in @pytest.mark.skipif
    decorators below (decorators are evaluated at import time).
    """
    return (
        shutil.which("pdftoppm") is not None
        or shutil.which("pdftoppm.exe") is not None
    )


# ---------------------------------------------------------------- validators


def test_validate_known_ti_vat():
    """Validate algorithmically-known fictional TI VAT IDs."""
    assert validate_ti_vat("TI12345679") is True
    assert validate_ti_vat("TI12345678") is False   # wrong check digit
    assert validate_ti_vat("12345678") is False      # no prefix
    assert validate_ti_vat("TI123") is False         # too short


def test_generate_ti_vat_roundtrip():
    """Generated VAT IDs must all be valid."""
    import random
    rng = random.Random(0)
    for _ in range(200):
        vat = generate_ti_vat(rng)
        assert validate_ti_vat(vat), vat


def test_generate_ti_iban_roundtrip():
    """Generated IBANs must all be valid."""
    import random
    rng = random.Random(0)
    for _ in range(200):
        iban = generate_ti_iban(rng)
        assert validate_ti_iban(iban), iban


# ---------------------------------------------------------------- generator


def test_generate_creates_expected_files(tmp_path: Path):
    m = generate(count=5, out_dir=tmp_path, seed=42, with_scans=False)
    assert m["count"] == 5
    assert (tmp_path / "manifest.json").exists()
    pdfs = sorted((tmp_path / "pdf").glob("*.pdf"))
    gts = sorted((tmp_path / "ground_truth").glob("*.json"))
    assert len(pdfs) == 5
    assert len(gts) == 5
    assert len(m["entries"]) == 5


def test_determinism(tmp_path: Path):
    generate(count=3, out_dir=tmp_path / "a", seed=123, with_scans=False)
    generate(count=3, out_dir=tmp_path / "b", seed=123, with_scans=False)

    for gt in (tmp_path / "a" / "ground_truth").glob("*.json"):
        other = tmp_path / "b" / "ground_truth" / gt.name
        assert gt.read_text(encoding="utf-8") == other.read_text(encoding="utf-8")


def test_ground_truth_is_consistent(tmp_path: Path):
    generate(count=10, out_dir=tmp_path, seed=42, with_scans=False)

    for gt in (tmp_path / "ground_truth").glob("*.json"):
        data = json.loads(gt.read_text(encoding="utf-8"))

        # VAT / IBAN are valid
        assert validate_ti_vat(data["vendor_vat_id"])
        assert validate_ti_vat(data["customer_vat_id"])
        assert validate_ti_iban(data["vendor_iban"])

        # Amounts are self-consistent
        net = Decimal(data["amount_net"])
        vat = Decimal(data["amount_vat"])
        gross = Decimal(data["amount_gross"])
        assert abs(net + vat - gross) <= Decimal("0.01")

        # Line totals sum to net
        line_sum = sum(Decimal(l["total"]) for l in data["lines"])
        assert abs(line_sum - net) <= Decimal("0.01")

        # Structure
        assert data["invoice_number"].startswith("RAC-")
        assert data["currency"] == "EUR"
        assert len(data["lines"]) >= 1


def test_template_option(tmp_path: Path):
    m = generate(count=3, out_dir=tmp_path, seed=1, template="B", with_scans=False)
    assert all(e["template"] == "B" for e in m["entries"])


def test_invalid_inputs(tmp_path: Path):
    with pytest.raises(ValueError):
        generate(count=0, out_dir=tmp_path)
    with pytest.raises(ValueError):
        generate(count=1, out_dir=tmp_path, template="X")


# ---------------------------------------------------------------- scans (opt.)


@pytest.mark.skipif(
    not _has_poppler(),
    reason="Poppler not installed – skipping scan generation test",
)
def test_with_scans(tmp_path: Path):
    m = generate(count=2, out_dir=tmp_path, seed=5, with_scans=True)
    assert (tmp_path / "pdf_scanned").exists()
    scanned = list((tmp_path / "pdf_scanned").glob("*.pdf"))
    assert len(scanned) == 2
    assert all("scanned_pdf" in e for e in m["entries"])