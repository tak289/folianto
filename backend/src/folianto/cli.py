"""Command-line entry point: ``folianto serve | migrate | worker | mcp --stdio | openapi``."""

import argparse
import asyncio
import json
import sys
from collections.abc import Sequence
from typing import Any

import uvicorn
from alembic import command
from alembic.config import Config

from folianto import __version__
from folianto.config import Settings, get_settings
from folianto.logs import configure_logging


def uvicorn_options(settings: Settings) -> dict[str, Any]:
    """Translate settings into keyword arguments for :func:`uvicorn.run`."""
    options: dict[str, Any] = {
        "host": settings.host,
        "port": settings.port,
        "factory": True,
        "log_config": None,  # logging is configured by folianto.logs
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
    config.set_main_option("sqlalchemy.url", settings.database_url)
    return config


def serve(settings: Settings) -> None:
    """Run the HTTP server (HTTPS with a configured or a self-signed certificate)."""
    uvicorn.run("folianto.app:create_app", **uvicorn_options(settings))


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


def openapi(settings: Settings) -> None:
    """Print the OpenAPI schema as JSON (used to generate the frontend types)."""
    from folianto.app import create_app

    json.dump(create_app(settings).openapi(), sys.stdout, indent=2)
    sys.stdout.write("\n")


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
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="folianto", description=__doc__)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("command", choices=sorted(COMMANDS))
    parser.add_argument(
        "--stdio",
        action="store_true",
        help="mcp: talk over stdin/stdout (the transport of this command; HTTP is served "
        "by 'folianto serve' at /mcp)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Parse ``argv`` and run the chosen command."""
    args = build_parser().parse_args(argv)
    settings = get_settings()
    configure_logging(settings)
    COMMANDS[args.command](settings)
    return 0
