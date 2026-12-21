from pathlib import Path

import pytest
from pydantic import ValidationError

from folianto.config import Settings, config_files, get_settings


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


def test_state_dir_from_setting_systemd_or_home(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert Settings(data_dir=tmp_path / "data").state_dir == tmp_path / "data"
    monkeypatch.setenv("STATE_DIRECTORY", f"{tmp_path}/state:{tmp_path}/other")
    assert Settings().state_dir == tmp_path / "state"
    monkeypatch.delenv("STATE_DIRECTORY")
    monkeypatch.setenv("HOME", str(tmp_path))
    assert Settings().state_dir == tmp_path / ".local/state/folianto"


def test_backup_defaults() -> None:
    settings = Settings()
    assert settings.backup_dir == Path("/var/backups/folianto")


def test_config_files_skips_missing_and_unreadable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    assert config_files() == ()
    config = tmp_path / "folianto.env"
    config.write_text("FOLIANTO_PORT=9000\n")
    (tmp_path / ".env").write_text("FOLIANTO_LOG_LEVEL=DEBUG\n")
    monkeypatch.setenv("FOLIANTO_CONFIG_FILE", str(config))
    assert config_files() == (config, Path(".env"))
    monkeypatch.setattr("os.access", lambda path, mode: Path(path) != config)
    assert config_files() == (Path(".env"),)


def test_get_settings_reads_the_config_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    config = tmp_path / "folianto.env"
    config.write_text("FOLIANTO_PORT=9000\nFOLIANTO_LOG_LEVEL=DEBUG\n")
    (tmp_path / ".env").write_text("FOLIANTO_PORT=9001\n")
    monkeypatch.setenv("FOLIANTO_CONFIG_FILE", str(config))
    monkeypatch.setenv("FOLIANTO_LOG_LEVEL", "ERROR")
    settings = get_settings()
    assert settings.port == 9001  # .env overrides the configuration file
    assert settings.log_level == "ERROR"  # the environment overrides both
