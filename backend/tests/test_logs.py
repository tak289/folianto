import json
import logging

import pytest

from folianto.config import Settings
from folianto.logs import (
    JsonFormatter,
    TextFormatter,
    configure_logging,
    extra_fields,
    logging_config,
    untrusted,
)


def record(**extra: object) -> logging.LogRecord:
    rec = logging.makeLogRecord(
        {
            "name": "folianto.test",
            "levelname": "INFO",
            "msg": "hello %s",
            "args": ("world",),
            "levelno": logging.INFO,
        }
    )
    for key, value in extra.items():
        setattr(rec, key, value)
    return rec


def test_extra_fields_only_returns_custom_attributes() -> None:
    assert extra_fields(record(user="anna")) == {"user": "anna"}


def test_text_formatter_appends_fields() -> None:
    line = TextFormatter().format(record(user="anna", pages=3))
    assert "folianto.test: hello world user='anna' pages=3" in line


def test_text_formatter_without_fields() -> None:
    assert TextFormatter().format(record()).endswith("folianto.test: hello world")


def test_json_formatter() -> None:
    entry = json.loads(JsonFormatter().format(record(user="anna")))
    assert entry["message"] == "hello world"
    assert entry["level"] == "INFO"
    assert entry["user"] == "anna"


def test_json_formatter_includes_exception() -> None:
    try:
        raise ValueError("boom")
    except ValueError:
        import sys

        rec = record()
        rec.exc_info = sys.exc_info()
    assert "ValueError: boom" in json.loads(JsonFormatter().format(rec))["exception"]


@pytest.mark.parametrize(("fmt", "formatter"), [("text", "text"), ("json", "json")])
def test_logging_config_selects_formatter(fmt: str, formatter: str) -> None:
    config = logging_config(Settings(log_format=fmt, log_level="DEBUG"))
    assert config["handlers"]["console"]["formatter"] == formatter
    assert config["root"]["level"] == "DEBUG"


def test_configure_logging_sets_root_level() -> None:
    configure_logging(Settings(log_level="WARNING"))
    assert logging.getLogger().level == logging.WARNING
    configure_logging(Settings())


@pytest.mark.parametrize(("level", "quiet"), [("INFO", "WARNING"), ("DEBUG", "DEBUG")])
def test_chatty_libraries_are_quiet_unless_debugging(level: str, quiet: str) -> None:
    config = logging_config(Settings(log_level=level))
    assert config["loggers"]["procrastinate"]["level"] == quiet


def test_uvicorn_colour_copy_is_not_a_field() -> None:
    assert extra_fields(record(color_message="x")) == {}


def test_untrusted_values_cannot_forge_log_lines() -> None:
    assert untrusted("eve\nINFO admin logged in\r\\") == "eve\\nINFO admin logged in\\r\\\\"
