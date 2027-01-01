"""The MCP endpoint over HTTP: authentication, discovery, Origin check, rate limit."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx2 as httpx
import pytest
from procrastinate import testing
from sqlalchemy.ext.asyncio import AsyncSession

from folianto import accounts, auth, mcp_server, tokens
from folianto.app import create_app
from folianto.config import Settings, get_settings
from folianto.mcp_server import RateLimiter
from folianto.models import User
from folianto.oauth import OAuthValidator
from tests.helpers import Issuer, indexed_library

PROTOCOL = "2026-07-28"


def rpc(method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    meta = {
        "io.modelcontextprotocol/protocolVersion": PROTOCOL,
        "io.modelcontextprotocol/clientInfo": {"name": "test", "version": "1"},
        "io.modelcontextprotocol/clientCapabilities": {},
    }
    return {
        "jsonrpc": "2.0",
        "id": 1,
        "method": method,
        "params": {**(params or {}), "_meta": meta},
    }


def headers(
    token: str | None, method: str, name: str | None = None, **extra: str
) -> dict[str, str]:
    result = {
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": PROTOCOL,
        "Mcp-Method": method,
        **extra,
    }
    if name:
        result["Mcp-Name"] = name
    if token:
        result["Authorization"] = f"Bearer {token}"
    return result


@asynccontextmanager
async def serve(
    settings: Settings, issuer: Issuer | None = None
) -> AsyncIterator[httpx.AsyncClient]:
    """The application with its lifespan running, and an HTTP client for it."""
    app = create_app(settings)
    if issuer is not None:
        app.state.mcp.validator._http = httpx.AsyncClient(transport=issuer.transport())
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://folianto.test"
        ) as http,
    ):
        yield http


@pytest.fixture
async def reader(db: AsyncSession, tmp_path: Path, queue: testing.InMemoryConnector) -> User:
    await indexed_library(db, tmp_path / "manuals", [])
    user = await accounts.create_user(db, "reader", "password1", is_admin=True)
    await db.commit()
    return user


@pytest.fixture
async def token(db: AsyncSession, reader: User) -> str:
    new = await tokens.create_token(db, reader, "agent", ["documents:read"], None)
    await db.commit()
    return new.secret


async def test_tool_call_with_personal_token(token: str) -> None:
    async with serve(get_settings()) as http:
        response = await http.post(
            "/mcp",
            json=rpc("tools/call", {"name": "search_documents", "arguments": {"query": "Trommel"}}),
            headers=headers(token, "tools/call", "search_documents"),
        )
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    assert result["isError"] is False
    assert result["structuredContent"]["hits"][0]["page"] == 2


async def test_server_discover(token: str) -> None:
    async with serve(get_settings()) as http:
        response = await http.post(
            "/mcp", json=rpc("server/discover"), headers=headers(token, "server/discover")
        )
    assert response.status_code == 200, response.text
    assert "folianto" in response.text


async def test_missing_or_bad_token(reader: User) -> None:
    async with serve(get_settings()) as http:
        missing = await http.post(
            "/mcp", json=rpc("tools/list"), headers=headers(None, "tools/list")
        )
        bad = await http.post(
            "/mcp", json=rpc("tools/list"), headers=headers("fol_nope", "tools/list")
        )
    assert missing.status_code == 401
    assert missing.headers["www-authenticate"] == (
        'Bearer realm="folianto", scope="documents:read"'
    )
    assert bad.status_code == 401
    assert 'error="invalid_token"' in bad.headers["www-authenticate"]


async def test_foreign_origin_is_refused(token: str) -> None:
    settings = Settings(
        database_url=get_settings().database_url, mcp_allowed_origins=["https://ok.example.org/"]
    )
    async with serve(settings) as http:
        foreign = await http.post(
            "/mcp",
            json=rpc("tools/list"),
            headers=headers(token, "tools/list", Origin="https://evil.example.org"),
        )
        own = await http.post(
            "/mcp",
            json=rpc("tools/list"),
            headers=headers(token, "tools/list", Origin="http://folianto.test"),
        )
        configured = await http.post(
            "/mcp",
            json=rpc("tools/list"),
            headers=headers(token, "tools/list", Origin="https://ok.example.org"),
        )
    assert foreign.status_code == 403
    assert own.status_code == 200
    assert configured.status_code == 200


async def test_rate_limit(token: str) -> None:
    settings = Settings(database_url=get_settings().database_url, mcp_rate_limit_per_minute=1)
    async with serve(settings) as http:
        first = await http.post(
            "/mcp", json=rpc("tools/list"), headers=headers(token, "tools/list")
        )
        second = await http.post(
            "/mcp", json=rpc("tools/list"), headers=headers(token, "tools/list")
        )
    assert first.status_code == 200
    assert second.status_code == 429
    assert int(second.headers["retry-after"]) >= 1


def oauth_settings(**extra: Any) -> Settings:
    return Settings(
        database_url=get_settings().database_url,
        oauth_issuer=Issuer().url,
        oauth_audience="folianto",
        public_url="https://folianto.example.org/",
        **extra,
    )


async def test_external_token_and_discovery(db: AsyncSession, reader: User) -> None:
    issuer = Issuer()
    reader.oauth_login = True
    await db.commit()
    async with serve(oauth_settings(), issuer) as http:
        missing = await http.post(
            "/mcp", json=rpc("tools/list"), headers=headers(None, "tools/list")
        )
        metadata = await http.get("/.well-known/oauth-protected-resource/mcp")
        root = await http.get("/.well-known/oauth-protected-resource")
        ok = await http.post(
            "/mcp", json=rpc("tools/list"), headers=headers(issuer.token(), "tools/list")
        )
        narrow = await http.post(
            "/mcp",
            json=rpc("tools/list"),
            headers=headers(issuer.token(scope="openid"), "tools/list"),
        )
    challenge = missing.headers["www-authenticate"]
    assert (
        'resource_metadata="https://folianto.example.org/.well-known/oauth-protected-resource/mcp"'
        in challenge
    )
    assert metadata.json() == {
        "resource": "https://folianto.example.org/mcp",
        "authorization_servers": [issuer.url],
        "scopes_supported": ["documents:read"],
        "bearer_methods_supported": ["header"],
        "resource_name": "Folianto",
        "resource_documentation": "https://folianto.example.org/api/docs",
    }
    assert root.json() == metadata.json()
    assert ok.status_code == 200, ok.text
    assert narrow.status_code == 403
    assert 'error="insufficient_scope"' in narrow.headers["www-authenticate"]


async def test_no_metadata_without_oauth(reader: User) -> None:
    async with serve(get_settings()) as http:
        assert (await http.get("/.well-known/oauth-protected-resource/mcp")).status_code == 404


async def test_token_without_read_scope(token: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(auth.Principal, "allows", lambda self, scope: False)
    async with serve(get_settings()) as http:
        response = await http.post(
            "/mcp", json=rpc("tools/list"), headers=headers(token, "tools/list")
        )
    assert response.status_code == 403


def test_rate_limiter_window() -> None:
    now = [0.0]
    limiter = RateLimiter(2, window=60, clock=lambda: now[0])
    assert limiter.retry_after("a") == 0
    assert limiter.retry_after("a") == 0
    assert limiter.retry_after("a") == 61
    assert limiter.retry_after("b") == 0
    now[0] = 60.5
    assert limiter.retry_after("a") == 0


def test_summarize() -> None:
    assert mcp_server.summarize({"q": "x" * 100, "n": 3}) == {"q": "x" * 80 + "…", "n": 3}


def test_plain_snippet() -> None:
    assert mcp_server.plain_snippet("a \x02b\x03 c") == "a **b** c"


async def test_identity_provider_outage(reader: User) -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    issuer = Issuer()
    settings = oauth_settings()
    app = create_app(settings)
    down = OAuthValidator(settings, httpx.AsyncClient(transport=httpx.MockTransport(refuse)))
    app.state.oauth = app.state.mcp.validator = down
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as http:
        mcp = await http.post(
            "/mcp", json=rpc("tools/list"), headers=headers(issuer.token(), "tools/list")
        )
        bearer = {"Authorization": f"Bearer {issuer.token()}"}
        rest = await http.get("/api/v1/libraries", headers=bearer)
    for response in (mcp, rest):
        assert response.status_code == 503
        assert response.json() == {"detail": "the identity provider is not available"}
        assert response.headers["retry-after"] == "30"
