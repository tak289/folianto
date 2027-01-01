"""Login with an LDAP directory account.

Folianto searches the user with a service account (or anonymously), checks the password by
binding as the user and reads the user's groups. Users are created on their first login and
their memberships of Folianto groups that are named like LDAP groups follow the directory, so
library access is managed in LDAP. A background job re-checks LDAP users regularly, so that
users who lose access are disabled without waiting for their next login.

Local accounts (``source == "local"``), such as the first administrator, always log in with
their Folianto password and never ask the directory; they keep working when LDAP is down.
"""

import logging
import secrets
from collections.abc import AsyncIterator, Awaitable, Iterable
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import cast

import bonsai
from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from folianto import accounts
from folianto.config import Settings
from folianto.logs import untrusted
from folianto.models import Group, Session, User

log = logging.getLogger(__name__)

SOURCE = "ldap"
# Lengths of the database columns.
MAX_NAME = 64
MAX_DISPLAY_NAME = 128
MANY_USERS = 3  # fewer users than this may all lose access at once

# Where the common distributions keep their CA bundle. The LDAP library brings its own TLS
# library, which does not know the system's certificate store.
CA_BUNDLES = (
    Path("/etc/ssl/certs/ca-certificates.crt"),  # Debian, Ubuntu, Arch, Alpine
    Path("/etc/pki/tls/certs/ca-bundle.crt"),  # Fedora, RHEL
    Path("/etc/ssl/ca-bundle.pem"),  # openSUSE
    Path("/etc/ssl/cert.pem"),
)

# Member attributes that hold a DN, and the one that holds the username (RFC 2307).
DN_MEMBER_ATTRIBUTES = ("member", "uniqueMember")
UID_MEMBER_ATTRIBUTE = "memberUid"


class LdapUnavailableError(Exception):
    """The directory could not be asked: not reachable, TLS failed or the service bind failed."""


class NotUniqueError(Exception):
    """Several directory entries have the same username."""


@dataclass(frozen=True)
class LdapUser:
    """A user as the directory describes them."""

    dn: str
    username: str
    display_name: str
    groups: frozenset[str] = field(default_factory=frozenset)  # group names, lower case


@dataclass
class SyncResult:
    updated: int = 0
    disabled: int = 0
    failed: int = 0  # could not be checked or stored
    kept: int = 0  # seem to have lost access, but are too many to be true


def default_ca_bundle(candidates: Iterable[Path] = CA_BUNDLES) -> Path | None:
    """The first CA bundle of the system that exists, or None."""
    return next((path for path in candidates if path.is_file()), None)


def usable_password(password: str) -> bool:
    """Whether the directory may be asked to check this password at all.

    A bind with an empty password is an "unauthenticated bind", which some directories accept
    for every user. The LDAP library ends the password at the first NUL character, so a password
    with one would be cut short, possibly to an empty one.
    """
    return bool(password) and "\0" not in password


def member_filter(attribute: str | None, dn: str, username: str) -> str:
    """Filter for the groups that list a user, by DN or by username (``memberUid``)."""

    def clause(name: str) -> str:
        value = username if name.lower() == UID_MEMBER_ATTRIBUTE.lower() else dn
        return f"({name}={bonsai.escape_filter_exp(value)})"

    if attribute is not None:
        return clause(attribute)
    names = (*DN_MEMBER_ATTRIBUTES, UID_MEMBER_ATTRIBUTE)
    return "(|" + "".join(clause(name) for name in names) + ")"


def _first(entry: bonsai.LDAPEntry, attribute: str) -> str:
    values = entry.get(attribute) or []
    return str(values[0]) if values else ""


class Directory:
    """Queries the LDAP server configured in the settings."""

    def __init__(self, settings: Settings) -> None:
        if settings.ldap_url is None or settings.ldap_user_base is None:
            raise ValueError("LDAP is not configured")
        self.settings = settings
        self.url = settings.ldap_url
        self.user_base = settings.ldap_user_base

    def _client(self, dn: str | None, password: str | None) -> bonsai.LDAPClient:
        settings = self.settings
        client = bonsai.LDAPClient(self.url, tls=settings.ldap_start_tls)
        client.set_cert_policy("demand" if settings.ldap_tls_verify else "never")
        ca_cert = settings.ldap_ca_cert or default_ca_bundle()
        if ca_cert is not None:
            client.set_ca_cert(str(ca_cert))
        client.set_server_chase_referrals(False)
        if dn is not None and password is not None:
            client.set_credentials("SIMPLE", user=dn, password=password)
        return client

    @asynccontextmanager
    async def _connection(self) -> AsyncIterator[bonsai.LDAPConnection]:
        """A connection bound with the service account (or anonymous)."""
        password = self.settings.ldap_bind_password
        client = self._client(
            self.settings.ldap_bind_dn, password.get_secret_value() if password else None
        )
        try:
            connection = await client.connect(
                is_async=True, timeout=self.settings.ldap_timeout_seconds
            )
        except bonsai.LDAPError as error:
            log.error("LDAP server not available", extra={"url": self.url, "error": str(error)})
            raise LdapUnavailableError(f"LDAP server not available: {error}") from error
        try:
            yield connection
        except bonsai.LDAPError as error:
            log.error("LDAP query failed", extra={"url": self.url, "error": str(error)})
            raise LdapUnavailableError(f"LDAP query failed: {error}") from error
        finally:
            connection.close()

    async def _search(
        self, connection: bonsai.LDAPConnection, base: str, filter_exp: str, attributes: list[str]
    ) -> list[bonsai.LDAPEntry]:
        # On an asynchronous connection, search() returns an awaitable; the stubs do not say so.
        pending = cast(
            "Awaitable[list[bonsai.LDAPEntry]]",
            connection.search(
                base,
                bonsai.LDAPSearchScope.SUBTREE,
                filter_exp,
                attrlist=attributes,
                timeout=self.settings.ldap_timeout_seconds,
            ),
        )
        return await pending

    async def _find_user(
        self, connection: bonsai.LDAPConnection, username: str
    ) -> bonsai.LDAPEntry | None:
        """The entry with this username, None without one. Raises :class:`NotUniqueError`."""
        settings = self.settings
        name = bonsai.escape_filter_exp(username.strip())
        filter_exp = f"(&{settings.ldap_user_filter}({settings.ldap_username_attribute}={name}))"
        entries = await self._search(
            connection,
            self.user_base,
            filter_exp,
            [settings.ldap_username_attribute, settings.ldap_display_name_attribute],
        )
        if len(entries) > 1:
            log.warning(
                "LDAP username is not unique",
                extra={"user": untrusted(username), "count": len(entries)},
            )
            raise NotUniqueError(f"{len(entries)} directory entries have the same username")
        return entries[0] if entries else None

    async def _groups(
        self, connection: bonsai.LDAPConnection, dn: str, username: str
    ) -> frozenset[str]:
        settings = self.settings
        if not settings.ldap_group_base:
            return frozenset()
        filter_exp = (
            f"(&{settings.ldap_group_filter}"
            f"{member_filter(settings.ldap_group_member_attribute, dn, username)})"
        )
        entries = await self._search(
            connection, settings.ldap_group_base, filter_exp, [settings.ldap_group_name_attribute]
        )
        names = (_first(entry, settings.ldap_group_name_attribute) for entry in entries)
        return frozenset(name.lower() for name in names if name)

    async def _user(self, connection: bonsai.LDAPConnection, entry: bonsai.LDAPEntry) -> LdapUser:
        settings = self.settings
        dn = str(entry.dn)
        username = _first(entry, settings.ldap_username_attribute).lower()
        return LdapUser(
            dn=dn,
            username=username,
            display_name=(_first(entry, settings.ldap_display_name_attribute) or username)[
                :MAX_DISPLAY_NAME
            ],
            groups=await self._groups(connection, dn, username),
        )

    async def _password_ok(self, dn: str, password: str) -> bool:
        if not usable_password(password):
            return False
        client = self._client(dn, password)
        try:
            connection = await client.connect(
                is_async=True, timeout=self.settings.ldap_timeout_seconds
            )
        except bonsai.AuthenticationError:
            return False
        except bonsai.LDAPError as error:
            raise LdapUnavailableError(f"LDAP bind failed: {error}") from error
        connection.close()
        return True

    async def authenticate(self, username: str, password: str) -> LdapUser | None:
        """The directory user with these credentials, or None.

        Raises :class:`LdapUnavailableError` when the directory cannot be asked.
        """
        if not usable_password(password):
            return None
        async with self._connection() as connection:
            try:
                entry = await self._find_user(connection, username)
            except NotUniqueError:
                return None
            if entry is None:
                log.info("LDAP user not found", extra={"user": untrusted(username)})
                return None
            if not await self._password_ok(str(entry.dn), password):
                log.warning("LDAP password wrong", extra={"user": untrusted(username)})
                return None
            return await self._user(connection, entry)

    async def lookup(self, username: str) -> LdapUser | None:
        """The directory user named ``username`` (without checking a password), or None.

        Raises :class:`NotUniqueError` if there are several.
        """
        async with self._connection() as connection:
            entry = await self._find_user(connection, username)
            return None if entry is None else await self._user(connection, entry)

    async def group_names(self) -> frozenset[str]:
        """The names (lower case) of all groups under the group base."""
        settings = self.settings
        if not settings.ldap_group_base:
            return frozenset()
        async with self._connection() as connection:
            entries = await self._search(
                connection,
                settings.ldap_group_base,
                settings.ldap_group_filter,
                [settings.ldap_group_name_attribute],
            )
        names = (_first(entry, settings.ldap_group_name_attribute) for entry in entries)
        return frozenset(name.lower() for name in names if name)


def may_log_in(settings: Settings, entry: LdapUser) -> bool:
    """Whether the directory allows this user into Folianto (the required group)."""
    required = settings.ldap_required_group
    return required is None or required.lower() in entry.groups


async def _sync_groups(
    db: AsyncSession, settings: Settings, user: User, entry: LdapUser, ldap_groups: frozenset[str]
) -> None:
    """Make the user's memberships of LDAP-named Folianto groups match the directory.

    Memberships of Folianto groups without an LDAP group of the same name stay as they are.
    """
    if settings.ldap_create_groups:
        existing = {name.lower() for name in await db.scalars(select(Group.name))}
        for name in sorted(entry.groups - existing):
            if len(name) > MAX_NAME:
                log.warning("LDAP group name is too long", extra={"group": untrusted(name)})
                continue
            db.add(Group(name=name, description="Created from LDAP"))
            log.info("group created from LDAP", extra={"group": name})
        await db.flush()
    managed = ldap_groups | entry.groups
    kept = [group for group in user.groups if group.name.lower() not in managed]
    wanted = list(await db.scalars(select(Group).order_by(Group.name)))
    joined = [group for group in wanted if group.name.lower() in entry.groups]
    before = {group.name for group in user.groups}
    user.groups = kept + joined
    after = {group.name for group in user.groups}
    if before != after:
        log.info(
            "LDAP groups synchronised",
            extra={
                "user": user.username,
                "joined": sorted(after - before),
                "left": sorted(before - after),
            },
        )


async def apply(
    db: AsyncSession, settings: Settings, entry: LdapUser, ldap_groups: frozenset[str]
) -> User | None:
    """Create or update the Folianto user of a directory user who may log in.

    Returns None if the user may not log in: not in the required group, no account and
    auto-provisioning is off, a local account of the same name exists, or the account is
    disabled in Folianto.
    """
    if not may_log_in(settings, entry):
        log.warning("LDAP user not in the required group", extra={"user": entry.username})
        return None
    if len(entry.username) > MAX_NAME:
        log.warning("LDAP username is too long", extra={"user": untrusted(entry.username)})
        return None
    user = await accounts.user_by_name(db, entry.username)
    if user is None:
        if not settings.ldap_auto_provision:
            log.warning("LDAP user has no Folianto account", extra={"user": entry.username})
            return None
        # The password stored in Folianto is never used for LDAP users.
        user = await accounts.create_user(
            db, entry.username, secrets.token_urlsafe(32), entry.display_name, source=SOURCE
        )
        log.info("user provisioned from LDAP", extra={"user": entry.username})
    elif user.source == "local":
        log.warning("a local account has this LDAP username", extra={"user": entry.username})
        return None
    else:
        user.source = SOURCE
    if not user.is_active:
        log.warning("LDAP user is disabled in Folianto", extra={"user": entry.username})
        return None
    user.display_name = entry.display_name
    if settings.ldap_admin_group:
        user.is_admin = settings.ldap_admin_group.lower() in entry.groups
    if settings.ldap_sync_groups:
        await _sync_groups(db, settings, user, entry, ldap_groups)
    await db.flush()
    return user


async def login(
    db: AsyncSession, settings: Settings, directory: Directory, username: str, password: str
) -> User | None:
    """Log in a directory user: check the password in LDAP, then create or update the user.

    Raises :class:`LdapUnavailableError` when the directory cannot be asked.
    """
    entry = await directory.authenticate(username, password)
    if entry is None:
        return None
    ldap_groups = await directory.group_names() if settings.ldap_sync_groups else frozenset()
    return await apply(db, settings, entry, ldap_groups)


async def disable(db: AsyncSession, user: User, reason: str) -> None:
    """Disable an LDAP user who lost access and end their sessions."""
    user.is_active = False
    await db.execute(delete(Session).where(Session.user_id == user.id))
    log.warning("LDAP user disabled", extra={"user": user.username, "reason": reason})


async def sync_users(db: AsyncSession, settings: Settings, directory: Directory) -> SyncResult:
    """Re-check every active LDAP user against the directory.

    Users who are no longer in the directory or no longer in the required group are disabled;
    an administrator can enable them again. The others get their name, administrator flag and
    groups updated. Raises :class:`LdapUnavailableError` (and changes nothing) when the directory
    cannot be asked.

    A problem with one user does not stop the others. If most users seem to have lost access, a
    mistake in the directory or in the settings is more likely, so nobody is disabled then.
    """
    result = SyncResult()
    users = list(
        await db.scalars(select(User).where(User.source == SOURCE, User.is_active.is_(True)))
    )
    if not users:
        return result
    ldap_groups = await directory.group_names() if settings.ldap_sync_groups else frozenset()
    lost: list[tuple[User, str]] = []
    for user in users:
        username = user.username
        try:
            entry = await directory.lookup(username)
            if entry is None:
                lost.append((user, "not in the directory"))
                continue
            if not may_log_in(settings, entry):
                lost.append((user, "not in the required group"))
                continue
            async with db.begin_nested():
                await apply(db, settings, entry, ldap_groups)
        except (NotUniqueError, SQLAlchemyError):
            log.exception("LDAP user not synchronised", extra={"user": untrusted(username)})
            result.failed += 1
        else:
            result.updated += 1
    limit = settings.ldap_sync_max_disabled_percent
    if len(lost) >= MANY_USERS and len(lost) * 100 > limit * len(users):
        log.error(
            "too many LDAP users would be disabled, so none is; if this is right, raise "
            "FOLIANTO_LDAP_SYNC_MAX_DISABLED_PERCENT",
            extra={"lost": len(lost), "users": len(users), "limit_percent": limit},
        )
        result.kept = len(lost)
    else:
        for user, reason in lost:
            await disable(db, user, reason)
        result.disabled = len(lost)
    await db.flush()
    log.info("LDAP users synchronised", extra=asdict(result))
    return result
