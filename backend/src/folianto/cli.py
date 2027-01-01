"""Command-line entry point: ``folianto serve``, ``migrate``, ``worker``, ``backup``, ...

Run ``folianto --help`` for the full list of commands.
"""

import argparse
import asyncio
import json
import logging
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import httpx2 as httpx
import uvicorn
from alembic import command
from alembic.config import Config

from folianto import __version__
from folianto.backups import BackupError, BackupNotFoundError
from folianto.config import Settings, get_settings
from folianto.logs import configure_logging

log = logging.getLogger(__name__)

CERTIFICATE_CHECK_SECONDS = 3600


def uvicorn_options(settings: Settings) -> dict[str, Any]:
    """Translate settings into keyword arguments for :func:`uvicorn.run`."""
    options: dict[str, Any] = {
        "host": settings.host,
        "port": settings.port,
        "factory": True,
        "log_config": None,  # logging is configured by folianto.logs
        "proxy_headers": True,
        "forwarded_allow_ips": settings.trusted_proxies,
    }
    if settings.tls_self_signed:
        from folianto import tls

        pair = tls.self_signed(settings)
        options["ssl_certfile"] = str(pair.cert)
        options["ssl_keyfile"] = str(pair.key)
    elif settings.tls_enabled:
        options["ssl_certfile"] = str(settings.tls_cert)
        options["ssl_keyfile"] = str(settings.tls_key)
    return options


def alembic_config(settings: Settings) -> Config:
    """Return an Alembic configuration pointing at the bundled migrations."""
    config = Config()
    config.set_main_option("script_location", "folianto:migrations")
    # Alembic keeps its options in a ConfigParser, which reads "%" as interpolation syntax; a
    # URL-encoded password ("%2B", "%2F", ...) needs it doubled. get_main_option undoes this.
    config.set_main_option("sqlalchemy.url", settings.database_url.replace("%", "%%"))
    return config


def serve(settings: Settings) -> None:
    """Run the HTTP server (HTTPS with a configured or a self-signed certificate)."""
    options = uvicorn_options(settings)
    config = uvicorn.Config("folianto.app:create_app", **options)
    if settings.tls_enabled:
        from folianto import tls

        updater = tls.CertificateUpdater(
            settings, Path(options["ssl_certfile"]), Path(options["ssl_keyfile"])
        )

        async def check_certificate() -> None:
            if config.ssl is not None:
                updater.update(config.ssl)

        config.callback_notify = check_certificate
        config.timeout_notify = CERTIFICATE_CHECK_SECONDS
    server = uvicorn.Server(config)
    server.run()
    if not server.started:  # the reason is in the log
        sys.exit(3)


def migrate(settings: Settings) -> None:
    """Bring the database schema up to date (application tables and job queue)."""
    from folianto import jobs

    command.upgrade(alembic_config(settings), "head")
    asyncio.run(jobs.ensure_schema())
    asyncio.run(jobs.prepare_semantic_search())


def worker(settings: Settings) -> None:
    """Run the background job worker until interrupted."""
    from folianto import jobs

    asyncio.run(jobs.run_worker())


def backup(settings: Settings) -> None:
    """Make a backup of the database now, in the backup directory."""
    from folianto import backups

    asyncio.run(backups.create_backup(settings, "manual"))


def restore(settings: Settings, file: Path) -> None:
    """Replace the database contents with a backup (stop server and worker first)."""
    from folianto import backups

    asyncio.run(backups.restore_backup(settings, file))


class HealthError(Exception):
    """The web server does not answer."""


def health_url(settings: Settings) -> str:
    """The health check of the web server with these settings, as seen from the same machine."""
    host = {"0.0.0.0": "127.0.0.1", "::": "::1"}.get(settings.host, settings.host)  # noqa: S104
    scheme = "https" if settings.tls_enabled else "http"
    return f"{scheme}://{f'[{host}]' if ':' in host else host}:{settings.port}/api/v1/health"


def healthcheck(settings: Settings) -> None:
    """Ask the running web server whether it is healthy (the health check of the container)."""
    url = health_url(settings)
    try:
        # The certificate is for the public name, not for this local connection.
        httpx.get(url, verify=False, trust_env=False, timeout=3).raise_for_status()
    except httpx.HTTPError as error:
        raise HealthError(f"{url}: {error}") from error


def openapi(settings: Settings) -> None:
    """Print the OpenAPI schema as JSON (used to generate the frontend types)."""
    from folianto.app import create_app

    json.dump(create_app(settings).openapi(), sys.stdout, indent=2)
    sys.stdout.write("\n")


def setup_code(settings: Settings) -> None:
    """Print the code that the setup wizard asks for (nothing once the setup is done)."""
    from folianto import accounts
    from folianto.db import session_scope

    async def read() -> str | None:
        preset = settings.setup_code
        async with session_scope() as db:
            return await accounts.setup_code(db, preset.get_secret_value() if preset else None)

    code = asyncio.run(read())
    if code is None:
        log.info("the setup is already done; there is no setup code any more")
    else:
        sys.stdout.write(f"{code}\n")


def mcp(settings: Settings) -> None:
    """Serve MCP over stdin/stdout for a local agent (token in FOLIANTO_MCP_TOKEN)."""
    from folianto import mcp_server

    asyncio.run(mcp_server.run_stdio(settings))


COMMANDS = {
    "serve": serve,
    "migrate": migrate,
    "worker": worker,
    "mcp": mcp,
    "openapi": openapi,
    "backup": backup,
    "setup-code": setup_code,
    "healthcheck": healthcheck,
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="folianto", description=__doc__)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("command", choices=sorted([*COMMANDS, "restore"]))
    parser.add_argument(
        "file",
        nargs="?",
        type=Path,
        help="restore: the backup file, a name in the backup directory or a path",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="restore: confirm that the current database contents are to be replaced",
    )
    parser.add_argument(
        "--stdio",
        action="store_true",
        help="mcp: talk over stdin/stdout (the transport of this command; HTTP is served "
        "by 'folianto serve' at /mcp)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Parse ``argv`` and run the chosen command."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "restore" and (args.file is None or not args.yes):
        parser.error("restore needs a backup file and --yes (it replaces the database contents)")
    settings = get_settings()
    configure_logging(settings)
    try:
        if args.command == "restore":
            restore(settings, resolve_backup(settings, args.file))
        else:
            COMMANDS[args.command](settings)
    except (BackupError, HealthError) as error:
        log.error("%s failed: %s", args.command, error)
        return 1
    return 0


def resolve_backup(settings: Settings, file: Path) -> Path:
    """A bare file name refers to the backup directory, anything else is a path."""
    path = settings.backup_dir / file if file.parent == Path() and not file.exists() else file
    if not path.is_file():
        raise BackupNotFoundError(f"no backup file {path}")
    return path
