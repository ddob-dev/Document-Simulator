"""Application configuration: YAML + .env + env vars."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, Field
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    YamlConfigSettingsSource,
)


# ------------------------------------------------------------------ subsections

# this was updated on M6
class OllamaConfig(BaseModel):
    base_url: str = "http://localhost:11434"
    model: str = "qwen2.5:7b"
    temperature: float = 0.0
    timeout_s: int = 120
    num_ctx: int = 8192
    prompt_path: Path = Path("config/prompts/invoice_v1.0.txt")
    fallback_prompt_path: Path = Path("config/prompts/invoice_simple.txt")
    min_text_chars: int = 50


class OCRConfig(BaseModel):
    tesseract_cmd: str | None = None
    languages: str = "slv+eng"
    dpi: int = 300
    psm: int = 6


class PDFConfig(BaseModel):
    min_text_chars_for_digital: int = 100


class ValidationConfig(BaseModel):
    confidence_threshold_review: float = 0.7
    amount_tolerance: float = 0.01


class ExportConfig(BaseModel):
    excel_dir: Path = Path("output")
    csv_dir: Path = Path("output")
    csv_delimiter: str = ";"
    csv_encoding: str = "utf-8-sig"


class LoggingConfig(BaseModel):
    level: str = "INFO"
    file: Path = Path("logs/smartdoc.log")
    rotation_mb: int = 10
    retention_days: int = 30


class SimulatorConfig(BaseModel):
    default_count: int = 50
    default_seed: int = 42
    fonts_dir: Path = Path("config/fonts")
    templates: list[str] = Field(default_factory=lambda: ["A", "B", "C"])

# new custom class
class CustomTypesConfig(BaseModel):
    folder: Path = Path("config/custom_types")
    enabled: bool = True

# new class for IMAP
class IMAPConfig(BaseModel):
    host: str = "imap.gmail.com"
    port: int = 993
    user: str = ""
    password_env: str = "SMARTDOC_IMAP__PASSWORD"
    folder: str = "INBOX"
    processed_folder: str = "Processed"
    filter_from: list[str] = Field(default_factory=list)
    filter_subject_contains: list[str] = Field(
        default_factory=lambda: ["invoice", "račun", "rechnung"]
    )
    mark_as_read: bool = True

# new class for GSHEET (invoice, contract, quote, receipt, credit note, purchase order, delivery note, proforma invoice)
class GSheetsConfig(BaseModel):
    credentials_path: Path = Path("config/gsheets_service_account.json")
    spreadsheet_id: str = ""
    worksheet_invoices: str = "Invoices"
    worksheet_lines: str = "Line Items"
    worksheet_contracts: str = "Contracts"
    worksheet_contract_items: str = "Contract Items"
    worksheet_quotes: str = "Quotes"
    worksheet_quote_items: str = "Quote Items"
    worksheet_receipts: str = "Receipts"
    worksheet_credit_notes: str = "Credit Notes"
    worksheet_credit_note_items: str = "Credit Note Items"
    # v1.4
    worksheet_purchase_orders: str = "Purchase Orders"
    worksheet_purchase_order_items: str = "PO Items"
    worksheet_delivery_notes: str = "Delivery Notes"
    worksheet_delivery_note_items: str = "DN Items"
    worksheet_proforma_invoices: str = "Pro-forma Invoices"
    worksheet_proforma_invoice_items: str = "PF Items"
    
# ------------------------------------------------------------------ root config


class AppConfig(BaseSettings):
    """Root application config.

    Precedence (highest → lowest):
      1. explicit constructor arguments
      2. environment variables (SMARTDOC_<SECTION>__<FIELD>)
      3. `.env` file
      4. `config/config.yaml`
      5. defaults below
    """

    model_config = SettingsConfigDict(
        env_prefix="SMARTDOC_",
        env_nested_delimiter="__",
        env_file=".env",
        env_file_encoding="utf-8",
        yaml_file="config/config.yaml",
        yaml_file_encoding="utf-8",
        extra="ignore",
    )

    ollama: OllamaConfig = Field(default_factory=OllamaConfig)
    ocr: OCRConfig = Field(default_factory=OCRConfig)
    pdf: PDFConfig = Field(default_factory=PDFConfig)
    validation: ValidationConfig = Field(default_factory=ValidationConfig)
    export: ExportConfig = Field(default_factory=ExportConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)
    simulator: SimulatorConfig = Field(default_factory=SimulatorConfig)
    custom_types: CustomTypesConfig = Field(default_factory=CustomTypesConfig)      # custom types
    imap: IMAPConfig = Field(default_factory=IMAPConfig)
    gsheets: GSheetsConfig = Field(default_factory=GSheetsConfig)

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (
            init_settings,
            env_settings,
            dotenv_settings,
            YamlConfigSettingsSource(settings_cls),
        )


@lru_cache(maxsize=1)
def get_config() -> AppConfig:
    """Return the singleton application config."""
    return AppConfig()


def reload_config() -> AppConfig:
    """Force reload from disk (useful in tests)."""
    get_config.cache_clear()
    return get_config()
