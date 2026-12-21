from pathlib import Path

import pytest
from pydantic import ValidationError

from folianto.config import Settings, get_settings


def test_defaults_without_tls() -> None:
    settings = Settings()
    assert settings.port == 8000
    assert not settings.tls_enabled


def test_reads_prefixed_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FOLIANTO_PORT", "9443")
    assert Settings().port == 9443


def test_tls_enabled_with_cert_and_key() -> None:
    settings = Settings(tls_cert=Path("c.pem"), tls_key=Path("k.pem"))
    assert settings.tls_enabled


def test_tls_rejects_cert_without_key() -> None:
    with pytest.raises(ValidationError, match="must be set together"):
        Settings(tls_cert=Path("c.pem"))


def test_libpq_dsn_strips_driver() -> None:
    settings = Settings(database_url="postgresql+psycopg://u:p@db:5432/x")
    assert settings.libpq_dsn == "postgresql://u:p@db:5432/x"


def test_get_settings_is_cached() -> None:
    assert get_settings() is get_settings()
