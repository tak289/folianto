from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from folianto import accounts, tokens
from folianto.models import ApiToken


async def test_create_and_authenticate(db: AsyncSession) -> None:
    user = await accounts.create_user(db, "anna", "password1")
    new = await tokens.create_token(db, user, " agent ", ["documents:read"], 30)
    assert new.secret.startswith("fol_")
    assert new.token.prefix == new.secret[:12]
    assert new.token.name == "agent"
    assert new.secret not in new.token.token_hash
    found = await tokens.authenticate_token(db, new.secret)
    assert found is not None
    assert found.user is user
    assert found.last_used_at is not None
    assert await tokens.authenticate_token(db, "fol_unknown") is None


async def test_last_used_is_updated_only_occasionally(db: AsyncSession) -> None:
    user = await accounts.create_user(db, "anna", "password1")
    new = await tokens.create_token(db, user, "a", ["documents:read"], None)
    await tokens.authenticate_token(db, new.secret)
    first = new.token.last_used_at
    await tokens.authenticate_token(db, new.secret)
    assert new.token.last_used_at == first
    new.token.last_used_at = datetime.now(UTC) - timedelta(hours=1)
    await tokens.authenticate_token(db, new.secret)
    assert new.token.last_used_at != first


async def test_expired_tokens_and_inactive_users_are_refused(db: AsyncSession) -> None:
    user = await accounts.create_user(db, "anna", "password1")
    new = await tokens.create_token(db, user, "a", ["documents:read"], 1)
    new.token.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    assert await tokens.authenticate_token(db, new.secret) is None
    other = await tokens.create_token(db, user, "b", ["documents:read"], None)
    user.is_active = False
    assert await tokens.authenticate_token(db, other.secret) is None


@pytest.mark.parametrize(
    ("scopes", "days", "message"),
    [([], 1, "scopes"), (["admin"], 1, "scopes"), (["documents:read"], 0, "at least one day")],
)
async def test_create_validates(
    db: AsyncSession, scopes: list[str], days: int, message: str
) -> None:
    user = await accounts.create_user(db, "anna", "password1")
    with pytest.raises(tokens.TokenError, match=message):
        await tokens.create_token(db, user, "a", scopes, days)


async def test_list_and_revoke_only_own_tokens(db: AsyncSession) -> None:
    anna = await accounts.create_user(db, "anna", "password1")
    bob = await accounts.create_user(db, "bob", "password1")
    first = await tokens.create_token(db, anna, "a", ["documents:read"], None)
    await tokens.create_token(db, anna, "b", ["documents:read"], None)
    assert [t.name for t in await tokens.list_tokens(db, anna)] == ["a", "b"]
    assert not await tokens.revoke_token(db, bob, first.token.id)
    assert not await tokens.revoke_token(db, anna, 999)
    assert await tokens.revoke_token(db, anna, first.token.id)
    assert await db.get(ApiToken, first.token.id) is None
    assert await tokens.authenticate_token(db, first.secret) is None


def test_is_personal_token() -> None:
    assert tokens.is_personal_token("fol_abc")
    assert not tokens.is_personal_token("eyJhbGciOi...")
