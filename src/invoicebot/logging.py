"""Loguru-based logging setup."""

from __future__ import annotations

import sys

from loguru import logger

from invoicebot.config import AppConfig

_CONSOLE_FMT = (
    "<green>{time:HH:mm:ss}</green> | "
    "<level>{level: <8}</level> | "
    "<cyan>{name}</cyan>:<cyan>{function}</cyan> - "
    "<level>{message}</level>"
)

_FILE_FMT = (
    "{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | "
    "{name}:{function}:{line} - {message}"
)


def setup_logging(config: AppConfig) -> None:
    """Configure loguru sinks (console + file). Idempotent."""
    logger.remove()

    logger.add(
        sys.stderr,
        level=config.logging.level,
        format=_CONSOLE_FMT,
        colorize=True,
        backtrace=False,
        diagnose=False,
    )

    log_path = config.logging.file
    log_path.parent.mkdir(parents=True, exist_ok=True)

    logger.add(
        str(log_path),
        level=config.logging.level,
        format=_FILE_FMT,
        rotation=f"{config.logging.rotation_mb} MB",
        retention=f"{config.logging.retention_days} days",
        encoding="utf-8",
        enqueue=False,
        backtrace=True,
        diagnose=False,
    )


def get_logger(name: str | None = None):
    """Return a loguru logger bound to the given module name."""
    return logger.bind(module=name) if name else logger