from pathlib import Path

import httpx2 as httpx
from sqlalchemy.ext.asyncio import AsyncSession

from folianto.models import User
from tests.helpers import indexed_library


async def create(http: httpx.AsyncClient, **body: object) -> dict[str, object]:
    response = await http.post("/api/v1/session/tokens", json={"name": "agent", **body})
    assert response.status_code == 201, response.text
    result: dict[str, object] = response.json()
    return result


async def test_token_lifecycle(admin_client: httpx.AsyncClient) -> None:
    http = admin_client
    created = await create(http, expires_days=30)
    secret = str(created["token"])
    assert secret.startswith("fol_")
    assert created["scopes"] == ["documents:read"]
    assert created["expires_at"] is not None
    listed = (await http.get("/api/v1/session/tokens")).json()
    assert [t["name"] for t in listed] == ["agent"]
    assert "token" not in listed[0]
    never = await create(http, expires_days=None)
    assert never["expires_at"] is None
    assert (await http.delete(f"/api/v1/session/tokens/{created['id']}")).status_code == 204
    assert (await http.delete(f"/api/v1/session/tokens/{created['id']}")).status_code == 404
    assert len((await http.get("/api/v1/session/tokens")).json()) == 1


async def test_token_validation(admin_client: httpx.AsyncClient) -> None:
    bad_scope = await admin_client.post(
        "/api/v1/session/tokens", json={"name": "x", "scopes": ["admin"]}
    )
    assert bad_scope.status_code == 422
    bad_days = await admin_client.post(
        "/api/v1/session/tokens", json={"name": "x", "expires_days": 0}
    )
    assert bad_days.status_code == 422


async def test_bearer_token_reads_but_never_writes(
    admin_client: httpx.AsyncClient, admin: User, db: AsyncSession, tmp_path: Path
) -> None:
    await indexed_library(db, tmp_path / "manuals", [])
    secret = str((await create(admin_client))["token"])
    admin_client.cookies.clear()
    bearer = {"Authorization": f"Bearer {secret}"}

    me = await admin_client.get("/api/v1/session", headers=bearer)
    assert me.json()["username"] == "admin"
    hits = await admin_client.get("/api/v1/search", params={"q": "Trommel"}, headers=bearer)
    assert len(hits.json()["hits"]) == 1
    file = await admin_client.get(
        f"/api/v1/documents/{hits.json()['hits'][0]['document']['id']}/file", headers=bearer
    )
    assert file.status_code == 200

    # Administration and changes need the web interface, even for administrators.
    for method, url in [
        ("GET", "/api/v1/users"),
        ("GET", "/api/v1/session/tokens"),
        ("POST", "/api/v1/session/tokens"),
        ("POST", "/api/v1/libraries/1/scan"),
        ("PUT", "/api/v1/session/password"),
    ]:
        response = await admin_client.request(method, url, headers=bearer, json={"name": "x"})
        assert response.status_code == 403, (method, url, response.status_code)
    assert (
        'error="insufficient_scope"'
        in (await admin_client.post("/api/v1/libraries/1/scan", headers=bearer)).headers[
            "www-authenticate"
        ]
    )

    wrong = await admin_client.get("/api/v1/session", headers={"Authorization": "Bearer fol_wrong"})
    assert wrong.status_code == 401
    assert wrong.headers["www-authenticate"] == 'Bearer realm="folianto", error="invalid_token"'
