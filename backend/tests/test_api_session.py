import httpx2 as httpx

from folianto.api.v1.deps import SESSION_COOKIE
from folianto.models import User
from tests.helpers import ADMIN_PASSWORD, USER_PASSWORD, login


async def test_setup_flow(client: httpx.AsyncClient) -> None:
    assert (await client.get("/api/v1/setup")).json() == {"setup_required": True}
    assert (await client.get("/api/v1/info")).json()["setup_required"] is True

    response = await client.post(
        "/api/v1/setup", json={"username": "Admin", "password": "password1", "display_name": "Boss"}
    )
    assert response.status_code == 201
    assert response.json()["is_admin"] is True
    assert SESSION_COOKIE in response.cookies
    assert (await client.get("/api/v1/session")).json()["username"] == "admin"

    assert (await client.get("/api/v1/setup")).json() == {"setup_required": False}
    again = await client.post("/api/v1/setup", json={"username": "evil", "password": "password1"})
    assert again.status_code == 409


async def test_setup_validates_input(client: httpx.AsyncClient) -> None:
    short = await client.post("/api/v1/setup", json={"username": "admin", "password": "short"})
    assert short.status_code == 422
    bad_name = await client.post("/api/v1/setup", json={"username": "a b", "password": "password1"})
    assert bad_name.status_code == 422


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
