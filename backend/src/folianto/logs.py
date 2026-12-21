"""Logging setup. All output goes through the standard ``logging`` module.

Configure with ``FOLIANTO_LOG_LEVEL`` (DEBUG, INFO, WARNING, ERROR, CRITICAL) and
``FOLIANTO_LOG_FORMAT`` (``text`` for humans, ``json`` for log collectors).
"""

import json
import logging
import logging.config
from datetime import UTC, datetime
from typing import Any

from folianto.config import Settings

# Attributes every LogRecord has; anything else was passed through ``extra=``.
# ``color_message`` is uvicorn's coloured copy of the message.
_STANDARD_ATTRIBUTES = set(vars(logging.makeLogRecord({}))) | {
    "message",
    "asctime",
    "color_message",
}

# Libraries that are chatty at INFO level; they log at WARNING unless the level is DEBUG.
QUIET_LOGGERS = ("procrastinate", "alembic.runtime.migration", "mcp", "httpx", "httpx2")


def untrusted(value: str) -> str:
    """``value`` with line breaks escaped, so that input from users cannot forge log lines."""
    return value.replace("\\", "\\\\").replace("\r", "\\r").replace("\n", "\\n")


def extra_fields(record: logging.LogRecord) -> dict[str, Any]:
    """Return the structured fields passed to a log call through ``extra=``."""
    return {k: v for k, v in vars(record).items() if k not in _STANDARD_ATTRIBUTES}


class TextFormatter(logging.Formatter):
    """``time level logger: message key=value ...``"""

    def __init__(self) -> None:
        super().__init__("%(asctime)s %(levelname)-7s %(name)s: %(message)s")

    def format(self, record: logging.LogRecord) -> str:
        line = super().format(record)
        fields = " ".join(f"{k}={v!r}" for k, v in extra_fields(record).items())
        return f"{line} {fields}" if fields else line


class JsonFormatter(logging.Formatter):
    """One JSON object per line."""

    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            **extra_fields(record),
        }
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, default=str)


def logging_config(settings: Settings) -> dict[str, Any]:
    """Return a :func:`logging.config.dictConfig` configuration for the given settings."""
    formatter = "json" if settings.log_format == "json" else "text"
    quiet_level = "DEBUG" if settings.log_level == "DEBUG" else "WARNING"
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "text": {"()": TextFormatter},
            "json": {"()": JsonFormatter},
        },
        "handlers": {
            "console": {"class": "logging.StreamHandler", "formatter": formatter},
        },
        "root": {"handlers": ["console"], "level": settings.log_level},
        "loggers": {
            # uvicorn installs its own handlers unless told otherwise; route everything here.
            "uvicorn": {"handlers": [], "propagate": True},
            "uvicorn.error": {"handlers": [], "propagate": True},
            "uvicorn.access": {"handlers": [], "propagate": True},
            **{name: {"level": quiet_level} for name in QUIET_LOGGERS},
        },
    }


def configure_logging(settings: Settings) -> None:
    """Apply the logging configuration."""
    logging.config.dictConfig(logging_config(settings))
