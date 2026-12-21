import httpx2 as httpx

from folianto.models import User
from tests.helpers import login


async def test_user_and_group_administration(admin_client: httpx.AsyncClient, admin: User) -> None:
    http = admin_client
    group = (await http.post("/api/v1/groups", json={"name": "family"})).json()
    assert (await http.post("/api/v1/groups", json={"name": "family"})).status_code == 409

    created = await http.post(
        "/api/v1/users",
        json={"username": "anna", "password": "password1", "group_ids": [group["id"]]},
    )
    assert created.status_code == 201
    anna = created.json()
    assert anna["groups"] == [{"id": group["id"], "name": "family"}]
    duplicate = await http.post("/api/v1/users", json={"username": "anna", "password": "password1"})
    assert duplicate.status_code == 409
    unknown = await http.post(
        "/api/v1/users", json={"username": "bob", "password": "password1", "group_ids": [99]}
    )
    assert unknown.status_code == 422

    updated = await http.patch(
        f"/api/v1/users/{anna['id']}",
        json={
            "display_name": "Anna",
            "is_admin": True,
            "is_active": True,
            "group_ids": [],
            "password": "password2",
        },
    )
    assert updated.json()["display_name"] == "Anna"
    assert updated.json()["groups"] == []
    assert [u["username"] for u in (await http.get("/api/v1/users")).json()] == ["admin", "anna"]

    renamed = await http.put(f"/api/v1/groups/{group['id']}", json={"name": "relatives"})
    assert renamed.json()["name"] == "relatives"
    other = (await http.post("/api/v1/groups", json={"name": "friends"})).json()
    assert (
        await http.put(f"/api/v1/groups/{other['id']}", json={"name": "relatives"})
    ).status_code == 409
    assert [g["name"] for g in (await http.get("/api/v1/groups")).json()] == [
        "friends",
        "relatives",
    ]
    assert (await http.delete(f"/api/v1/groups/{other['id']}")).status_code == 204
    assert (await http.delete("/api/v1/groups/999")).status_code == 404

    assert (await http.delete(f"/api/v1/users/{anna['id']}")).status_code == 204
    assert (await http.patch("/api/v1/users/999", json={})).status_code == 404


async def test_admin_cannot_lock_themselves_out(
    admin_client: httpx.AsyncClient, admin: User
) -> None:
    http = admin_client
    assert (
        await http.patch(f"/api/v1/users/{admin.id}", json={"is_admin": False})
    ).status_code == 409
    assert (
        await http.patch(f"/api/v1/users/{admin.id}", json={"is_active": False})
    ).status_code == 409
    assert (await http.delete(f"/api/v1/users/{admin.id}")).status_code == 409


async def test_new_user_can_log_in(admin_client: httpx.AsyncClient) -> None:
    await admin_client.post("/api/v1/users", json={"username": "anna", "password": "password1"})
    await login(admin_client, "anna", "password1")
    assert (await admin_client.get("/api/v1/session")).json()["username"] == "anna"
