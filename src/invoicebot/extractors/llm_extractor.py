"""LLM-based invoice extraction using LangChain + Ollama (Qwen 2.5)."""

from __future__ import annotations

import json
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from loguru import logger
from pydantic import ValidationError

from invoicebot.models import Contract, Invoice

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


# ---------------------------------------------------------------- result type


@dataclass
class LLMResult:
    invoice: Invoice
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

# Backwards compat – default used by legacy callers
_SYSTEM_PROMPT = _SYSTEM_PROMPT_INVOICE

# Default keep_alive extended to 30 minutes so the model stays
# loaded throughout a batch run (feature A', v1.1).
DEFAULT_KEEP_ALIVE = "30m"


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

# placeholder set from v1.3.3
def _render_prompt(template: str, text: str) -> str:
    """Substitute the text placeholder for any doc_type.

    Supports all per-type placeholders plus a generic ``{text}``:

        {invoice_text}      – invoice prompt
        {contract_text}     – contract prompt
        {quote_text}        – quote prompt
        {receipt_text}      – receipt prompt
        {credit_note_text}  – credit note prompt
        {text}              – generic (fallback for custom prompts)

    If the template contains none of these placeholders, it is returned
    unchanged (a warning is logged by the caller if this happens on a
    built-in prompt).
    """
    for placeholder in (
        "{invoice_text}",
        "{contract_text}",
        "{quote_text}",
        "{receipt_text}",
        "{credit_note_text}",
        "{text}",
    ):
        template = template.replace(placeholder, text)
    return template


# ---------------------------------------------------------------- LLM factory


def create_llm(
    *,
    base_url: str = "http://localhost:11434",
    model: str = "qwen2.5:7b",
    temperature: float = 0.0,
    num_ctx: int = 8192,
    timeout_s: int = 120,
    keep_alive: str = DEFAULT_KEEP_ALIVE,
    format_schema: dict | None = None,   # ← NEW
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

    Args:
        text: Raw invoice text.
        base_url, model, temperature, num_ctx, timeout_s, keep_alive:
            Ollama connection / generation parameters. Ignored if ``llm``
            is provided (the instance's own settings are used).
        prompt_path: Path to the main prompt template.
        fallback_prompt_path: Path to the fallback prompt template.
        min_text_chars: Reject input shorter than this.
        llm: Optional pre-built ChatOllama instance to reuse across
            documents (feature A'). If provided, its keep_alive and other
            settings apply. Temperature retries use ``llm.bind(temperature=...)``.

    Strategy:
      1. Main prompt @ temperature (default 0.0)
      2. Main prompt @ temperature 0.1 (retry)
      3. Fallback prompt @ temperature 0.0 (if available)

    Raises:
        OllamaUnavailableError: if the Ollama endpoint is unreachable.
        LLMExtractionError: on any other failure.
    """
    if ChatOllama is None:
        raise LLMExtractionError(
            "langchain-ollama not installed. Run: pip install langchain-ollama"
        )

    if not text or len(text.strip()) < min_text_chars:
        raise LLMExtractionError(
            f"Input text too short for LLM: {len(text) if text else 0} chars "
            f"(min {min_text_chars})"
        )

    # Pre-flight: skip when a pre-built llm is supplied (caller already checked)
    if llm is None:
        if not is_ollama_available(base_url):
            raise OllamaUnavailableError(
                f"Ollama not reachable at {base_url}. Start it with 'ollama serve'."
            )

    main_prompt = _load_prompt(prompt_path)
    fallback_prompt: str | None = None
    if fallback_prompt_path.exists():
        fallback_prompt = _load_prompt(fallback_prompt_path)

    def _build(attempt_temp: float):
        """Return an LLM instance for this attempt."""
        schema = Invoice.model_json_schema()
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

    # Build the attempt schedule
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
            logger.debug("LLM attempt: {} (temp={}, model={})", label, temp, model_name)

            start = time.monotonic()
            raw_response = _call_llm(attempt_llm, _SYSTEM_PROMPT_INVOICE, user_prompt)
            duration_ms = int((time.monotonic() - start) * 1000)

            data = _extract_json_object(raw_response)
            invoice = Invoice(**data)

            logger.info(
                "LLM extraction OK ({}, {}): invoice={}, gross={}, {} ms",
                label, model_name, invoice.invoice_number,
                invoice.amount_gross, duration_ms,
            )

            return LLMResult(
                invoice=invoice,
                raw_response=raw_response,
                model=model_name,
                prompt_version=prompt_path.stem + ("_fallback" if is_fallback else ""),
                duration_ms=duration_ms,
                retries=retries,
                fallback_used=is_fallback,
                temperature=temp,
            )

        except (json.JSONDecodeError, ValueError, ValidationError) as exc:
            last_error = exc
            logger.warning("LLM attempt {} failed (parse/validate): {}", label, exc)
            continue
        except Exception as exc:
            last_error = exc
            logger.warning(
                "LLM attempt {} failed (unexpected): {}: {}",
                label, type(exc).__name__, exc,
            )
            continue

    raise LLMExtractionError(
        f"LLM extraction failed after {len(attempts)} attempts. "
        f"Last error: {type(last_error).__name__}: {last_error}"
    )



# ---------------------------------------------------------------- contract extraction


@dataclass
class ContractResult:
    """Result of contract extraction (mirror of LLMResult)."""

    contract: Contract
    raw_response: str
    model: str
    prompt_version: str
    duration_ms: int
    retries: int
    fallback_used: bool
    temperature: float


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

    Mirrors ``extract_invoice`` but parses into ``Contract`` and uses
    contract prompts (``contract_v1.0.txt`` + ``contract_simple.txt``).
    Same retry strategy (temp 0.0 → 0.1 → fallback prompt).
    """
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

    main_prompt = _load_prompt(prompt_path)
    fallback_prompt: str | None = None
    if fallback_prompt_path.exists():
        fallback_prompt = _load_prompt(fallback_prompt_path)

    def _build(attempt_temp: float):
        schema = Contract.model_json_schema()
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
                "LLM contract attempt: {} (temp={}, model={})",
                label, temp, model_name,
            )

            start = time.monotonic()
            raw_response = _call_llm(attempt_llm, _SYSTEM_PROMPT_CONTRACT, user_prompt)
            duration_ms = int((time.monotonic() - start) * 1000)

            data = _extract_json_object(raw_response)
            contract = Contract(**data)

            logger.info(
                "LLM extraction OK ({}, {}): contract={}, value={}, {} ms",
                label, model_name,
                contract.contract_number, contract.contract_value, duration_ms,
            )

            return ContractResult(
                contract=contract,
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
                "LLM contract attempt {} failed (parse/validate): {}", label, exc
            )
            continue
        except Exception as exc:
            last_error = exc
            logger.warning(
                "LLM contract attempt {} failed (unexpected): {}: {}",
                label, type(exc).__name__, exc,
            )
            continue

    raise LLMExtractionError(
        f"Contract LLM extraction failed after {len(attempts)} attempts. "
        f"Last error: {type(last_error).__name__}: {last_error}"
    )
