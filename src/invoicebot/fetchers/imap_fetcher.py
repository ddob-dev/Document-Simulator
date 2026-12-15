"""IMAP invoice fetcher using imap-tools.

Downloads PDF attachments from an IMAP folder into ``inbox/``, with
idempotency via SHA-256 of the PDF content (matches the pipeline doc_id).
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, field
from pathlib import Path

from loguru import logger

# imap-tools is optional at import time so tests can run without it.
try:
    from imap_tools import A, MailBox
    try:
        from imap_tools import OR as _IMAP_OR
    except ImportError:  # very old imap-tools
        _IMAP_OR = None  # type: ignore
except ImportError:  # pragma: no cover
    MailBox = None  # type: ignore
    A = None  # type: ignore
    _IMAP_OR = None  # type: ignore


class FetchError(Exception):
    """Raised when fetching fails in a way that aborts the run."""


@dataclass
class FetchResult:
    """Result of one `fetch` run."""

    downloaded: list[Path] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)   # (name, reason)
    errors: list[tuple[str, str]] = field(default_factory=list)    # (name, error)
    emails_scanned: int = 0
    emails_matched: int = 0


# ---------------------------------------------------------------- helpers


def _sha256_short(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def _is_already_processed(doc_id: str) -> bool:
    """Check processed/ and review/ for the same doc_id."""
    return (
        (Path("processed") / f"{doc_id}.json").exists()
        or (Path("review") / f"{doc_id}.json").exists()
    )


def _safe_filename(name: str) -> str:
    """Strip path components and illegal chars from an attachment filename."""
    name = Path(name).name
    for ch in '<>:"/\\|?*':
        name = name.replace(ch, "_")
    return name or "attachment.pdf"


def _write_unique(dest_dir: Path, filename: str, data: bytes) -> Path:
    """Write file; if name collides, append _1, _2, ..."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / filename
    if dest.exists():
        stem, suffix = dest.stem, dest.suffix
        i = 1
        while dest.exists():
            dest = dest_dir / f"{stem}_{i}{suffix}"
            i += 1
    dest.write_bytes(data)
    return dest


def _ensure_folder(mailbox, folder: str) -> None:
    try:
        mailbox.folder.create(folder)
    except Exception:
        pass  # usually already exists


def _build_criteria(subject_filters: list[str]):
    """Build IMAP search criteria for the given subject filters.

    Returns:
        (criteria, client_side_subject_filter)
        - ``criteria``: query object for ``mailbox.fetch``
        - ``client_side_subject_filter``: True if filtering must be done
          in Python (old imap-tools without OR class)
    """
    if not subject_filters:
        return A(all=True), False

    parts = [A(subject=s) for s in subject_filters]
    if len(parts) == 1:
        return parts[0], False

    if _IMAP_OR is not None:
        try:
            return _IMAP_OR(*parts), False
        except Exception:
            pass

    # Try the | operator as a second fallback
    try:
        combined = parts[0]
        for p in parts[1:]:
            combined = combined | p
        return combined, False
    except Exception:
        pass

    # Last resort: fetch all, filter by subject in Python
    return A(all=True), True


# ---------------------------------------------------------------- public API


def fetch_invoices(
    config,  # AppConfig (imported lazily to avoid cycles)
    inbox_dir: Path,
    *,
    limit: int = 50,
    folder: str | None = None,
    dry_run: bool = False,
    mark_as_read: bool | None = None,
    move_to_processed: bool = True,
) -> FetchResult:
    """Fetch PDF attachments from the configured IMAP inbox.

    Args:
        config: AppConfig (uses ``config.imap``).
        inbox_dir: Where to write downloaded PDFs.
        limit: Max emails to scan.
        folder: Override IMAP folder (default from config).
        dry_run: Scan + list only; do not write, mark, or move.
        mark_as_read: Override config.imap.mark_as_read (None = use config).
        move_to_processed: Move emails to config.imap.processed_folder after download.

    Returns:
        FetchResult with downloaded / skipped / errors and counters.

    Raises:
        FetchError: on missing IMAP config/password or connection failure.
    """
    if MailBox is None:
        raise FetchError(
            "imap-tools is not installed. Run: pip install imap-tools"
        )

    imap_cfg = config.imap
    if not imap_cfg.user:
        raise FetchError(
            "IMAP not configured. Set `imap.user` in config/config.yaml "
            "and add an app password to your env (see docs/SETUP_GMAIL.md)."
        )

    password = os.environ.get(imap_cfg.password_env)
    if not password:
        raise FetchError(
            f"IMAP password not found in environment variable "
            f"`{imap_cfg.password_env}`. Add it to .env or export it."
        )

    target_folder = folder or imap_cfg.folder
    processed_folder = imap_cfg.processed_folder
    do_mark_read = (
        mark_as_read if mark_as_read is not None else imap_cfg.mark_as_read
    )

    inbox_dir = Path(inbox_dir)
    inbox_dir.mkdir(parents=True, exist_ok=True)

    result = FetchResult()

    try:
        with MailBox(imap_cfg.host, port=imap_cfg.port).login(
            imap_cfg.user, password, initial_folder=target_folder
        ) as mailbox:
            criteria, client_side_filter = _build_criteria(
                list(imap_cfg.filter_subject_contains or [])
            )

            # If we're doing client-side subject filtering, pull more emails
            # than the limit so we don't miss matches.
            fetch_limit = limit * 3 if client_side_filter else limit

            messages = list(
                mailbox.fetch(
                    criteria, limit=fetch_limit, mark_seen=False, bulk=False
                )
            )
            result.emails_scanned = len(messages)

            for msg in messages:
                # Respect the overall limit
                if result.emails_matched >= limit:
                    break

                try:
                    # --- client-side subject filter (old imap-tools fallback)
                    if client_side_filter and imap_cfg.filter_subject_contains:
                        subject_lower = (msg.subject or "").lower()
                        if not any(
                            s.lower() in subject_lower
                            for s in imap_cfg.filter_subject_contains
                        ):
                            result.skipped.append(
                                (msg.subject or str(msg.uid),
                                 "subject not in filter")
                            )
                            continue

                    # --- sender filter
                    if imap_cfg.filter_from:
                        sender = (msg.from_ or "").lower()
                        if not any(s.lower() in sender for s in imap_cfg.filter_from):
                            result.skipped.append(
                                (msg.subject or str(msg.uid), "sender not in filter")
                            )
                            continue

                    # --- PDF attachments only
                    pdf_attachments = [
                        att for att in msg.attachments
                        if att.filename and att.filename.lower().endswith(".pdf")
                    ]
                    if not pdf_attachments:
                        result.skipped.append(
                            (msg.subject or str(msg.uid), "no PDF attachments")
                        )
                        continue

                    result.emails_matched += 1
                    any_new = False

                    for att in pdf_attachments:
                        data = att.payload
                        if not data:
                            result.errors.append(
                                (att.filename, "empty attachment")
                            )
                            continue

                        doc_id = _sha256_short(data)
                        if _is_already_processed(doc_id):
                            result.skipped.append(
                                (att.filename, "already processed")
                            )
                            continue

                        if dry_run:
                            result.downloaded.append(Path(att.filename))
                            any_new = True
                        else:
                            filename = _safe_filename(att.filename)
                            dest = _write_unique(inbox_dir, filename, data)
                            result.downloaded.append(dest)
                            any_new = True
                            logger.info(
                                "Fetched: {} -> {}", att.filename, dest.name
                            )

                    # --- mark read + move (only if something new happened)
                    if not dry_run and any_new:
                        if do_mark_read:
                            try:
                                mailbox.flag([msg.uid], "\\Seen", True)
                            except Exception as exc:
                                logger.debug(
                                    "mark read failed for {}: {}",
                                    msg.uid, exc,
                                )
                        if move_to_processed:
                            try:
                                _ensure_folder(mailbox, processed_folder)
                                mailbox.move([msg.uid], processed_folder)
                            except Exception as exc:
                                logger.warning(
                                    "move to '{}' failed for {}: {}",
                                    processed_folder, msg.uid, exc,
                                )

                except Exception as exc:
                    result.errors.append(
                        (msg.subject or str(msg.uid),
                         f"{type(exc).__name__}: {exc}")
                    )

    except FetchError:
        raise
    except Exception as exc:
        raise FetchError(f"IMAP connection/login failed: {exc}") from exc

    return result