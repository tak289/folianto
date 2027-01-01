from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from folianto import accounts
from folianto.models import AppState, Session, User
from folianto.security import token_hash


async def test_setup_creates_admin_once(db: AsyncSession) -> None:
    assert not await accounts.setup_completed(db)
    admin = await accounts.complete_setup(db, "Admin", "password1", "The Admin")
    assert (admin.username, admin.display_name, admin.is_admin) == ("admin", "The Admin", True)
    assert await accounts.setup_completed(db)
    with pytest.raises(accounts.AccountError, match="already been completed"):
        await accounts.complete_setup(db, "other", "password1", "")


async def test_create_user_rejects_duplicates_case_insensitive(db: AsyncSession) -> None:
    user = await accounts.create_user(db, "anna", "password1")
    assert user.display_name == "anna"
    assert not user.is_admin
    with pytest.raises(accounts.AccountError, match="already exists"):
        await accounts.create_user(db, " ANNA ", "password2")


async def test_authenticate(db: AsyncSession) -> None:
    user = await accounts.create_user(db, "anna", "password1")
    assert await accounts.authenticate(db, "Anna", "password1") is user
    assert await accounts.authenticate(db, "anna", "wrong") is None
    assert await accounts.authenticate(db, "nobody", "password1") is None
    user.is_active = False
    assert await accounts.authenticate(db, "anna", "password1") is None


async def test_session_lifecycle(db: AsyncSession) -> None:
    user = await accounts.create_user(db, "anna", "password1")
    token = await accounts.start_session(db, user, days=1)
    assert await accounts.session_user(db, token) is user
    assert await accounts.session_user(db, "unknown") is None
    await accounts.end_session(db, token)
    assert await accounts.session_user(db, token) is None


async def test_session_of_disabled_user_is_invalid(db: AsyncSession) -> None:
    user = await accounts.create_user(db, "anna", "password1")
    token = await accounts.start_session(db, user, days=1)
    user.is_active = False
    assert await accounts.session_user(db, token) is None


async def test_expired_sessions_are_invalid_and_purged(db: AsyncSession) -> None:
    user = await accounts.create_user(db, "anna", "password1")
    token = await accounts.start_session(db, user, days=1)
    session = await db.get(Session, token_hash(token))
    assert session is not None
    session.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    await db.flush()
    assert await accounts.session_user(db, token) is None
    assert await accounts.purge_expired_sessions(db) == 1


async def test_new_users_follow_the_system_theme(db: AsyncSession) -> None:
    user = await accounts.create_user(db, "anna", "password1")
    assert user.theme == "system"


async def test_set_theme(db: AsyncSession) -> None:
    user = await accounts.create_user(db, "anna", "password1")
    await accounts.set_theme(db, user, "dark")
    await db.commit()
    db.expire_all()
    stored = await accounts.user_by_name(db, "anna")
    assert stored is not None
    assert stored.theme == "dark"


async def test_set_theme_rejects_unknown_values(db: AsyncSession) -> None:
    user = await accounts.create_user(db, "anna", "password1")
    with pytest.raises(accounts.AccountError, match="unknown theme"):
        await accounts.set_theme(db, user, "purple")
    assert user.theme == "system"


async def test_set_password_ends_sessions(db: AsyncSession) -> None:
    user = await accounts.create_user(db, "anna", "password1")
    token = await accounts.start_session(db, user, days=1)
    await accounts.set_password(db, user, "password2")
    assert await accounts.session_user(db, token) is None
    assert await accounts.authenticate(db, "anna", "password2") is user
    assert (await db.scalars(select(User))).one() is user


async def test_setup_code_is_stable_until_the_setup_is_done(db: AsyncSession) -> None:
    code = await accounts.setup_code(db)
    assert code is not None
    assert len(code) == 14
    assert await accounts.setup_code(db) == code
    assert await accounts.setup_code(db, "preset-code") == "preset-code"
    await accounts.complete_setup(db, "admin", "password1", "")
    assert await accounts.setup_code(db) is None
    assert await accounts.setup_code(db, "preset-code") is None
    assert await db.get(AppState, accounts.SETUP_CODE_KEY) is None


@pytest.mark.parametrize(
    ("given", "same"),
    [("ABCD-EFGH-JKLM", True), ("abcdefghjklm", True), ("ABCD EFGH JKLM ", True), ("ABCD", False)],
)
def test_same_setup_code(given: str, same: bool) -> None:
    assert accounts.same_setup_code("ABCD-EFGH-JKLM", given) is same
