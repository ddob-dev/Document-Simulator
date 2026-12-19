"""Extractors for PDF text, OCR and LLM-based extraction."""

from .llm_extractor import (
    ContractResult,
    LLMExtractionError,
    LLMResult,
    OllamaUnavailableError,
    create_llm,
    extract_contract,
    extract_invoice,
    has_model,
    is_ollama_available,
    warm_up_llm,
)
from .doc_classifier import classify_document
from .ocr import OCRError, OCRResult, extract_text as extract_text_ocr
from .pdf_text import (
    PDFExtractionError,
    PDFTextResult,
    extract_text as extract_text_pdf,
)

extract_text = extract_text_pdf  # default digital extraction

__all__ = [
    # digital PDF
    "extract_text",
    "extract_text_pdf",
    "PDFTextResult",
    "PDFExtractionError",
    # OCR
    "extract_text_ocr",
    "OCRResult",
    "OCRError",
    # LLM
    "extract_invoice",
    "LLMResult",
    "extract_contract",
    "ContractResult",
    "LLMExtractionError",
    "OllamaUnavailableError",
    "is_ollama_available",
    "has_model",
    "create_llm",
    "warm_up_llm",
    # classifier
    "classify_document",
]
