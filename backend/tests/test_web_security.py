from pathlib import Path

import httpx2 as httpx
import pytest
from fastapi.testclient import TestClient
from starlette.types import Message, Receive, Scope, Send

from folianto.app import create_app
from folianto.config import Settings
from folianto.web_security import (
    HEADERS,
    OTHER_POLICY,
    SecurityHeaders,
    page_policy,
    script_hashes,
    site_policy,
)

PAGE = "<html><script>let a = 1;</script><script src='/x.js'></script></html>"


def directives(policy: str) -> dict[str, list[str]]:
    return {name: values for name, *values in (part.split() for part in policy.split("; "))}


def test_script_hashes() -> None:
    assert len(script_hashes(PAGE)) == 1
    assert script_hashes(PAGE) == script_hashes('<script type="module">let a = 1;</script>')
    assert script_hashes(PAGE) == script_hashes("<SCRIPT>let a = 1;</SCRIPT >")
    assert script_hashes("<p>no script</p>") == set()


def test_page_policy() -> None:
    policy = directives(page_policy(["'sha256-b'", "'sha256-a'"], ["https://cdn.example.org"]))
    assert policy["default-src"] == ["'none'"]
    assert policy["script-src"] == [
        "'self'",
        "'wasm-unsafe-eval'",
        "'sha256-a'",
        "'sha256-b'",
        "https://cdn.example.org",
    ]
    assert policy["frame-ancestors"] == ["'none'"]
    assert "'unsafe-inline'" not in policy["script-src"]


def test_site_policy_covers_all_pages(tmp_path: Path) -> None:
    (tmp_path / "setup").mkdir()
    (tmp_path / "index.html").write_text(PAGE)
    (tmp_path / "setup" / "index.html").write_text("<script>let b = 2;</script>")
    assert site_policy(tmp_path).count("'sha256-") == 2
    assert site_policy(None) == page_policy()


def test_headers_of_the_application(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text(PAGE)
    http = TestClient(create_app(Settings(static_dir=tmp_path)))
    page = http.get("/")
    health = http.get("/api/v1/health")
    missing = http.get("/missing")
    for response in (page, health, missing):
        assert {name: response.headers[name] for name in HEADERS} == HEADERS
    assert next(iter(script_hashes(PAGE))) in page.headers["content-security-policy"]
    assert health.headers["content-security-policy"] == OTHER_POLICY


@pytest.mark.parametrize("bundled", [True, False])
def test_policy_of_the_api_documentation(tmp_path: Path, bundled: bool) -> None:
    (tmp_path / "swagger-ui").mkdir()
    if bundled:
        (tmp_path / "swagger-ui" / "swagger-ui-bundle.js").write_text("")
    response: httpx.Response = TestClient(create_app(Settings(static_dir=tmp_path))).get(
        "/api/docs"
    )
    sources = set(directives(response.headers["content-security-policy"])["script-src"])
    hashes = script_hashes(response.text)
    assert hashes
    cdn = set() if bundled else {"https://cdn.jsdelivr.net"}
    assert sources == {"'self'", "'wasm-unsafe-eval'"} | hashes | cdn


async def test_other_connections_pass_through() -> None:
    seen: list[str] = []

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        seen.append(scope["type"])

    async def receive() -> Message:
        return {}

    async def send(message: Message) -> None:
        pass

    await SecurityHeaders(app, "")({"type": "lifespan"}, receive, send)
    assert seen == ["lifespan"]
