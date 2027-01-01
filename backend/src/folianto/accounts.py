"""Users, groups, login sessions and the first-run setup."""

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from folianto.logs import untrusted
from folianto.models import ApiToken, AppState, Group, Session, User
from folianto.security import (
    hash_password_async,
    new_session_token,
    token_hash,
    verify_password_async,
)

log = logging.getLogger(__name__)

SETUP_KEY = "setup_completed"

# Colour themes of the web interface; "system" follows the browser's light or dark setting.
THEMES = ("system", "light", "dark")


class AccountError(Exception):
    """A request that conflicts with existing accounts (duplicate name, setup done, ...)."""


async def setup_completed(db: AsyncSession) -> bool:
    """Return True once the first administrator has been created."""
    return await db.get(AppState, SETUP_KEY) is not None


async def complete_setup(db: AsyncSession, username: str, password: str, display_name: str) -> User:
    """Create the first administrator and lock the setup. Fails if setup is already done."""
    if await setup_completed(db):
        raise AccountError("setup has already been completed")
    user = await create_user(db, username, password, display_name, is_admin=True)
    db.add(AppState(key=SETUP_KEY, value=datetime.now(UTC).isoformat()))
    await db.flush()
    log.info("setup completed", extra={"admin": username})
    return user


async def create_user(
    db: AsyncSession,
    username: str,
    password: str,
    display_name: str = "",
    *,
    is_admin: bool = False,
    groups: list[Group] | None = None,
    source: str = "local",
) -> User:
    """Create a user. Usernames are unique (case-insensitive) and stored in lower case."""
    username = username.strip().lower()
    if await user_by_name(db, username) is not None:
        raise AccountError(f"user {username!r} already exists")
    user = User(
        username=username,
        display_name=display_name or username,
        password_hash=await hash_password_async(password),
        is_admin=is_admin,
        is_active=True,
        source=source,
        groups=groups or [],
    )
    db.add(user)
    await db.flush()
    log.info(
        "user created", extra={"user": untrusted(username), "admin": is_admin, "source": source}
    )
    return user


async def user_by_name(db: AsyncSession, username: str) -> User | None:
    return await db.scalar(select(User).where(User.username == username.strip().lower()))


async def set_password(
    db: AsyncSession, user: User, password: str, *, revoke_tokens: bool = True
) -> None:
    """Change a user's password and end all of their sessions. Their access tokens are revoked
    as well unless ``revoke_tokens`` is False: whoever knew the password may have made one."""
    user.password_hash = await hash_password_async(password)
    await end_access(db, user, revoke_tokens=revoke_tokens)
    await db.flush()
    log.info("password changed", extra={"user": user.username, "tokens_revoked": revoke_tokens})


async def end_access(db: AsyncSession, user: User, *, revoke_tokens: bool) -> None:
    """End all sessions of ``user`` and, if asked to, revoke their access tokens."""
    await db.execute(delete(Session).where(Session.user_id == user.id))
    if revoke_tokens:
        await db.execute(delete(ApiToken).where(ApiToken.user_id == user.id))


async def set_active(db: AsyncSession, user: User, active: bool) -> None:
    """Enable or disable a user. Disabling ends their sessions and revokes their tokens, so
    enabling the user again does not bring old access back."""
    if user.is_active and not active:
        await end_access(db, user, revoke_tokens=True)
    user.is_active = active
    await db.flush()


async def set_theme(db: AsyncSession, user: User, theme: str) -> None:
    """Change the colour theme the web interface uses for this user."""
    if theme not in THEMES:
        raise AccountError(f"unknown theme: {theme}")
    user.theme = theme
    await db.flush()
    log.info("theme changed", extra={"user": user.username, "theme": untrusted(theme)})


async def authenticate(db: AsyncSession, username: str, password: str) -> User | None:
    """Return the active local user with these credentials, or None.

    Only local accounts have a usable password in Folianto; LDAP and OAuth users log in
    elsewhere. Finding no such account takes as long as a wrong password.
    """
    user = await user_by_name(db, username)
    if user is not None and (user.source != "local" or not user.is_active):
        user = None
    if not await verify_password_async(user.password_hash if user else None, password):
        log.warning("login failed", extra={"user": untrusted(username)})
        return None
    return user


async def start_session(db: AsyncSession, user: User, days: int) -> str:
    """Create a session for ``user`` and return its token (for the cookie)."""
    token = new_session_token()
    db.add(
        Session(
            token_hash=token_hash(token),
            user_id=user.id,
            expires_at=datetime.now(UTC) + timedelta(days=days),
        )
    )
    await db.flush()
    log.info("login", extra={"user": user.username})
    return token


async def session_user(db: AsyncSession, token: str) -> User | None:
    """Return the active user of a valid, unexpired session token, or None."""
    session = await db.get(Session, token_hash(token))
    if session is None or session.expires_at <= datetime.now(UTC) or not session.user.is_active:
        return None
    return session.user


async def end_session(db: AsyncSession, token: str) -> None:
    await db.execute(delete(Session).where(Session.token_hash == token_hash(token)))
    await db.flush()


async def purge_expired_sessions(db: AsyncSession) -> int:
    """Delete expired sessions and return how many there were."""
    result = await db.execute(delete(Session).where(Session.expires_at <= datetime.now(UTC)))
    return int(result.rowcount or 0)  # type: ignore[attr-defined]
