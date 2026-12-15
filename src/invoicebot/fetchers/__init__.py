"""IMAP email fetching."""

from .imap_fetcher import FetchError, FetchResult, fetch_invoices

__all__ = ["fetch_invoices", "FetchResult", "FetchError"]