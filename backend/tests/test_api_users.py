import httpx2 as httpx
from sqlalchemy.ext.asyncio import AsyncSession

from folianto import accounts, tokens
from folianto.models import User
from tests.helpers import USER_PASSWORD, login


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


async def test_password_reset_revokes_tokens(
    admin_client: httpx.AsyncClient, db: AsyncSession, reader: User
) -> None:
    url = f"/api/v1/users/{reader.id}"
    for revoke, left in ((False, 1), (True, 0)):
        await tokens.create_token(db, reader, "agent", ["documents:read"], None)
        await db.commit()
        body = {"password": "password2", "revoke_tokens": revoke}
        assert (await admin_client.patch(url, json=body)).status_code == 200
        assert len(await tokens.list_tokens(db, reader)) == left


async def test_disabling_a_user_ends_their_access_for_good(
    admin_client: httpx.AsyncClient, db: AsyncSession, reader: User
) -> None:
    session = await accounts.start_session(db, reader, 1)
    await tokens.create_token(db, reader, "agent", ["documents:read"], None)
    await db.commit()
    url = f"/api/v1/users/{reader.id}"
    # Saving an active user again changes nothing.
    assert (await admin_client.patch(url, json={"is_active": True})).status_code == 200
    assert await accounts.session_user(db, session) is not None
    await db.refresh(reader)
    for active in (False, True):
        response = await admin_client.patch(url, json={"is_active": active})
        assert response.json()["is_active"] is active
    db.expire_all()
    await db.refresh(reader)
    assert await accounts.session_user(db, session) is None
    assert await tokens.list_tokens(db, reader) == []


async def test_oauth_login_switch(
    admin_client: httpx.AsyncClient, db: AsyncSession, reader: User
) -> None:
    url = f"/api/v1/users/{reader.id}"
    assert (await admin_client.patch(url, json={"oauth_login": True})).json()["oauth_login"]
    await db.refresh(reader)
    reader.oauth_identity = "https://idp.example.org/ subject-1"
    await db.commit()
    linked = (await admin_client.patch(url, json={"display_name": "R"})).json()
    assert linked["oauth_identity"] == "https://idp.example.org/ subject-1"
    unlinked = (await admin_client.patch(url, json={"oauth_login": False})).json()
    assert (unlinked["oauth_login"], unlinked["oauth_identity"]) == (False, None)


async def test_loading_a_user_does_not_load_the_whole_group(db: AsyncSession, reader: User) -> None:
    for number in range(3):
        await accounts.create_user(
            db, f"member{number}", USER_PASSWORD, "", groups=list(reader.groups)
        )
    await db.commit()
    db.expunge_all()
    loaded = await db.get(User, reader.id)
    assert loaded is not None
    assert [user.username for user in db.identity_map.values() if isinstance(user, User)] == [
        "reader"
    ]


async def test_deleting_a_group_keeps_its_members(
    admin_client: httpx.AsyncClient, reader: User
) -> None:
    [group] = reader.groups
    assert (await admin_client.delete(f"/api/v1/groups/{group.id}")).status_code == 204
    users = {user["username"]: user for user in (await admin_client.get("/api/v1/users")).json()}
    assert users["reader"]["groups"] == []
