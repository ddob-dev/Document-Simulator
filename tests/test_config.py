"""Tests for invoicebot.config."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from invoicebot.config import AppConfig, reload_config


# ---------------------------------------------------------------- fixtures


@pytest.fixture(autouse=True)
def _reset_config_cache():
    """Clear lru_cache after each test."""
    yield
    reload_config()


@pytest.fixture()
def clean_env(tmp_path: Path, monkeypatch):
    """Isolate test from project's config.yaml and .env.

    - Changes CWD to an empty temp dir (so config/config.yaml and .env
      from project root are NOT loaded)
    - Removes all SMARTDOC_* env vars (so previous tests don't leak)
    """
    monkeypatch.chdir(tmp_path)
    for key in list(os.environ):
        if key.startswith("SMARTDOC_"):
            monkeypatch.delenv(key, raising=False)
    return tmp_path


# ---------------------------------------------------------------- tests


def test_defaults(clean_env):
    """Verify true Pydantic defaults – no files, no env vars."""
    cfg = AppConfig()
    assert cfg.ollama.model == "qwen2.5:7b"
    assert cfg.ollama.base_url == "http://localhost:11434"
    assert cfg.ollama.temperature == 0.0
    assert cfg.ocr.languages == "slv+eng"
    assert cfg.pdf.min_text_chars_for_digital == 100
    assert cfg.validation.confidence_threshold_review == 0.7
    assert cfg.export.csv_delimiter == ";"
    assert cfg.export.csv_encoding == "utf-8-sig"
    assert cfg.simulator.templates == ["A", "B", "C"]


def test_yaml_loads_when_present(clean_env):
    """config/config.yaml is picked up when present."""
    (clean_env / "config").mkdir()
    (clean_env / "config" / "config.yaml").write_text(
        "ollama:\n  model: custom-model\nocr:\n  dpi: 200\n",
        encoding="utf-8",
    )

    cfg = AppConfig()
    assert cfg.ollama.model == "custom-model"
    assert cfg.ocr.dpi == 200


def test_env_overrides_yaml(clean_env, monkeypatch):
    """Environment variables override YAML."""
    (clean_env / "config").mkdir()
    (clean_env / "config" / "config.yaml").write_text(
        "ollama:\n  model: from-yaml\n", encoding="utf-8",
    )
    monkeypatch.setenv("SMARTDOC_OLLAMA__MODEL", "from-env")

    cfg = AppConfig()
    assert cfg.ollama.model == "from-env"


def test_dotenv_loaded(clean_env):
    """.env file in CWD is loaded."""
    (clean_env / ".env").write_text(
        "SMARTDOC_OLLAMA__MODEL=from-dotenv\n", encoding="utf-8",
    )

    cfg = AppConfig()
    assert cfg.ollama.model == "from-dotenv"


def test_missing_yaml_uses_defaults(clean_env):
    """No config.yaml → defaults kick in."""
    cfg = AppConfig()
    assert cfg.ollama.model == "qwen2.5:7b"


def test_nested_fields_parsed(clean_env):
    """Nested YAML structure maps to nested Pydantic models."""
    (clean_env / "config").mkdir()
    (clean_env / "config" / "config.yaml").write_text(
        """
ollama:
  model: my-model
  temperature: 0.3
export:
  csv_delimiter: ","
""",
        encoding="utf-8",
    )

    cfg = AppConfig()
    assert cfg.ollama.model == "my-model"
    assert cfg.ollama.temperature == 0.3
    assert cfg.export.csv_delimiter == ","