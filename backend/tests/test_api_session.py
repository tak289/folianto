import asyncio
import time
from collections.abc import AsyncIterator
from pathlib import Path

import httpx2 as httpx
import pytest
from fastapi import HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from folianto import accounts, tokens
from folianto.api.v1 import session as api_session
from folianto.api.v1.deps import SESSION_COOKIE
from folianto.app import create_app
from folianto.config import get_settings
from folianto.models import User
from tests.helpers import ADMIN_PASSWORD, SETUP_CODE, USER_PASSWORD, login


@pytest.fixture
def preset_setup_code(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FOLIANTO_SETUP_CODE", SETUP_CODE)


@pytest.mark.usefixtures("preset_setup_code")
async def test_setup_flow(client: httpx.AsyncClient) -> None:
    assert (await client.get("/api/v1/setup")).json() == {"setup_required": True}
    assert (await client.get("/api/v1/info")).json()["setup_required"] is True

    response = await client.post(
        "/api/v1/setup",
        json={
            "setup_code": SETUP_CODE,
            "username": "Admin",
            "password": "password1",
            "display_name": "Boss",
        },
    )
    assert response.status_code == 201
    assert response.json()["is_admin"] is True
    assert SESSION_COOKIE in response.cookies
    assert (await client.get("/api/v1/session")).json()["username"] == "admin"

    assert (await client.get("/api/v1/setup")).json() == {"setup_required": False}
    again = await client.post(
        "/api/v1/setup",
        json={"setup_code": SETUP_CODE, "username": "evil", "password": "password1"},
    )
    assert again.status_code == 409
    assert again.json() == {"detail": "setup has already been completed"}
    assert again.headers.get("set-cookie") is None


@pytest.fixture
async def site(db: AsyncSession, tmp_path: Path) -> AsyncIterator[httpx.AsyncClient]:
    """A client for the application serving a (fake) built frontend."""
    (tmp_path / "setup").mkdir()
    (tmp_path / "setup" / "index.html").write_text("<h1>Setup wizard</h1>")
    (tmp_path / "index.html").write_text("<h1>Start</h1>")
    app = create_app(get_settings().model_copy(update={"static_dir": tmp_path}))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as http:
        yield http


SETUP_PAGES = ["/setup", "/setup/", "/setup/index.html"]


@pytest.mark.parametrize("path", SETUP_PAGES)
async def test_setup_page_is_served_before_setup(site: httpx.AsyncClient, path: str) -> None:
    response = await site.get(path)
    assert response.status_code == 200
    assert "Setup wizard" in response.text


@pytest.mark.parametrize("path", SETUP_PAGES)
async def test_setup_page_redirects_after_setup(
    site: httpx.AsyncClient, admin: User, path: str
) -> None:
    response = await site.get(path)
    assert response.status_code == 307
    assert response.headers["location"] == "/"
    assert "Setup wizard" not in response.text


async def test_setup_page_head_request_redirects_after_setup(
    site: httpx.AsyncClient, admin: User
) -> None:
    assert (await site.head("/setup/")).status_code == 307


async def test_setup_page_missing_in_frontend_build(
    site: httpx.AsyncClient, tmp_path: Path
) -> None:
    (tmp_path / "setup" / "index.html").unlink()
    assert (await site.get("/setup/")).status_code == 404


async def test_setup_validates_input(client: httpx.AsyncClient) -> None:
    good = {"setup_code": SETUP_CODE, "username": "admin", "password": "password1"}
    for bad in ({"password": "short"}, {"username": "a b"}):
        assert (await client.post("/api/v1/setup", json={**good, **bad})).status_code == 422


async def test_setup_needs_the_code(client: httpx.AsyncClient, db: AsyncSession) -> None:
    body = {"setup_code": "guess", "username": "admin", "password": "password1"}
    refused = await client.post("/api/v1/setup", json=body)
    assert refused.status_code == 403
    assert "folianto setup-code" in refused.json()["detail"]
    assert (await client.get("/api/v1/setup")).json() == {"setup_required": True}
    code = await accounts.setup_code(db)
    assert code is not None
    body["setup_code"] = f" {code.lower().replace('-', ' ')}"
    assert (await client.post("/api/v1/setup", json=body)).status_code == 201


@pytest.mark.parametrize(
    ("settings", "url", "secure"),
    [
        ({}, "http://testserver", False),
        ({}, "https://testserver", True),
        ({"FOLIANTO_PUBLIC_URL": "https://folianto.example.org"}, "http://testserver", True),
        ({"FOLIANTO_TLS_SELF_SIGNED": "true"}, "http://testserver", True),
        ({"FOLIANTO_COOKIE_SECURE": "false"}, "https://testserver", False),
        ({"FOLIANTO_COOKIE_SECURE": "true"}, "http://testserver", True),
    ],
)
async def test_secure_cookie(
    client: httpx.AsyncClient,
    reader: User,
    monkeypatch: pytest.MonkeyPatch,
    settings: dict[str, str],
    url: str,
    secure: bool,
) -> None:
    for name, value in settings.items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    response = await client.post(
        f"{url}/api/v1/session", json={"username": "reader", "password": USER_PASSWORD}
    )
    assert response.status_code == 200
    assert ("secure" in response.headers["set-cookie"].lower()) is secure


async def test_login_logout(client: httpx.AsyncClient, reader: User) -> None:
    assert (await client.get("/api/v1/session")).status_code == 401
    wrong = await client.post("/api/v1/session", json={"username": "reader", "password": "nope"})
    assert wrong.status_code == 401
    await login(client, "reader", USER_PASSWORD)
    me = (await client.get("/api/v1/session")).json()
    assert (me["username"], me["is_admin"], me["groups"][0]["name"]) == ("reader", False, "readers")
    assert (await client.delete("/api/v1/session")).status_code == 204
    client.cookies.clear()
    assert (await client.get("/api/v1/session")).status_code == 401
    assert (await client.delete("/api/v1/session")).status_code == 204


async def test_change_password(client: httpx.AsyncClient, reader: User) -> None:
    await login(client, "reader", USER_PASSWORD)
    wrong = await client.put(
        "/api/v1/session/password", json={"current_password": "nope", "new_password": "password2"}
    )
    assert wrong.status_code == 400
    ok = await client.put(
        "/api/v1/session/password",
        json={"current_password": USER_PASSWORD, "new_password": "new-password"},
    )
    assert ok.status_code == 204
    assert (await client.get("/api/v1/session")).status_code == 401
    await login(client, "reader", "new-password")


async def test_theme_preference(client: httpx.AsyncClient, reader: User) -> None:
    body = {"theme": "dark"}
    assert (await client.put("/api/v1/session/preferences", json=body)).status_code == 401
    await login(client, "reader", USER_PASSWORD)
    assert (await client.get("/api/v1/session")).json()["theme"] == "system"
    response = await client.put("/api/v1/session/preferences", json=body)
    assert response.status_code == 200
    assert response.json()["theme"] == "dark"
    assert (await client.get("/api/v1/session")).json()["theme"] == "dark"
    for theme in ("light", "system"):
        response = await client.put("/api/v1/session/preferences", json={"theme": theme})
        assert response.json()["theme"] == theme


async def test_theme_preference_is_validated(client: httpx.AsyncClient, reader: User) -> None:
    await login(client, "reader", USER_PASSWORD)
    for body in ({"theme": "purple"}, {"theme": ""}, {}):
        response = await client.put("/api/v1/session/preferences", json=body)
        assert response.status_code == 422, body
    assert (await client.get("/api/v1/session")).json()["theme"] == "system"


async def test_admin_endpoints_need_admin(
    client: httpx.AsyncClient, admin: User, reader: User
) -> None:
    assert (await client.get("/api/v1/users")).status_code == 401
    await login(client, "reader", USER_PASSWORD)
    assert (await client.get("/api/v1/users")).status_code == 403
    await login(client, "admin", ADMIN_PASSWORD)
    assert (await client.get("/api/v1/users")).status_code == 200


async def test_info(client: httpx.AsyncClient) -> None:
    info = (await client.get("/api/v1/info")).json()
    assert info["database"].startswith("PostgreSQL ")
    assert (info["documents"], info["documents_pending"]) == (0, 0)


async def wrong_login(client: httpx.AsyncClient, username: str) -> httpx.Response:
    return await client.post("/api/v1/session", json={"username": username, "password": "wrong"})


async def test_too_many_failed_logins(client: httpx.AsyncClient, reader: User) -> None:
    for _ in range(10):
        assert (await wrong_login(client, "reader")).status_code == 401
    blocked = await client.post(
        "/api/v1/session", json={"username": "reader", "password": USER_PASSWORD}
    )
    assert blocked.status_code == 429
    assert "try again in 15 minutes" in blocked.json()["detail"]
    assert 0 < int(blocked.headers["retry-after"]) <= 901
    # Unknown names are treated alike, so the limit does not tell which users exist.
    assert (await wrong_login(client, "nobody")).status_code == 401


async def test_successful_logins_are_not_limited(client: httpx.AsyncClient, reader: User) -> None:
    for _ in range(12):
        await login(client, "reader", USER_PASSWORD)


async def test_password_change_is_throttled(client: httpx.AsyncClient, reader: User) -> None:
    await login(client, "reader", USER_PASSWORD)
    body = {"current_password": "wrong", "new_password": "password2"}
    codes = [
        (await client.put("/api/v1/session/password", json=body)).status_code for _ in range(11)
    ]
    assert codes == [400] * 10 + [429]


async def test_refused_logins_take_a_minimum_time(
    client: httpx.AsyncClient, reader: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(api_session, "MIN_REFUSAL_SECONDS", 0.4)
    for name in ("reader", "nobody"):
        started = time.monotonic()
        assert (await wrong_login(client, name)).status_code == 401
        assert time.monotonic() - started >= 0.4


async def test_user_name_with_nul_is_refused(client: httpx.AsyncClient) -> None:
    assert (await wrong_login(client, "a\0b")).status_code == 401


async def test_login_without_free_slot_is_not_counted(
    client: httpx.AsyncClient, reader: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    with monkeypatch.context() as patch:
        patch.setattr(api_session.LoginSlots, "enter", api_session.LoginSlots(0, 0).enter)
        for _ in range(12):
            busy = await wrong_login(client, "reader")
            assert (busy.status_code, busy.headers["retry-after"]) == (503, "5")
    await login(client, "reader", USER_PASSWORD)


async def test_login_slots_limit_waiting_logins() -> None:
    slots = api_session.LoginSlots(active=1, waiting=1)
    release = asyncio.Event()

    async def hold() -> None:
        async with slots.enter():
            await release.wait()

    holding = [asyncio.create_task(hold()) for _ in range(2)]
    await asyncio.sleep(0)
    with pytest.raises(HTTPException) as error:
        async with slots.enter():
            pass
    assert error.value.status_code == 503
    release.set()
    await asyncio.gather(*holding)
    async with slots.enter():
        pass


@pytest.mark.parametrize(
    ("address", "forwarded", "unknown"),
    [
        ("172.18.0.1", "203.0.113.9", True),
        ("172.18.0.1", None, False),
        ("203.0.113.9", "203.0.113.9", False),  # replaced by the server: a trusted proxy
        ("192.168.1.5", "192.168.1.5", False),
        ("8.8.8.8", "203.0.113.9", False),  # a client on the internet made the header up
        ("testclient", "203.0.113.9", False),
        (None, "203.0.113.9", False),
    ],
)
def test_behind_unknown_proxy(address: str | None, forwarded: str | None, unknown: bool) -> None:
    headers = [] if forwarded is None else [(b"x-forwarded-for", forwarded.encode())]
    request = Request({"type": "http", "headers": headers})
    assert api_session.behind_unknown_proxy(request, address) is unknown


async def test_login_through_an_unknown_proxy_is_logged(
    client: httpx.AsyncClient, reader: User, caplog: pytest.LogCaptureFixture
) -> None:
    headers = {"X-Forwarded-For": "203.0.113.9"}
    body = {"username": "reader", "password": USER_PASSWORD}
    assert (await client.post("/api/v1/session", json=body, headers=headers)).status_code == 200
    assert "FOLIANTO_TRUSTED_PROXIES" in caplog.text


@pytest.mark.parametrize("revoke", [None, True, False])
async def test_changing_the_password_revokes_tokens(
    client: httpx.AsyncClient, db: AsyncSession, reader: User, revoke: bool | None
) -> None:
    token = await tokens.create_token(db, reader, "agent", ["documents:read"], None)
    await db.commit()
    await login(client, "reader", USER_PASSWORD)
    body: dict[str, object] = {"current_password": USER_PASSWORD, "new_password": "new-password"}
    if revoke is not None:
        body["revoke_tokens"] = revoke
    assert (await client.put("/api/v1/session/password", json=body)).status_code == 204
    client.cookies.clear()
    bearer = {"Authorization": f"Bearer {token.secret}"}
    response = await client.get("/api/v1/session", headers=bearer)
    assert response.status_code == (200 if revoke is False else 401)
