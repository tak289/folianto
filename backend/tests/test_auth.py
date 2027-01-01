import httpx2 as httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from folianto import accounts, tokens
from folianto.auth import AuthError, Principal, bearer_principal, bearer_token
from folianto.config import Settings
from folianto.oauth import OAuthValidator
from tests.helpers import Issuer


@pytest.mark.parametrize(
    ("header", "token"),
    [
        ("Bearer abc", "abc"),
        ("bearer  abc ", "abc"),
        ("Basic abc", None),
        ("Bearer ", None),
        (None, None),
    ],
)
def test_bearer_token(header: str | None, token: str | None) -> None:
    assert bearer_token(header) == token


def oauth(issuer: Issuer, **settings: object) -> tuple[Settings, OAuthValidator]:
    config = Settings(oauth_issuer=issuer.url, oauth_audience="folianto", **settings)  # type: ignore[arg-type]
    return config, OAuthValidator(config, httpx.AsyncClient(transport=issuer.transport()))


async def test_personal_token(db: AsyncSession) -> None:
    user = await accounts.create_user(db, "anna", "password1")
    new = await tokens.create_token(db, user, "a", ["documents:read"], None)
    principal = await bearer_principal(db, new.secret, Settings(), None)
    assert (principal.user, principal.method) == (user, "token")
    assert principal.allows("documents:read")
    assert not principal.allows("admin")
    with pytest.raises(AuthError, match="unknown, expired"):
        await bearer_principal(db, "fol_wrong", Settings(), None)


async def test_external_token_without_oauth_is_refused(db: AsyncSession) -> None:
    with pytest.raises(AuthError, match="unknown token"):
        await bearer_principal(db, "eyJ...", Settings(), None)


async def test_external_token_maps_to_existing_user(db: AsyncSession) -> None:
    user = await accounts.create_user(db, "reader", "password1", source="ldap")
    issuer = Issuer()
    settings, validator = oauth(issuer)
    principal = await bearer_principal(db, issuer.token(), settings, validator)
    assert (principal.user, principal.method) == (user, "oauth")
    user.is_active = False
    with pytest.raises(AuthError, match="no active Folianto user"):
        await bearer_principal(db, issuer.token(), settings, validator)


async def test_unknown_external_user(db: AsyncSession) -> None:
    issuer = Issuer()
    settings, validator = oauth(issuer)
    with pytest.raises(AuthError, match="no active Folianto user 'reader'"):
        await bearer_principal(db, issuer.token(), settings, validator)
    with pytest.raises(AuthError) as error:
        await bearer_principal(db, issuer.token(scope="openid"), settings, validator)
    assert error.value.error == "insufficient_scope"


async def test_auto_provisioning(db: AsyncSession) -> None:
    issuer = Issuer()
    settings, validator = oauth(issuer, oauth_auto_provision=True)
    principal = await bearer_principal(db, issuer.token(), settings, validator)
    assert principal.user.username == "reader"
    assert not principal.user.is_admin
    assert principal.user.groups == []
    assert principal.user.source == "oauth"
    assert await accounts.authenticate(db, "reader", "") is None


def test_sessions_allow_everything() -> None:
    principal = Principal(user=None, method="session", scopes=frozenset())  # type: ignore[arg-type]
    assert principal.allows("anything")


@pytest.mark.parametrize(
    ("source", "is_admin", "allowed"),
    [("local", False, False), ("local", True, False), ("ldap", True, False), ("ldap", False, True)],
)
async def test_local_and_administrator_accounts_need_permission(
    db: AsyncSession, source: str, is_admin: bool, allowed: bool
) -> None:
    user = await accounts.create_user(db, "reader", "password1", source=source, is_admin=is_admin)
    issuer = Issuer()
    settings, validator = oauth(issuer, oauth_auto_provision=True)
    if not allowed:
        with pytest.raises(AuthError, match="does not allow external login"):
            await bearer_principal(db, issuer.token(), settings, validator)
        assert user.oauth_identity is None
        user.oauth_login = True
    principal = await bearer_principal(db, issuer.token(), settings, validator)
    assert principal.user is user
    assert user.oauth_identity == f"{issuer.url} subject-1"


async def test_the_subject_decides_after_linking(db: AsyncSession) -> None:
    user = await accounts.create_user(db, "reader", "password1", source="ldap")
    issuer = Issuer()
    settings, validator = oauth(issuer, oauth_auto_provision=True)
    await bearer_principal(db, issuer.token(), settings, validator)
    # Someone else took over the name at the provider.
    with pytest.raises(AuthError, match="belongs to another login"):
        await bearer_principal(db, issuer.token(sub="subject-2"), settings, validator)
    # The owner has a new name there.
    renamed = issuer.token(preferred_username="someone")
    assert (await bearer_principal(db, renamed, settings, validator)).user is user


async def test_disabled_users_are_not_linked(db: AsyncSession) -> None:
    user = await accounts.create_user(db, "reader", "password1", source="ldap")
    user.is_active = False
    issuer = Issuer()
    settings, validator = oauth(issuer)
    with pytest.raises(AuthError, match="no active Folianto user"):
        await bearer_principal(db, issuer.token(), settings, validator)
    assert user.oauth_identity is None
