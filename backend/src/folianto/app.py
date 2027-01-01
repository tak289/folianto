"""FastAPI application factory."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import TypedDict

from fastapi import FastAPI, HTTPException, Request
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.routing import Route

from folianto import __version__, accounts, jobs, ldap, mcp_server
from folianto.api import v1
from folianto.api.v1.deps import Db
from folianto.api.v1.session import LoginSlots
from folianto.config import Settings, get_settings
from folianto.db import session_scope
from folianto.logs import untrusted
from folianto.oauth import OAuthValidator
from folianto.throttle import LoginThrottle
from folianto.web_security import SecurityHeaders, page_policy, script_hashes, site_policy

log = logging.getLogger(__name__)

OPENAPI_URL = "/api/openapi.json"
DOCS_URL = "/api/docs"
SWAGGER_UI_DIR = "swagger-ui"
SWAGGER_UI_CDN = "https://cdn.jsdelivr.net/npm/swagger-ui-dist@5"

DESCRIPTION = """\
Folianto is a self-hosted library server for documents.

Every feature of the web interface is available through this API. All routes are versioned;
the current version is served under `/api/v1`.
"""


class SwaggerUIAssets(TypedDict):
    swagger_js_url: str
    swagger_css_url: str
    swagger_favicon_url: str


def swagger_ui_assets(static_dir: Path | None) -> SwaggerUIAssets:
    """Return the Swagger UI asset URLs: bundled with the frontend if present, else the CDN."""
    if static_dir is not None and (static_dir / SWAGGER_UI_DIR / "swagger-ui-bundle.js").is_file():
        base = f"/{SWAGGER_UI_DIR}"
        favicon = f"{base}/favicon-32x32.png"
    else:
        base = SWAGGER_UI_CDN
        favicon = f"{base}/favicon-32x32.png"
    return {
        "swagger_js_url": f"{base}/swagger-ui-bundle.js",
        "swagger_css_url": f"{base}/swagger-ui.css",
        "swagger_favicon_url": favicon,
    }


async def announce_setup() -> None:
    """Log the code for creating the first administrator while the setup is not done."""
    preset = get_settings().setup_code
    try:
        async with session_scope() as db:
            code = await accounts.setup_code(db, preset.get_secret_value() if preset else None)
    except SQLAlchemyError as error:
        log.warning("cannot check whether the setup is done", extra={"error": str(error)})
        return
    if code is not None and preset is None:
        log.warning("Folianto is not set up yet. Open /setup and enter the setup code %s", code)
    elif code is not None:
        log.warning("Folianto is not set up yet. Open /setup and enter FOLIANTO_SETUP_CODE")


async def conflict(request: Request, error: Exception) -> JSONResponse:
    """Two requests changed the same thing at the same time: each passed its own checks, and the
    database refused the second one."""
    log.warning(
        "conflicting change", extra={"path": untrusted(request.url.path), "error": str(error)}
    )
    detail = "this conflicts with another change; reload and try again"
    return JSONResponse({"detail": detail}, 409)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """While the server runs: keep the job queue open (to queue scans) and run the MCP
    transport."""
    endpoint: mcp_server.McpEndpoint = app.state.mcp
    await announce_setup()
    async with jobs.app.open_async(), endpoint.session_manager.run():
        yield
    if app.state.oauth is not None:
        await app.state.oauth.aclose()


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the application: the API first, then the built frontend (if configured)."""
    settings = settings or get_settings()
    app = FastAPI(
        title="Folianto API",
        version=__version__,
        description=DESCRIPTION,
        license_info={"name": "AGPL-3.0-or-later", "identifier": "AGPL-3.0-or-later"},
        openapi_url=OPENAPI_URL,
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.add_middleware(SecurityHeaders, policy=site_policy(settings.static_dir))
    app.add_exception_handler(IntegrityError, conflict)
    app.include_router(v1.router)
    app.state.oauth = OAuthValidator(settings) if settings.oauth_enabled else None
    app.state.login_throttle = LoginThrottle(
        settings.login_max_failures, settings.login_max_failures_per_address
    )
    app.state.login_slots = LoginSlots()
    app.state.ldap = ldap.Directory(settings) if settings.ldap_enabled else None
    app.state.mcp = mcp_server.McpEndpoint(mcp_server.build_server(), settings, app.state.oauth)
    app.router.routes.append(Route("/mcp", app.state.mcp, methods=["GET", "POST", "DELETE"]))

    @app.get("/.well-known/oauth-protected-resource/mcp", tags=["mcp"])
    @app.get("/.well-known/oauth-protected-resource", tags=["mcp"], include_in_schema=False)
    async def oauth_protected_resource(request: Request) -> dict[str, object]:
        """OAuth 2.0 Protected Resource Metadata (RFC 9728) of the MCP endpoint: tells MCP
        clients which external authorization server issues tokens for Folianto."""
        if not settings.oauth_enabled:
            raise HTTPException(404, "OAuth is not configured")
        return mcp_server.protected_resource_metadata(settings, request)

    assets = swagger_ui_assets(settings.static_dir)

    @app.get(DOCS_URL, include_in_schema=False)
    async def api_docs() -> HTMLResponse:
        page = get_swagger_ui_html(
            openapi_url=OPENAPI_URL,
            title="Folianto API",
            swagger_js_url=assets["swagger_js_url"],
            swagger_css_url=assets["swagger_css_url"],
            swagger_favicon_url=assets["swagger_favicon_url"],
        )
        bundled = assets["swagger_js_url"].startswith("/")
        page.headers["Content-Security-Policy"] = page_policy(
            script_hashes(bytes(page.body).decode()),
            () if bundled else ("https://cdn.jsdelivr.net",),
        )
        return page

    if settings.static_dir is not None and settings.static_dir.is_dir():
        setup_page = settings.static_dir / "setup" / "index.html"

        @app.api_route("/setup", methods=["GET", "HEAD"], include_in_schema=False)
        @app.api_route("/setup/", methods=["GET", "HEAD"], include_in_schema=False)
        @app.api_route("/setup/index.html", methods=["GET", "HEAD"], include_in_schema=False)
        async def setup_wizard(db: Db) -> Response:
            """The setup wizard, only until the setup is done: afterwards it would only invite
            attempts to create another administrator, so visitors go to the start page."""
            if await accounts.setup_completed(db):
                return RedirectResponse("/")
            if not setup_page.is_file():
                raise HTTPException(404, "Not Found")
            return FileResponse(setup_page)

        app.mount("/", StaticFiles(directory=settings.static_dir, html=True), name="frontend")
    return app
