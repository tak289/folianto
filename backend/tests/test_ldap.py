"""LDAP login, provisioning and group synchronisation, against a private slapd."""

from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any

import httpx2 as httpx
import pytest
from procrastinate import testing
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from folianto import accounts, jobs, ldap
from folianto.app import create_app
from folianto.auth import password_login
from folianto.config import Settings, get_settings
from folianto.ldap import Directory, LdapUnavailableError, LdapUser
from folianto.models import Group, Session, User
from tests.conftest import _clear_caches
from tests.helpers import ADMIN_PASSWORD, login
from tests.ldap_server import (
    BASE,
    GROUPS,
    PEOPLE,
    SERVICE_DN,
    SERVICE_PASSWORD,
    Slapd,
    find_slapd,
    make_certificates,
    running_slapd,
)

ALICE_GROUPS = frozenset({"folianto", "readers", "folianto-admins"})


@pytest.fixture(scope="session")
def slapd() -> Iterator[Slapd]:
    binary = find_slapd()
    if binary is None:
        pytest.skip("slapd not installed")
    with running_slapd(binary) as server:
        yield server


def ldap_settings(server: Slapd, **overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "ldap_url": server.url,
        "ldap_ca_cert": server.ca_cert,
        "ldap_bind_dn": SERVICE_DN,
        "ldap_bind_password": SERVICE_PASSWORD,
        "ldap_user_base": PEOPLE,
        "ldap_group_base": GROUPS,
        "ldap_timeout_seconds": 5,
    }
    values.update(overrides)
    return Settings(**values)


def directory(server: Slapd, **overrides: Any) -> Directory:
    return Directory(ldap_settings(server, **overrides))


# Configuration


def test_ldap_is_off_by_default() -> None:
    assert not Settings().ldap_enabled
    assert Settings(ldap_url="ldap://x", ldap_user_base=BASE).ldap_enabled


LDAP = {"ldap_url": "ldap://x", "ldap_user_base": BASE}


@pytest.mark.parametrize(
    ("values", "message"),
    [
        ({**LDAP, "ldap_url": "http://x"}, "must start with ldap://"),
        ({**LDAP, "ldap_url": "ldaps://x", "ldap_start_tls": True}, "needs an ldap:// URL"),
        ({"ldap_url": "ldap://x"}, "FOLIANTO_LDAP_USER_BASE must be set"),
        ({**LDAP, "ldap_required_group": "g"}, "need FOLIANTO_LDAP_GROUP_BASE"),
        ({**LDAP, "ldap_admin_group": "g"}, "need FOLIANTO_LDAP_GROUP_BASE"),
        ({**LDAP, "ldap_bind_dn": "cn=x"}, "go together"),
        ({**LDAP, "ldap_bind_password": "x"}, "go together"),
    ],
)
def test_ldap_settings_are_checked(values: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        Settings(**values)


def test_directory_needs_configuration() -> None:
    with pytest.raises(ValueError, match="not configured"):
        Directory(Settings())


def test_default_ca_bundle(tmp_path: Path) -> None:
    missing, present = tmp_path / "missing.crt", tmp_path / "ca.crt"
    present.write_text("")
    assert ldap.default_ca_bundle([missing, present]) == present
    assert ldap.default_ca_bundle([missing]) is None


def test_member_filter() -> None:
    dn = "uid=a*b,ou=people,dc=example,dc=org"
    assert ldap.member_filter(None, dn, "a*b") == (
        r"(|(member=uid=a\2Ab,ou=people,dc=example,dc=org)"
        r"(uniqueMember=uid=a\2Ab,ou=people,dc=example,dc=org)(memberUid=a\2Ab))"
    )
    assert ldap.member_filter("memberuid", dn, "bob") == "(memberuid=bob)"
    assert ldap.member_filter("member", "uid=bob", "bob") == "(member=uid=bob)"
    in_chain = "member:1.2.840.113556.1.4.1941:"
    assert ldap.member_filter(in_chain, "cn=b", "b") == f"({in_chain}=cn=b)"


def test_may_log_in() -> None:
    entry = LdapUser("uid=a", "a", "A", frozenset({"folianto"}))
    settings = Settings(ldap_url="ldap://x", ldap_user_base=BASE, ldap_group_base=BASE)
    assert ldap.may_log_in(settings, entry)
    assert ldap.may_log_in(settings.model_copy(update={"ldap_required_group": "Folianto"}), entry)
    assert not ldap.may_log_in(settings.model_copy(update={"ldap_required_group": "x"}), entry)


# The directory


async def test_authenticate_reads_groups_of_every_kind(slapd: Slapd) -> None:
    alice = await directory(slapd).authenticate("Alice", "wonderland")
    assert alice == LdapUser(f"uid=alice,{PEOPLE}", "alice", "Alice Liddell", ALICE_GROUPS)
    bob = await directory(slapd).authenticate("bob", "can-we-fix-it")
    assert bob is not None
    assert bob.groups == {"folianto", "staff"}  # groupOfNames and posixGroup (memberUid)


async def test_one_member_attribute(slapd: Slapd) -> None:
    bob = await directory(slapd, ldap_group_member_attribute="memberUid").lookup("bob")
    assert bob is not None
    assert bob.groups == {"staff"}
    alice = await directory(slapd, ldap_group_member_attribute="member").lookup("alice")
    assert alice is not None
    assert alice.groups == {"folianto", "readers"}


@pytest.mark.parametrize(
    ("username", "password"),
    [
        ("alice", "wrong"),
        ("alice", ""),
        ("nobody", "wonderland"),
        ("*", "wonderland"),
        ("alice)(uid=*", "wonderland"),
    ],
)
async def test_authenticate_rejects(slapd: Slapd, username: str, password: str) -> None:
    assert await directory(slapd).authenticate(username, password) is None


async def test_username_must_be_unique(slapd: Slapd) -> None:
    ambiguous = directory(slapd, ldap_username_attribute="objectClass")
    assert await ambiguous.authenticate("inetOrgPerson", "x") is None
    with pytest.raises(ldap.NotUniqueError):
        await ambiguous.lookup("inetOrgPerson")


async def test_anonymous_search_and_no_groups(slapd: Slapd) -> None:
    anonymous = directory(slapd, ldap_bind_dn=None, ldap_bind_password=None, ldap_group_base=None)
    alice = await anonymous.authenticate("alice", "wonderland")
    assert alice is not None
    assert alice.groups == frozenset()
    assert await anonymous.group_names() == frozenset()


async def test_group_names(slapd: Slapd) -> None:
    assert await directory(slapd).group_names() == ALICE_GROUPS | {"staff"}


@pytest.mark.parametrize(
    "overrides",
    [
        {"ldap_url": "ldap://127.0.0.1:1"},
        {"ldap_bind_password": "wrong"},
        {"ldap_user_filter": "(broken"},
        {"ldap_ca_cert": Path("/nonexistent/ca.pem"), "ldap_start_tls": True},
    ],
    ids=["unreachable", "service-bind", "query", "tls"],
)
async def test_directory_unavailable(slapd: Slapd, overrides: dict[str, Any]) -> None:
    with pytest.raises(LdapUnavailableError):
        await directory(slapd, **overrides).authenticate("alice", "wonderland")


async def test_ldaps_and_start_tls(slapd: Slapd) -> None:
    for overrides in ({"ldap_url": slapd.ldaps_url}, {"ldap_start_tls": True}):
        assert await directory(slapd, **overrides).authenticate("alice", "wonderland")


async def test_tls_certificate_is_verified(slapd: Slapd, tmp_path: Path) -> None:
    other_ca = make_certificates(tmp_path)  # a CA that did not sign the server's certificate
    untrusted = directory(slapd, ldap_url=slapd.ldaps_url, ldap_ca_cert=other_ca)
    with pytest.raises(LdapUnavailableError):
        await untrusted.lookup("alice")
    unverified = directory(
        slapd, ldap_url=slapd.ldaps_url, ldap_ca_cert=other_ca, ldap_tls_verify=False
    )
    assert await unverified.lookup("alice") is not None


async def test_wrong_user_password_bind_error(
    slapd: Slapd, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Errors other than a wrong password while checking the password mean 'unavailable'."""
    target = directory(slapd)
    real_client = target._client

    def broken(dn: str | None, password: str | None) -> Any:
        client = real_client(dn, password)
        if dn and dn.startswith("uid="):
            client.set_url("ldap://127.0.0.1:1")
        return client

    monkeypatch.setattr(target, "_client", broken)
    with pytest.raises(LdapUnavailableError):
        await target.authenticate("alice", "wonderland")


# Folianto users


@pytest.fixture
async def groups(db: AsyncSession) -> dict[str, Group]:
    """Folianto groups: two named like LDAP groups, one that exists only in Folianto."""
    created = {name: Group(name=name, description="") for name in ("Readers", "staff", "local")}
    db.add_all(created.values())
    await db.commit()
    return created


async def ldap_login(
    db: AsyncSession, settings: Settings, username: str, password: str
) -> User | None:
    user = await ldap.login(db, settings, Directory(settings), username, password)
    await db.commit()
    return user


def names(user: User) -> set[str]:
    return {group.name for group in user.groups}


async def test_first_login_provisions_the_user(
    db: AsyncSession, slapd: Slapd, groups: dict[str, Group]
) -> None:
    settings = ldap_settings(slapd, ldap_admin_group="Folianto-Admins")
    alice = await ldap_login(db, settings, "alice", "wonderland")
    assert alice is not None
    assert (alice.username, alice.display_name, alice.source) == ("alice", "Alice Liddell", "ldap")
    assert alice.is_admin
    assert names(alice) == {"Readers"}
    # The password stored in Folianto is not the LDAP password and cannot be used.
    assert await accounts.authenticate(db, "alice", "wonderland") is None
    bob = await ldap_login(db, settings, "bob", "can-we-fix-it")
    assert bob is not None
    assert not bob.is_admin
    assert names(bob) == {"staff"}


async def test_groups_follow_the_directory(
    db: AsyncSession, slapd: Slapd, groups: dict[str, Group]
) -> None:
    settings = ldap_settings(slapd)
    alice = await ldap_login(db, settings, "alice", "wonderland")
    assert alice is not None
    alice.groups = [*alice.groups, groups["local"], groups["staff"]]
    await db.commit()
    readers = f"cn=readers,{GROUPS}"
    await slapd.remove_value(readers, "member", f"uid=alice,{PEOPLE}")
    try:
        alice = await ldap_login(db, settings, "alice", "wonderland")
    finally:
        await slapd.add_value(readers, "member", f"uid=alice,{PEOPLE}")
    assert alice is not None
    # "staff" is an LDAP group alice is not in; "local" exists only in Folianto.
    assert names(alice) == {"local"}
    assert not alice.is_admin  # unchanged without an administrator group


async def test_group_sync_can_be_switched_off(
    db: AsyncSession, slapd: Slapd, groups: dict[str, Group]
) -> None:
    alice = await ldap_login(
        db, ldap_settings(slapd, ldap_sync_groups=False), "alice", "wonderland"
    )
    assert alice is not None
    assert alice.groups == []


async def test_groups_can_be_created(
    db: AsyncSession, slapd: Slapd, groups: dict[str, Group]
) -> None:
    alice = await ldap_login(
        db, ldap_settings(slapd, ldap_create_groups=True), "alice", "wonderland"
    )
    assert alice is not None
    assert names(alice) == {"Readers", "folianto", "folianto-admins"}
    assert await db.scalar(select(func.count(Group.id))) == 5


async def test_required_group(db: AsyncSession, slapd: Slapd) -> None:
    settings = ldap_settings(slapd, ldap_required_group="folianto")
    assert await ldap_login(db, settings, "carol", "higher-further") is None
    assert await accounts.user_by_name(db, "carol") is None
    assert await ldap_login(db, settings, "bob", "can-we-fix-it") is not None


async def test_without_auto_provisioning(db: AsyncSession, slapd: Slapd) -> None:
    settings = ldap_settings(slapd, ldap_auto_provision=False)
    assert await ldap_login(db, settings, "alice", "wonderland") is None
    await accounts.create_user(db, "alice", "unused-password", source="ldap")
    await db.commit()
    assert await ldap_login(db, settings, "alice", "wonderland") is not None


async def test_wrong_password_changes_nothing(db: AsyncSession, slapd: Slapd) -> None:
    assert await ldap_login(db, ldap_settings(slapd), "alice", "wrong") is None
    assert await accounts.user_by_name(db, "alice") is None


async def test_disabled_and_local_accounts_are_refused(db: AsyncSession, slapd: Slapd) -> None:
    settings = ldap_settings(slapd)
    await accounts.create_user(db, "carol", "local-password")  # a local account
    alice = await accounts.create_user(db, "alice", "unused-password", source="oauth")
    alice.is_active = False
    await db.commit()
    assert await ldap_login(db, settings, "carol", "higher-further") is None
    assert await ldap_login(db, settings, "alice", "wonderland") is None
    assert alice.source == "ldap"  # taken over from the identity provider


async def test_password_login_chooses_the_account_source(
    db: AsyncSession, slapd: Slapd, admin: User
) -> None:
    settings = ldap_settings(slapd)
    # The local administrator logs in with the Folianto password, never against LDAP, even if a
    # directory user has the same name, and even when the directory is down.
    down = Directory(ldap_settings(slapd, ldap_url="ldap://127.0.0.1:1"))
    assert await password_login(db, settings, down, "admin", ADMIN_PASSWORD) == admin
    assert (
        await password_login(db, settings, Directory(settings), "admin", "directory-admin") is None
    )
    # Others log in through LDAP; without a directory only local accounts can log in.
    assert await password_login(db, settings, Directory(settings), "alice", "wonderland")
    assert await password_login(db, settings, None, "alice", "wonderland") is None
    assert await password_login(db, settings, Directory(settings), "alice", "wrong") is None
    with pytest.raises(LdapUnavailableError):
        await password_login(db, settings, down, "alice", "wonderland")


async def test_sync_users(db: AsyncSession, slapd: Slapd, groups: dict[str, Group]) -> None:
    settings = ldap_settings(slapd, ldap_required_group="folianto")
    target = Directory(settings)
    assert await ldap.sync_users(db, settings, target) == ldap.SyncResult()
    dn = await slapd.add_person("dora", "Dora Explorer", "map-and-backpack")
    folianto = f"cn=folianto,{GROUPS}"
    await slapd.add_value(folianto, "member", dn)
    try:
        for username, password in (("alice", "wonderland"), ("dora", "map-and-backpack")):
            user = await ldap_login(db, settings, username, password)
            assert user is not None
            await accounts.start_session(db, user, 1)
        bob = await ldap_login(db, settings, "bob", "can-we-fix-it")
        assert bob is not None
        await db.commit()
        await slapd.remove_value(folianto, "member", f"uid=bob,{PEOPLE}")
        await slapd.remove_value(f"cn=readers,{GROUPS}", "member", f"uid=alice,{PEOPLE}")
        await slapd.delete(dn)

        result = await ldap.sync_users(db, settings, target)
        await db.commit()
    finally:
        await slapd.add_value(folianto, "member", f"uid=bob,{PEOPLE}")
        await slapd.add_value(f"cn=readers,{GROUPS}", "member", f"uid=alice,{PEOPLE}")
    assert result == ldap.SyncResult(updated=1, disabled=2)
    users = {user.username: user for user in await db.scalars(select(User))}
    assert users["alice"].is_active
    assert names(users["alice"]) == set()
    assert not users["bob"].is_active
    assert not users["dora"].is_active
    sessions = await db.scalars(select(Session.user_id))
    assert set(sessions) == {users["alice"].id}

    down = Directory(ldap_settings(slapd, ldap_url="ldap://127.0.0.1:1"))
    with pytest.raises(LdapUnavailableError):
        await ldap.sync_users(db, settings, down)


class FakeDirectory(Directory):
    """Answers from a dictionary; a name that is not in it is not in the directory either."""

    def __init__(self, settings: Settings, entries: dict[str, LdapUser | Exception]) -> None:
        super().__init__(settings)
        self.entries = entries

    async def lookup(self, username: str) -> LdapUser | None:
        entry = self.entries.get(username)
        if isinstance(entry, Exception):
            raise entry
        return entry

    async def group_names(self) -> frozenset[str]:
        return frozenset()


def entry(username: str, display_name: str = "New name", *groups: str) -> LdapUser:
    return LdapUser(f"uid={username}", username, display_name, frozenset(groups))


async def active_users(db: AsyncSession, *usernames: str) -> dict[str, User]:
    return {
        name: await accounts.create_user(db, name, "unused-password", source="ldap")
        for name in usernames
    }


async def test_sync_goes_on_after_a_problem_with_one_user(db: AsyncSession) -> None:
    settings = Settings(ldap_url="ldap://x", ldap_user_base=BASE)
    users = await active_users(db, "bad", "good", "twice")
    target = FakeDirectory(
        settings,
        {
            "bad": entry("bad", "x" * 200),  # does not fit into its column
            "good": entry("good"),
            "twice": ldap.NotUniqueError("2 entries"),
        },
    )
    assert await ldap.sync_users(db, settings, target) == ldap.SyncResult(updated=1, failed=2)
    await db.commit()
    for user in users.values():
        await db.refresh(user)
    assert users["good"].display_name == "New name"
    assert users["bad"].display_name == "bad"
    assert all(user.is_active for user in users.values())


async def test_sync_does_not_disable_most_users(
    db: AsyncSession, caplog: pytest.LogCaptureFixture
) -> None:
    settings = Settings(ldap_url="ldap://x", ldap_user_base=BASE)
    users = await active_users(db, "a", "b", "c", "d")
    target = FakeDirectory(settings, {"a": entry("a")})
    assert await ldap.sync_users(db, settings, target) == ldap.SyncResult(updated=1, kept=3)
    assert all(user.is_active for user in users.values())
    assert "FOLIANTO_LDAP_SYNC_MAX_DISABLED_PERCENT" in caplog.text

    confirmed = settings.model_copy(update={"ldap_sync_max_disabled_percent": 100})
    assert await ldap.sync_users(db, confirmed, target) == ldap.SyncResult(updated=1, disabled=3)


async def test_names_that_do_not_fit(db: AsyncSession) -> None:
    settings = Settings(ldap_url="ldap://x", ldap_user_base=BASE, ldap_create_groups=True)
    assert await ldap.apply(db, settings, entry("u" * 65), frozenset()) is None
    user = await ldap.apply(db, settings, entry("anna", "Anna", "g" * 65, "short"), frozenset())
    assert user is not None
    assert names(user) == {"short"}


async def test_long_display_name_is_cut(slapd: Slapd) -> None:
    dn = await slapd.add_person("long", "L" * 200, "password-of-long")
    try:
        found = await directory(slapd).lookup("long")
    finally:
        await slapd.delete(dn)
    assert found is not None
    assert found.display_name == "L" * 128


# Background job


def test_sync_job_is_registered() -> None:
    registered = jobs.app.periodic_registry.periodic_tasks
    assert registered[("folianto.ldap_sync", "ldap_sync")].cron == "*/15 * * * *"


def use_settings(monkeypatch: pytest.MonkeyPatch, settings: Settings) -> None:
    for name, value in settings.model_dump(exclude_unset=True).items():
        if hasattr(value, "get_secret_value"):
            value = value.get_secret_value()
        monkeypatch.setenv(f"FOLIANTO_{name.upper()}", str(value))
    _clear_caches()


async def test_sync_job(db: AsyncSession, slapd: Slapd, monkeypatch: pytest.MonkeyPatch) -> None:
    assert await jobs.ldap_sync(0) is None  # LDAP is off
    use_settings(monkeypatch, ldap_settings(slapd, ldap_sync_interval_minutes=0))
    assert await jobs.ldap_sync(0) is None  # synchronisation is off
    use_settings(monkeypatch, ldap_settings(slapd, ldap_sync_interval_minutes=5))
    assert await jobs.ldap_sync(0) == ldap.SyncResult()
    user = await accounts.create_user(db, "ghost", "unused-password", source="ldap")
    await db.commit()
    assert await jobs.ldap_sync(0) == ldap.SyncResult(disabled=1)
    await db.refresh(user)
    assert not user.is_active
    user.is_active = True
    await db.commit()
    use_settings(monkeypatch, ldap_settings(slapd, ldap_url="ldap://127.0.0.1:1"))
    assert await jobs.ldap_sync(0) is None  # directory down: nothing changes
    await db.refresh(user)
    assert user.is_active


# API


@pytest.fixture
async def ldap_client(
    db: AsyncSession,
    queue: testing.InMemoryConnector,
    slapd: Slapd,
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[httpx.AsyncClient]:
    use_settings(monkeypatch, ldap_settings(slapd, ldap_required_group="folianto"))
    async with (
        jobs.app.open_async(),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app(get_settings())),
            base_url="http://testserver",
        ) as http,
    ):
        yield http


async def test_api_login_with_ldap(ldap_client: httpx.AsyncClient, admin: User) -> None:
    refused = await ldap_client.post(
        "/api/v1/session", json={"username": "carol", "password": "higher-further"}
    )
    assert refused.status_code == 401
    await login(ldap_client, "alice", "wonderland")
    assert (await ldap_client.get("/api/v1/info")).json()["ldap_enabled"] is True
    me = (await ldap_client.get("/api/v1/session")).json()
    assert (me["username"], me["source"]) == ("alice", "ldap")
    change = await ldap_client.put(
        "/api/v1/session/password",
        json={"current_password": "wonderland", "new_password": "new-password"},
    )
    assert change.status_code == 409

    ldap_client.cookies.clear()
    await login(ldap_client, "admin", ADMIN_PASSWORD)
    users = {user["username"]: user for user in (await ldap_client.get("/api/v1/users")).json()}
    assert (users["admin"]["source"], users["alice"]["source"]) == ("local", "ldap")
    reset = await ldap_client.patch(
        f"/api/v1/users/{users['alice']['id']}", json={"password": "new-password"}
    )
    assert reset.status_code == 409


async def test_api_login_when_the_directory_is_down(
    db: AsyncSession,
    queue: testing.InMemoryConnector,
    slapd: Slapd,
    monkeypatch: pytest.MonkeyPatch,
    admin: User,
) -> None:
    use_settings(monkeypatch, ldap_settings(slapd, ldap_url="ldap://127.0.0.1:1"))
    async with (
        jobs.app.open_async(),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app(get_settings())),
            base_url="http://testserver",
        ) as http,
    ):
        down = await http.post("/api/v1/session", json={"username": "alice", "password": "x"})
        assert down.status_code == 503
        await login(http, "admin", ADMIN_PASSWORD)  # the local fallback still works


async def test_api_info_without_ldap(admin_client: httpx.AsyncClient) -> None:
    assert (await admin_client.get("/api/v1/info")).json()["ldap_enabled"] is False


async def test_without_a_ca_bundle(slapd: Slapd, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ldap, "default_ca_bundle", lambda: None)
    assert await directory(slapd, ldap_ca_cert=None).lookup("alice") is not None


@pytest.mark.parametrize("password", ["", "\0", "\0secret", "secret\0", "anna-password\0junk"])
async def test_passwords_the_ldap_library_would_cut_short_are_refused(password: str) -> None:
    """They must not reach the directory: it may accept a bind with an empty password."""
    unreachable = ldap.Directory(Settings(ldap_url="ldap://127.0.0.1:1", ldap_user_base="dc=x"))
    assert await unreachable.authenticate("anna", password) is None
    assert await unreachable._password_ok("uid=anna,dc=x", password) is False
