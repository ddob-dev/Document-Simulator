"""End-to-end tests: simulator → pipeline → comparison (requires Ollama)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from invoicebot.config import get_config
from invoicebot.extractors import extract_invoice, extract_text_pdf, has_model, is_ollama_available
from invoicebot.utils import (
    CRITICAL_FIELDS,
    aggregate_accuracy,
    compare_invoice,
    critical_accuracy,
    overall_accuracy,
)


# ---------------------------------------------------------------- skip conditions


def _ollama_ready() -> bool:
    try:
        cfg = get_config()
        return is_ollama_available(cfg.ollama.base_url) and has_model(
            cfg.ollama.model, cfg.ollama.base_url
        )
    except Exception:
        return False


requires_ollama = pytest.mark.skipif(
    not _ollama_ready(),
    reason="Ollama + qwen2.5:7b not available",
)


# ---------------------------------------------------------------- helpers


def _run_benchmark(tmp_path: Path, count: int, seed: int = 42) -> dict:
    """Generate, process and compare. Returns aggregated metrics + per-record."""
    from invoicebot.simulator import generate

    cfg = get_config()
    sim_dir = tmp_path / "sim"
    generate(count=count, out_dir=sim_dir, seed=seed, with_scans=False)

    pdfs = sorted((sim_dir / "pdf").glob("*.pdf"))
    assert pdfs, "Simulator produced no PDFs"

    per_record = []
    skipped = []
    for pdf in pdfs:
        try:
            text = extract_text_pdf(pdf, min_chars=cfg.pdf.min_text_chars_for_digital)
            assert text.method == "digital", f"{pdf.name} needs OCR"

            llm = extract_invoice(
                text.text,
                base_url=cfg.ollama.base_url,
                model=cfg.ollama.model,
                temperature=cfg.ollama.temperature,
                num_ctx=cfg.ollama.num_ctx,
                timeout_s=cfg.ollama.timeout_s,
                prompt_path=cfg.ollama.prompt_path,
                fallback_prompt_path=cfg.ollama.fallback_prompt_path,
                min_text_chars=cfg.ollama.min_text_chars,
            )

            gt = json.loads(
                (sim_dir / "ground_truth" / f"{pdf.stem}.json").read_text(encoding="utf-8")
            )
            predicted = llm.invoice.model_dump(mode="json")
            per_record.append({
                "name": pdf.stem,
                "predicted": predicted,
                "expected": gt,
                "fields": compare_invoice(predicted, gt),
            })
        except Exception as exc:
            skipped.append((pdf.name, str(exc)))

    agg = aggregate_accuracy([r["fields"] for r in per_record])
    return {
        "per_record": per_record,
        "aggregated": agg,
        "overall": overall_accuracy(agg),
        "critical": critical_accuracy(agg),
        "skipped": skipped,
    }


# ---------------------------------------------------------------- E2E tests


@pytest.mark.slow
@requires_ollama
def test_e2e_20_invoices_accuracy(tmp_path: Path):
    """Full pipeline on 20 invoices. Fails if critical accuracy < 90%.

    Runtime: ~5–10 min on CPU, ~1–2 min on GPU.
    """
    result = _run_benchmark(tmp_path, count=20, seed=42)

    assert not result["skipped"], (
        f"{len(result['skipped'])} invoice(s) failed to process: "
        f"{result['skipped'][:3]}"
    )
    assert len(result["per_record"]) == 20

    agg = result["aggregated"]
    crit = result["critical"]

    # Log full accuracy for debugging
    print("\n=== Field accuracy ===")
    for field, acc in sorted(agg.items(), key=lambda kv: kv[1]):
        marker = "🔑" if field in CRITICAL_FIELDS else "  "
        print(f"  {marker} {field:25} {acc * 100:5.1f}%")
    print(f"\nOverall: {result['overall'] * 100:.1f}%")

    # All critical fields must be ≥ 90%
    for field, acc in crit.items():
        assert acc >= 0.90, f"Critical field '{field}' accuracy {acc:.2%} < 90%"

    # Overall accuracy ≥ 85% (allows some noise on non-critical fields)
    assert result["overall"] >= 0.85, (
        f"Overall accuracy {result['overall']:.2%} < 85%"
    )


@pytest.mark.slow
@requires_ollama
def test_e2e_5_invoices_smoke(tmp_path: Path):
    """Quick 5-invoice smoke test (still slow ~2 min).

    Guards against gross regressions. Higher tolerance than full E2E.
    """
    result = _run_benchmark(tmp_path, count=5, seed=7)

    assert len(result["per_record"]) == 5
    # Loose threshold for small sample
    assert result["overall"] >= 0.75, (
        f"Smoke test overall {result['overall']:.2%} < 75%"
    )


@pytest.mark.slow
@requires_ollama
def test_e2e_determinism(tmp_path: Path):
    """Same seed → same ground truth. Predictions should be similar too.

    Not testing exact LLM equality (temperature 0.0 isn't 100% deterministic
    across runs on all hardware), but field accuracy should be stable.
    """
    r1 = _run_benchmark(tmp_path / "run1", count=3, seed=123)
    r2 = _run_benchmark(tmp_path / "run2", count=3, seed=123)

    # Ground truth should be byte-identical between runs
    gt1 = sorted((tmp_path / "run1" / "sim" / "ground_truth").glob("*.json"))
    gt2 = sorted((tmp_path / "run2" / "sim" / "ground_truth").glob("*.json"))
    assert len(gt1) == len(gt2) == 3
    for f1, f2 in zip(gt1, gt2):
        assert f1.read_text(encoding="utf-8") == f2.read_text(encoding="utf-8")

    # Accuracy should be within 15 percentage points between runs
    diff = abs(r1["overall"] - r2["overall"])
    assert diff <= 0.15, (
        f"Accuracy unstable between runs: {r1['overall']:.1%} vs {r2['overall']:.1%}"
    )