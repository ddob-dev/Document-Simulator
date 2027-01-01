"""LLM-based document extraction using LangChain + Ollama (Qwen 2.5)."""

from __future__ import annotations

import json
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Union
import re

from loguru import logger
from pydantic import ValidationError

from invoicebot.models import (
    Contract,
    CreditNote,
    DeliveryNote,
    Invoice,
    ProformaInvoice,
    PurchaseOrder,
    Quote,
    Receipt,
)

try:
    from langchain_core.messages import HumanMessage, SystemMessage
    from langchain_ollama import ChatOllama
except ImportError:  # pragma: no cover
    ChatOllama = None  # type: ignore
    HumanMessage = None  # type: ignore
    SystemMessage = None  # type: ignore


# ---------------------------------------------------------------- exceptions


class LLMExtractionError(Exception):
    """Raised when LLM extraction fails after all retries."""


class OllamaUnavailableError(LLMExtractionError):
    """Raised when Ollama is not reachable."""


# ---------------------------------------------------------------- result types


@dataclass
class LLMResult:
    """Result of invoice extraction (backwards-compat)."""

    invoice: Invoice
    raw_response: str
    model: str
    prompt_version: str
    duration_ms: int
    retries: int
    fallback_used: bool
    temperature: float


@dataclass
class ContractResult:
    """Result of contract extraction (backwards-compat)."""

    contract: Contract
    raw_response: str
    model: str
    prompt_version: str
    duration_ms: int
    retries: int
    fallback_used: bool
    temperature: float


Document = Union[Invoice, Contract, Quote, Receipt, CreditNote]
DocType = Literal[
    "invoice",
    "contract",
    "quote",
    "receipt",
    "credit_note",
    "purchase_order",
    "delivery_note",
    "proforma_invoice",
]


@dataclass
class DocumentResult:
    """Unified result of document extraction (v1.3)."""

    document: Document
    doc_type: DocType
    raw_response: str
    model: str
    prompt_version: str
    duration_ms: int
    retries: int
    fallback_used: bool
    temperature: float


# ---------------------------------------------------------------- helpers


_SYSTEM_PROMPT_INVOICE = (
    "You are a precise invoice data extraction assistant. "
    "Always return ONLY a valid JSON object, without extra text."
)

_SYSTEM_PROMPT_CONTRACT = (
    "You are a precise contract data extraction assistant. "
    "Always return ONLY a valid JSON object, without extra text."
)

_SYSTEM_PROMPT_QUOTE = (
    "You are a precise quote data extraction assistant. "
    "Always return ONLY a valid JSON object, without extra text."
)

_SYSTEM_PROMPT_RECEIPT = (
    "You are a precise receipt data extraction assistant. "
    "Always return ONLY a valid JSON object, without extra text."
)

_SYSTEM_PROMPT_CREDIT_NOTE = (
    "You are a precise credit note data extraction assistant. "
    "Always return ONLY a valid JSON object, without extra text."
)

_SYSTEM_PROMPT_PURCHASE_ORDER = (
    "You are a precise purchase order data extraction assistant. "
    "Always return ONLY a valid JSON object, without extra text."
)

_SYSTEM_PROMPT_DELIVERY_NOTE = (
    "You are a precise delivery note data extraction assistant. "
    "Always return ONLY a valid JSON object, without extra text."
)

_SYSTEM_PROMPT_PROFORMA_INVOICE = (
    "You are a precise pro-forma invoice data extraction assistant. "
    "Always return ONLY a valid JSON object, without extra text."
)

# Backwards compat – default used by legacy callers
_SYSTEM_PROMPT = _SYSTEM_PROMPT_INVOICE

# v1.5: generic system prompt for custom types
_SYSTEM_PROMPT_GENERIC = (
    "You are a precise document data extraction assistant. "
    "Always return ONLY a valid JSON object, without extra text."
)

# Default keep_alive extended to 30 minutes so the model stays
# loaded throughout a batch run (feature A', v1.1).
DEFAULT_KEEP_ALIVE = "30m"

# --- per-doc-type registries (v1.3) ---

_MODEL_BY_TYPE: dict[str, type] = {
    "invoice": Invoice,
    "contract": Contract,
    "quote": Quote,
    "receipt": Receipt,
    "credit_note": CreditNote,
    "purchase_order": PurchaseOrder,
    "delivery_note": DeliveryNote,
    "proforma_invoice": ProformaInvoice,
}

_SYSTEM_PROMPT_BY_TYPE: dict[str, str] = {
    "invoice": _SYSTEM_PROMPT_INVOICE,
    "contract": _SYSTEM_PROMPT_CONTRACT,
    "quote": _SYSTEM_PROMPT_QUOTE,
    "receipt": _SYSTEM_PROMPT_RECEIPT,
    "credit_note": _SYSTEM_PROMPT_CREDIT_NOTE,
    "purchase_order": _SYSTEM_PROMPT_PURCHASE_ORDER,
    "delivery_note": _SYSTEM_PROMPT_DELIVERY_NOTE,
    "proforma_invoice": _SYSTEM_PROMPT_PROFORMA_INVOICE,
}

_NUMBER_FIELD_BY_TYPE: dict[str, str] = {
    "invoice": "invoice_number",
    "contract": "contract_number",
    "quote": "quote_number",
    "receipt": "receipt_number",
    "credit_note": "credit_number",
    "purchase_order": "po_number",
    "delivery_note": "dn_number",
    "proforma_invoice": "proforma_number",
}


def _load_prompt(path: Path) -> str:
    if not path.exists():
        raise LLMExtractionError(f"Prompt file not found: {path}")
    return path.read_text(encoding="utf-8")


def _extract_json_object(text: str) -> dict:
    """Extract a JSON object from a possibly-wrapped LLM response."""
    text = text.strip()

    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].strip().startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines)

    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError(f"No JSON object found in response: {text[:200]!r}")

    return json.loads(text[start : end + 1])


def _call_llm(llm, system_prompt: str, user_prompt: str) -> str:
    """Invoke the LLM and return raw content as string."""
    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=user_prompt),
    ]
    response = llm.invoke(messages)
    return getattr(response, "content", None) or str(response)


# v1.5: match any {<word>_text} placeholder (built-in + custom)
_TEXT_PLACEHOLDER_RE = re.compile(r"\{\w+_text\}")


def _render_prompt(template: str, text: str) -> str:
    """Substitute any {<anything>_text} placeholder with the text.

    Handles built-in placeholders ({invoice_text}, {contract_text}, ...)
    AND custom type placeholders ({expense_report_text}, {time_sheet_text}, ...)
    without needing to know them in advance.
    """
    result = _TEXT_PLACEHOLDER_RE.sub(lambda _: text, template)
    result = result.replace("{text}", text)  # generic fallback
    return result


# ---------------------------------------------------------------- LLM factory


def create_llm(
    *,
    base_url: str = "http://localhost:11434",
    model: str = "qwen2.5:7b",
    temperature: float = 0.0,
    num_ctx: int = 8192,
    timeout_s: int = 120,
    keep_alive: str = DEFAULT_KEEP_ALIVE,
    format_schema: dict | None = None,
):
    """Create a ChatOllama instance.

    Args:
        format_schema: Optional JSON schema dict for structured output.
            If provided, Ollama constrains the output to match this schema,
            preventing fabrication. If None, uses generic JSON mode.
    """
    if ChatOllama is None:
        raise LLMExtractionError(
            "langchain-ollama not installed. Run: pip install langchain-ollama"
        )
    fmt = format_schema if format_schema is not None else "json"
    return ChatOllama(
        model=model,
        base_url=base_url,
        temperature=temperature,
        num_ctx=num_ctx,
        format=fmt,
        timeout=timeout_s,
        keep_alive=keep_alive,
    )


def warm_up_llm(llm) -> int:
    """Send a tiny request to load the model into memory.

    Returns the warm-up duration in milliseconds.
    Non-fatal: returns 0 on failure.
    """
    start = time.monotonic()
    try:
        llm.invoke([HumanMessage(content="OK")])
    except Exception as exc:
        logger.debug("Warm-up request failed (non-fatal): {}", exc)
        return 0
    return int((time.monotonic() - start) * 1000)


# ---------------------------------------------------------------- public API


def is_ollama_available(base_url: str = "http://localhost:11434", timeout_s: int = 2) -> bool:
    """Return True if Ollama responds to /api/tags."""
    try:
        url = f"{base_url.rstrip('/')}/api/tags"
        with urllib.request.urlopen(url, timeout=timeout_s) as resp:
            return 200 <= resp.status < 300
    except Exception:
        return False


def has_model(
    model: str,
    base_url: str = "http://localhost:11434",
    timeout_s: int = 2,
) -> bool:
    """Return True if the given model name is present in Ollama."""
    try:
        url = f"{base_url.rstrip('/')}/api/tags"
        with urllib.request.urlopen(url, timeout=timeout_s) as resp:
            data = json.loads(resp.read())
        names = [m.get("name", "") for m in data.get("models", [])]
        base = model.split(":")[0]
        return any(n == model or n.startswith(base) for n in names)
    except Exception:
        return False

# ---------------------------------------------------------------- v1.5 helpers


def _resolve_model_class(doc_type: str):
    """Resolve the Pydantic model class for a doc_type (built-in or custom)."""
    if doc_type in _MODEL_BY_TYPE:
        return _MODEL_BY_TYPE[doc_type]
    try:
        from invoicebot.models.registry import get_registry
        spec = get_registry().get(doc_type)
        if spec.model_class is None:
            raise LLMExtractionError(f"doc_type {doc_type!r} has no model_class")
        return spec.model_class
    except KeyError as exc:
        raise LLMExtractionError(
            f"Unknown doc_type: {doc_type!r}. "
            f"Known: {sorted(_MODEL_BY_TYPE.keys())}"
        ) from exc


def _resolve_prompt_paths(doc_type: str, prompt_path=None, fallback_prompt_path=None):
    """Resolve prompt paths for built-in or custom doc_type."""
    if prompt_path is not None and fallback_prompt_path is not None:
        return prompt_path, fallback_prompt_path

    # Built-in defaults
    if doc_type in _MODEL_BY_TYPE:
        if prompt_path is None:
            prompt_path = Path(f"config/prompts/{doc_type}_v1.0.txt")
        if fallback_prompt_path is None:
            fallback_prompt_path = Path(f"config/prompts/{doc_type}_simple.txt")
        return prompt_path, fallback_prompt_path

    # Custom type: use registry
    try:
        from invoicebot.models.registry import get_registry
        spec = get_registry().get(doc_type)
        if prompt_path is None:
            prompt_path = spec.prompt_path
        if fallback_prompt_path is None:
            fallback_prompt_path = spec.fallback_prompt_path
    except Exception:
        # Fallback
        if prompt_path is None:
            prompt_path = Path(f"config/prompts/{doc_type}_v1.0.txt")
        if fallback_prompt_path is None:
            fallback_prompt_path = Path(f"config/prompts/{doc_type}_simple.txt")
    return prompt_path, fallback_prompt_path


def _resolve_system_prompt(doc_type: str) -> str:
    """Resolve system prompt for a doc_type (built-in or custom)."""
    if doc_type in _SYSTEM_PROMPT_BY_TYPE:
        return _SYSTEM_PROMPT_BY_TYPE[doc_type]
    return _SYSTEM_PROMPT_GENERIC


def _resolve_number_field(doc_type: str) -> str:
    """Resolve the number field name for a doc_type."""
    if doc_type in _NUMBER_FIELD_BY_TYPE:
        return _NUMBER_FIELD_BY_TYPE[doc_type]
    try:
        from invoicebot.models.registry import get_registry
        return get_registry().get(doc_type).number_field
    except Exception:
        return ""

# ---------------------------------------------------------------- unified extraction


def extract_document(
    text: str,
    doc_type: DocType,
    *,
    base_url: str = "http://localhost:11434",
    model: str = "qwen2.5:7b",
    temperature: float = 0.0,
    num_ctx: int = 8192,
    timeout_s: int = 120,
    keep_alive: str = DEFAULT_KEEP_ALIVE,
    prompt_path: Path | None = None,
    fallback_prompt_path: Path | None = None,
    min_text_chars: int = 50,
    llm=None,
) -> DocumentResult:
    """Extract a structured document from raw text via LLM.

    Args:
        text: Raw document text (from PDF extraction or OCR).
        doc_type: One of: invoice, contract, quote, receipt, credit_note.
        base_url, model, temperature, num_ctx, timeout_s, keep_alive:
            Ollama connection / generation parameters. Ignored if ``llm``
            is provided (the instance's own settings are used).
        prompt_path: Main prompt template. If None, resolves to
            ``config/prompts/{doc_type}_v1.0.txt``.
        fallback_prompt_path: Fallback prompt template. If None, resolves
            to ``config/prompts/{doc_type}_simple.txt``.
        min_text_chars: Reject input shorter than this.
        llm: Optional pre-built ChatOllama instance to reuse across
            documents (feature A'). If provided, its keep_alive and other
            settings apply.

    Strategy:
      1. Main prompt @ temperature (default 0.0)
      2. Main prompt @ temperature 0.1 (retry)
      3. Fallback prompt @ temperature 0.0 (if available)

    Raises:
        OllamaUnavailableError: if the Ollama endpoint is unreachable.
        LLMExtractionError: on any other failure.
    """
    #if doc_type not in _MODEL_BY_TYPE:
    #    raise LLMExtractionError(
    #        f"Unknown doc_type: {doc_type!r}. "
    #        f"Valid: {sorted(_MODEL_BY_TYPE.keys())}"
    #    )

    if ChatOllama is None:
        raise LLMExtractionError(
            "langchain-ollama not installed. Run: pip install langchain-ollama"
        )

    if not text or len(text.strip()) < min_text_chars:
        raise LLMExtractionError(
            f"Input text too short for LLM: {len(text) if text else 0} chars "
            f"(min {min_text_chars})"
        )

    if llm is None:
        if not is_ollama_available(base_url):
            raise OllamaUnavailableError(
                f"Ollama not reachable at {base_url}. Start it with 'ollama serve'."
            )

    # Resolve model, prompt paths, system prompt, number field via registry
    model_class = _resolve_model_class(doc_type)
    prompt_path, fallback_prompt_path = _resolve_prompt_paths(
        doc_type, prompt_path, fallback_prompt_path,
    )
    system_prompt = _resolve_system_prompt(doc_type)
    number_field = _resolve_number_field(doc_type)

    main_prompt = _load_prompt(prompt_path)
    fallback_prompt: str | None = None
    if fallback_prompt_path.exists():
        fallback_prompt = _load_prompt(fallback_prompt_path)

    def _build(attempt_temp: float):
        schema = model_class.model_json_schema()
        if llm is not None:
            current = getattr(llm, "temperature", None)
            if current is not None and float(current) == float(attempt_temp):
                return llm
            try:
                return llm.model_copy(update={"temperature": attempt_temp})
            except Exception:
                return create_llm(
                    base_url=base_url, model=model, temperature=attempt_temp,
                    num_ctx=num_ctx, timeout_s=timeout_s, keep_alive=keep_alive,
                    format_schema=schema,
                )
        return create_llm(
            base_url=base_url, model=model, temperature=attempt_temp,
            num_ctx=num_ctx, timeout_s=timeout_s, keep_alive=keep_alive,
            format_schema=schema,
        )

    attempts: list[tuple[str, str, float, bool]] = [
        ("main",       main_prompt,    temperature, False),
        ("main-retry", main_prompt,    0.1,         False),
    ]
    if fallback_prompt:
        attempts.append(("fallback", fallback_prompt, 0.0, True))

    last_error: Exception | None = None
    raw_response = ""
    model_name = model if llm is None else getattr(llm, "model", model)

    for retries, (label, template, temp, is_fallback) in enumerate(attempts):
        try:
            attempt_llm = _build(temp)
            user_prompt = _render_prompt(template, text)
            logger.debug(
                "LLM {} attempt: {} (temp={}, model={})",
                doc_type, label, temp, model_name,
            )

            start = time.monotonic()
            raw_response = _call_llm(attempt_llm, system_prompt, user_prompt)
            duration_ms = int((time.monotonic() - start) * 1000)

            data = _extract_json_object(raw_response)
            document = model_class(**data)

            log_id = getattr(document, number_field, "?") or "?"

            logger.info(
                "LLM extraction OK ({}, {}): {}={}, {} ms",
                label, model_name, doc_type, log_id, duration_ms,
            )

            return DocumentResult(
                document=document,
                doc_type=doc_type,
                raw_response=raw_response,
                model=model_name,
                prompt_version=prompt_path.stem + (
                    "_fallback" if is_fallback else ""
                ),
                duration_ms=duration_ms,
                retries=retries,
                fallback_used=is_fallback,
                temperature=temp,
            )

        except (json.JSONDecodeError, ValueError, ValidationError) as exc:
            last_error = exc
            logger.warning(
                "LLM {} attempt {} failed (parse/validate): {}",
                doc_type, label, exc,
            )
            continue
        except Exception as exc:
            last_error = exc
            logger.warning(
                "LLM {} attempt {} failed (unexpected): {}: {}",
                doc_type, label, type(exc).__name__, exc,
            )
            continue

    raise LLMExtractionError(
        f"{doc_type.replace('_', ' ').title()} LLM extraction failed after "
        f"{len(attempts)} attempts. "
        f"Last error: {type(last_error).__name__}: {last_error}"
    )


# ---------------------------------------------------------------- backwards-compat wrappers


def extract_invoice(
    text: str,
    *,
    base_url: str = "http://localhost:11434",
    model: str = "qwen2.5:7b",
    temperature: float = 0.0,
    num_ctx: int = 8192,
    timeout_s: int = 120,
    keep_alive: str = DEFAULT_KEEP_ALIVE,
    prompt_path: Path = Path("config/prompts/invoice_v1.0.txt"),
    fallback_prompt_path: Path = Path("config/prompts/invoice_simple.txt"),
    min_text_chars: int = 50,
    llm=None,
) -> LLMResult:
    """Extract an Invoice from raw text using an Ollama-hosted LLM.

    Thin wrapper around ``extract_document(text, "invoice", ...)``.
    Signature and return type are unchanged from v1.2 – fully
    backwards-compatible.

    See ``extract_document`` for parameter details.
    """
    result = extract_document(
        text, "invoice",
        base_url=base_url, model=model, temperature=temperature,
        num_ctx=num_ctx, timeout_s=timeout_s, keep_alive=keep_alive,
        prompt_path=prompt_path, fallback_prompt_path=fallback_prompt_path,
        min_text_chars=min_text_chars, llm=llm,
    )
    return LLMResult(
        invoice=result.document,  # type: ignore[arg-type]
        raw_response=result.raw_response,
        model=result.model,
        prompt_version=result.prompt_version,
        duration_ms=result.duration_ms,
        retries=result.retries,
        fallback_used=result.fallback_used,
        temperature=result.temperature,
    )


def extract_contract(
    text: str,
    *,
    base_url: str = "http://localhost:11434",
    model: str = "qwen2.5:7b",
    temperature: float = 0.0,
    num_ctx: int = 8192,
    timeout_s: int = 120,
    keep_alive: str = DEFAULT_KEEP_ALIVE,
    prompt_path: Path = Path("config/prompts/contract_v1.0.txt"),
    fallback_prompt_path: Path = Path("config/prompts/contract_simple.txt"),
    min_text_chars: int = 50,
    llm=None,
) -> ContractResult:
    """Extract a Contract from raw text using an Ollama-hosted LLM.

    Thin wrapper around ``extract_document(text, "contract", ...)``.
    Signature and return type are unchanged from v1.2 – fully
    backwards-compatible.

    See ``extract_document`` for parameter details.
    """
    result = extract_document(
        text, "contract",
        base_url=base_url, model=model, temperature=temperature,
        num_ctx=num_ctx, timeout_s=timeout_s, keep_alive=keep_alive,
        prompt_path=prompt_path, fallback_prompt_path=fallback_prompt_path,
        min_text_chars=min_text_chars, llm=llm,
    )
    return ContractResult(
        contract=result.document,  # type: ignore[arg-type]
        raw_response=result.raw_response,
        model=result.model,
        prompt_version=result.prompt_version,
        duration_ms=result.duration_ms,
        retries=result.retries,
        fallback_used=result.fallback_used,
        temperature=result.temperature,
    )
