"""Write manifest.json describing a batch of generated invoices."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path


def write_manifest(
    path: Path,
    entries: list[dict],
    seed: int,
    version: str,
    with_scans: bool,
) -> None:
    payload = {
        "generator": "invoicebot.simulator",
        "generator_version": version,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "seed": seed,
        "with_scans": with_scans,
        "count": len(entries),
        "entries": entries,
    }
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )