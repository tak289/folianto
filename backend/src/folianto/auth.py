"""Who is making a request: a browser session, a personal access token or an external token.

The same rules apply wherever a request comes from (REST API, MCP over HTTP or stdio): a
principal reads exactly the libraries its user may read. Bearer tokens (personal or external)
only carry read access; administration needs a browser session.
"""

import logging
import secrets
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from folianto import accounts, ldap, tokens
from folianto.config import Settings
from folianto.logs import untrusted
from folianto.models import User
from folianto.oauth import ExternalIdentity, OAuthError, OAuthValidator

log = logging.getLogger(__name__)

Method = Literal["session", "token", "oauth"]


@dataclass(frozen=True)
class Principal:
    user: User
    method: Method
    scopes: frozenset[str]

    def allows(self, scope: str) -> bool:
        """Sessions may do everything their user may; tokens only what their scopes allow."""
        return self.method == "session" or scope in self.scopes


class AuthError(Exception):
    """A Bearer token was rejected. ``error`` is the RFC 6750 error code."""

    def __init__(self, message: str, error: str = "invalid_token") -> None:
        super().__init__(message)
        self.error = error


def bearer_token(authorization: str | None) -> str | None:
    """The token of an ``Authorization: Bearer <token>`` header, or None."""
    if not authorization:
        return None
    scheme, _, value = authorization.partition(" ")
    if scheme.lower() != "bearer" or not value.strip():
        return None
    return value.strip()


async def bearer_principal(
    db: AsyncSession, token: str, settings: Settings, validator: OAuthValidator | None
) -> Principal:
    """Resolve a Bearer token to a principal, or raise :class:`AuthError`."""
    if tokens.is_personal_token(token):
        api_token = await tokens.authenticate_token(db, token)
        if api_token is None:
            raise AuthError("unknown, expired or revoked token")
        return Principal(api_token.user, "token", frozenset(api_token.scopes))
    if validator is None:
        raise AuthError("unknown token")
    try:
        identity = await validator.validate(token)
    except OAuthError as error:
        raise AuthError(str(error), error.error) from error
    user = await oauth_user(db, settings, identity)
    if user is None or not user.is_active:
        raise AuthError(f"no active Folianto user {identity.username!r}")
    return Principal(user, "oauth", identity.scopes | {tokens.SCOPE_DOCUMENTS_READ})


async def oauth_user(
    db: AsyncSession, settings: Settings, identity: ExternalIdentity
) -> User | None:
    """The user an external identity belongs to, or None. Raises :class:`AuthError` if there is
    an account of this name that the identity may not use.

    The first token links the identity to the account of the same name; from then on the
    provider's subject decides, not the name. At some providers people choose their own user
    name, so local accounts and administrators are linked only if an administrator allowed it.
    """
    user = await db.scalar(select(User).where(User.oauth_identity == identity.key))
    if user is not None:
        return user
    user = await accounts.user_by_name(db, identity.username)
    if user is None:
        if not settings.oauth_auto_provision:
            return None
        # The user logs in through the identity provider only; the local password is unusable.
        user = await accounts.create_user(
            db, identity.username, secrets.token_urlsafe(32), identity.username, source="oauth"
        )
        log.info("user provisioned from identity provider", extra={"user": identity.username})
    elif user.oauth_identity is not None:
        log.warning("account belongs to another OAuth identity", extra={"user": user.username})
        raise AuthError(f"the Folianto user {user.username!r} belongs to another login")
    elif not user.is_active:
        return None
    elif not user.oauth_login and (user.source == "local" or user.is_admin):
        log.warning("OAuth login not allowed for this account", extra={"user": user.username})
        raise AuthError(
            f"the Folianto user {user.username!r} does not allow external login; an "
            "administrator can switch it on"
        )
    user.oauth_identity = identity.key
    await db.flush()
    log.info("OAuth identity linked", extra={"user": user.username})
    return user


async def password_login(
    db: AsyncSession,
    settings: Settings,
    directory: ldap.Directory | None,
    username: str,
    password: str,
) -> User | None:
    """The user who logs in with this username and password, or None.

    Local accounts check the password stored in Folianto, all others (and unknown users) the
    LDAP directory, if one is configured. Raises :class:`ldap.LdapUnavailableError` when the
    directory is needed but cannot be asked.
    """
    if "\0" in username:
        return None  # no account can have such a name, and PostgreSQL refuses to look for it
    user = await accounts.user_by_name(db, username)
    if directory is None or (user is not None and user.source == "local"):
        return await accounts.authenticate(db, username, password)
    user = await ldap.login(db, settings, directory, username, password)
    if user is None:
        log.warning("login failed", extra={"user": untrusted(username), "source": ldap.SOURCE})
    return user
