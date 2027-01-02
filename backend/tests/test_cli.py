import json
import logging
import ssl
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from pydantic import SecretStr

from folianto import __version__, cli
from folianto.config import Settings


def test_uvicorn_options_plain_http() -> None:
    options = cli.uvicorn_options(Settings(host="0.0.0.0", port=8080))  # noqa: S104
    assert options == {
        "host": "0.0.0.0",  # noqa: S104
        "port": 8080,
        "factory": True,
        "log_config": None,
        "proxy_headers": True,
        "forwarded_allow_ips": ["127.0.0.1", "::1"],
    }


def test_uvicorn_options_with_tls() -> None:
    options = cli.uvicorn_options(Settings(tls_cert=Path("/c.pem"), tls_key=Path("/k.pem")))
    assert options["ssl_certfile"] == "/c.pem"
    assert options["ssl_keyfile"] == "/k.pem"


def test_uvicorn_options_with_self_signed_certificate(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="folianto.tls")
    settings = Settings(tls_self_signed=True, tls_dir=tmp_path, tls_hostnames=["localhost"])
    options = cli.uvicorn_options(settings)
    assert options["ssl_certfile"] == str(tmp_path / "cert.pem")
    assert options["ssl_keyfile"] == str(tmp_path / "key.pem")
    assert "SHA-256 fingerprint" in caplog.text


def test_alembic_config_uses_bundled_migrations() -> None:
    config = cli.alembic_config(Settings(database_url="postgresql+psycopg://h/db"))
    assert config.get_main_option("script_location") == "folianto:migrations"
    assert config.get_main_option("sqlalchemy.url") == "postgresql+psycopg://h/db"


def test_alembic_config_keeps_percent_encoded_passwords() -> None:
    # A URL-encoded password ("p+s/w=rd") contains "%", which configparser would read as
    # interpolation syntax.
    url = "postgresql+psycopg://folianto:p%2Bs%2Fw%3Drd@db/folianto"
    config = cli.alembic_config(Settings(database_url=url))
    assert config.get_main_option("sqlalchemy.url") == url


@pytest.mark.parametrize(
    ("settings", "url"),
    [
        (Settings(), "http://127.0.0.1:8000/api/v1/health"),
        (Settings(host="0.0.0.0", port=9000), "http://127.0.0.1:9000/api/v1/health"),  # noqa: S104
        (Settings(host="::", tls_self_signed=True), "https://[::1]:8000/api/v1/health"),
        (Settings(host="192.0.2.1"), "http://192.0.2.1:8000/api/v1/health"),
    ],
)
def test_health_url(settings: Settings, url: str) -> None:
    assert cli.health_url(settings) == url


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(200 if self.path == "/api/v1/health" else 404)
        self.end_headers()

    def log_message(self, *args: object) -> None:
        pass


@pytest.mark.parametrize("tls", [False, True])
def test_healthcheck(
    tls: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server = HTTPServer(("127.0.0.1", 0), HealthHandler)
    settings = Settings(
        port=server.server_port,
        tls_self_signed=tls,
        tls_dir=tmp_path,
        tls_hostnames=["folianto.example.org"],
    )
    if tls:
        options = cli.uvicorn_options(settings)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(options["ssl_certfile"], options["ssl_keyfile"])
        server.socket = context.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    try:
        assert cli.main(["healthcheck"]) == 0
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
    assert cli.main(["healthcheck"]) == 1
    assert "healthcheck failed: " in capsys.readouterr().err


def test_serve_starts_uvicorn(monkeypatch: pytest.MonkeyPatch) -> None:
    server = MagicMock()
    monkeypatch.setattr("uvicorn.Server", server)
    cli.serve(Settings())
    [config] = server.call_args.args
    assert (config.app, config.host, config.port) == ("folianto.app:create_app", "127.0.0.1", 8000)
    assert config.forwarded_allow_ips == ["127.0.0.1", "::1"]
    assert config.callback_notify is None
    server.return_value.run.assert_called_once_with()

    server.return_value.started = False
    with pytest.raises(SystemExit, match="3"):
        cli.serve(Settings())


async def test_serve_checks_the_certificate(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    server, update = MagicMock(), MagicMock()
    monkeypatch.setattr("uvicorn.Server", server)
    monkeypatch.setattr("folianto.tls.CertificateUpdater.update", update)
    cli.serve(Settings(tls_self_signed=True, tls_dir=tmp_path, tls_hostnames=["localhost"]))
    [config] = server.call_args.args
    config.load()
    await config.callback_notify()
    update.assert_called_once_with(config.ssl)


def test_migrate_upgrades_and_ensures_job_schema(monkeypatch: pytest.MonkeyPatch) -> None:
    upgrade = MagicMock()
    ensure = MagicMock()
    monkeypatch.setattr("alembic.command.upgrade", upgrade)
    monkeypatch.setattr("asyncio.run", ensure)
    cli.migrate(Settings())
    assert upgrade.call_args.args[1] == "head"
    # The job queue's tables, then the semantic search table (if configured).
    assert [call.args[0].__name__ for call in ensure.call_args_list] == [
        "ensure_schema",
        "prepare_semantic_search",
    ]
    for call in ensure.call_args_list:
        call.args[0].close()  # the un-awaited coroutines


def test_worker_runs_event_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    run = MagicMock()
    monkeypatch.setattr("asyncio.run", run)
    cli.worker(Settings())
    run.assert_called_once()
    run.call_args.args[0].close()


def test_mcp_serves_stdio(monkeypatch: pytest.MonkeyPatch) -> None:
    run = MagicMock()
    monkeypatch.setattr("asyncio.run", run)
    cli.mcp(Settings())
    run.assert_called_once()
    run.call_args.args[0].close()


def test_main_accepts_stdio_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    called = MagicMock()
    monkeypatch.setitem(cli.COMMANDS, "mcp", called)
    assert cli.main(["mcp", "--stdio"]) == 0
    called.assert_called_once()


def test_openapi_prints_schema(capsys: pytest.CaptureFixture[str]) -> None:
    cli.openapi(Settings())
    assert json.loads(capsys.readouterr().out)["info"]["title"] == "Folianto API"


def test_main_dispatches_command(monkeypatch: pytest.MonkeyPatch) -> None:
    called = MagicMock()
    monkeypatch.setitem(cli.COMMANDS, "serve", called)
    assert cli.main(["serve"]) == 0
    called.assert_called_once()


def test_main_rejects_unknown_command() -> None:
    with pytest.raises(SystemExit):
        cli.main(["nope"])


def test_main_prints_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["--version"])
    assert exit_info.value.code == 0
    assert capsys.readouterr().out.strip() == f"folianto {__version__}"


def test_backup_command(monkeypatch: pytest.MonkeyPatch) -> None:
    run = MagicMock()
    monkeypatch.setattr("asyncio.run", run)
    cli.backup(Settings())
    coroutine = run.call_args.args[0]
    assert coroutine.__name__ == "create_backup"
    coroutine.close()


def test_restore_needs_file_and_confirmation(capsys: pytest.CaptureFixture[str]) -> None:
    for argv in (["restore"], ["restore", "x.dump"]):
        with pytest.raises(SystemExit):
            cli.main(argv)
    assert "--yes" in capsys.readouterr().err


def test_restore_a_backup_by_name_or_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    name = "folianto-20270101T000000Z-manual.dump"
    (tmp_path / name).write_text("")
    monkeypatch.setenv("FOLIANTO_BACKUP_DIR", str(tmp_path))
    restored: list[Path] = []

    async def fake_restore(settings: Settings, path: Path) -> None:
        restored.append(path)

    monkeypatch.setattr("folianto.backups.restore_backup", fake_restore)
    assert cli.main(["restore", name, "--yes"]) == 0
    assert cli.main(["restore", str(tmp_path / name), "--yes"]) == 0
    assert restored == [tmp_path / name, tmp_path / name]


def test_restore_reports_a_missing_backup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("FOLIANTO_BACKUP_DIR", str(tmp_path))
    assert cli.main(["restore", "missing.dump", "--yes"]) == 1
    assert "restore failed: no backup file" in capsys.readouterr().err


def test_failed_backup_exits_with_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("FOLIANTO_BACKUP_DIR", str(tmp_path))
    monkeypatch.setenv("FOLIANTO_PG_DUMP", str(tmp_path / "missing"))
    assert cli.main(["backup"]) == 1
    assert "backup failed: cannot run" in capsys.readouterr().err


def test_setup_code_command(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="folianto.cli")

    @asynccontextmanager
    async def no_database() -> AsyncIterator[None]:
        yield None

    answers = ["ABCD-EFGH-JKLM", None]

    async def code(db: None, preset: str | None) -> str | None:
        assert preset == "preset-code"
        return answers.pop(0)

    monkeypatch.setattr("folianto.db.session_scope", no_database)
    monkeypatch.setattr("folianto.accounts.setup_code", code)
    settings = Settings(setup_code=SecretStr("preset-code"))
    cli.setup_code(settings)
    assert capsys.readouterr().out == "ABCD-EFGH-JKLM\n"
    cli.setup_code(settings)
    assert capsys.readouterr().out == ""
    assert "already done" in caplog.text
