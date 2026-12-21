"""Personal access tokens: long-lived Bearer tokens for agents and scripts.

A token is shown once when it is created; the database keeps only its SHA-256 hash and a
short prefix to recognise it in lists. Tokens carry scopes; ``documents:read`` allows reading
everything the owner may read, and nothing else.
"""

import logging
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from folianto.models import ApiToken, User
from folianto.security import token_hash

log = logging.getLogger(__name__)

TOKEN_PREFIX = "fol_"  # noqa: S105 - marks the token type, not a secret
SCOPE_DOCUMENTS_READ = "documents:read"
SCOPES = frozenset({SCOPE_DOCUMENTS_READ})
# Writing ``last_used_at`` on every request would turn reads into writes.
LAST_USED_RESOLUTION = timedelta(minutes=5)


class TokenError(Exception):
    """An invalid token request (unknown scope, bad expiry, ...)."""


@dataclass(frozen=True)
class NewToken:
    token: ApiToken
    secret: str


def is_personal_token(value: str) -> bool:
    return value.startswith(TOKEN_PREFIX)


async def create_token(
    db: AsyncSession,
    user: User,
    name: str,
    scopes: list[str],
    expires_days: int | None,
) -> NewToken:
    """Create a token for ``user``. The returned secret cannot be recovered later."""
    unknown = set(scopes) - SCOPES
    if unknown or not scopes:
        raise TokenError(f"unknown or missing scopes: {sorted(unknown)}")
    if expires_days is not None and expires_days < 1:
        raise TokenError("expiry must be at least one day")
    secret = TOKEN_PREFIX + secrets.token_urlsafe(32)
    token = ApiToken(
        user_id=user.id,
        name=name.strip(),
        token_hash=token_hash(secret),
        prefix=secret[:12],
        scopes=sorted(set(scopes)),
        expires_at=None
        if expires_days is None
        else datetime.now(UTC) + timedelta(days=expires_days),
    )
    db.add(token)
    await db.flush()
    log.info("token created", extra={"user": user.username, "token": token.id, "scopes": scopes})
    return NewToken(token=token, secret=secret)


async def list_tokens(db: AsyncSession, user: User) -> list[ApiToken]:
    rows = await db.scalars(
        select(ApiToken).where(ApiToken.user_id == user.id).order_by(ApiToken.created_at)
    )
    return list(rows.all())


async def revoke_token(db: AsyncSession, user: User, token_id: int) -> bool:
    """Delete one of the user's tokens. Returns False if there is no such token."""
    token = await db.get(ApiToken, token_id)
    if token is None or token.user_id != user.id:
        return False
    await db.delete(token)
    await db.flush()
    log.info("token revoked", extra={"user": user.username, "token": token_id})
    return True


async def authenticate_token(db: AsyncSession, secret: str) -> ApiToken | None:
    """Return the valid token for ``secret`` (not expired, active owner), or None."""
    token = await db.scalar(select(ApiToken).where(ApiToken.token_hash == token_hash(secret)))
    now = datetime.now(UTC)
    if token is None or not token.user.is_active:
        return None
    if token.expires_at is not None and token.expires_at <= now:
        return None
    if token.last_used_at is None or now - token.last_used_at > LAST_USED_RESOLUTION:
        token.last_used_at = now
        await db.flush()
    return token
