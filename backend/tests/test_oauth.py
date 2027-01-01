from typing import Any

import httpx2 as httpx
import pytest

from folianto.config import Settings
from folianto.oauth import OAuthError, OAuthValidator, token_scopes
from tests.helpers import Issuer


def validator(issuer: Issuer, **settings: object) -> OAuthValidator:
    config = Settings(oauth_issuer=issuer.url, oauth_audience="folianto", **settings)  # type: ignore[arg-type]
    return OAuthValidator(config, httpx.AsyncClient(transport=issuer.transport()))


async def test_valid_token_maps_to_username() -> None:
    issuer = Issuer()
    check = validator(issuer)
    identity = await check.validate(issuer.token())
    assert identity.username == "reader"
    assert identity.subject == "subject-1"
    assert "documents:read" in identity.scopes
    await check.validate(issuer.token())
    # Discovery document and keys are fetched once, then cached.
    assert issuer.requests == [
        issuer.url + ".well-known/openid-configuration",
        issuer.url + "jwks/",
    ]


@pytest.mark.parametrize(
    ("claims", "message"),
    [
        ({"aud": "other"}, "rejected"),
        ({"iss": "https://evil.example.org/"}, "rejected"),
        ({"exp": 1}, "rejected"),
        ({"scope": "openid"}, "lacks scopes"),
        ({"preferred_username": ""}, "no 'preferred_username'"),
        ({"sub": ""}, "no 'sub'"),
    ],
)
async def test_invalid_tokens(claims: dict[str, Any], message: str) -> None:
    issuer = Issuer()
    with pytest.raises(OAuthError, match=message):
        await validator(issuer).validate(issuer.token(**claims))


async def test_missing_scope_is_insufficient_scope() -> None:
    issuer = Issuer()
    with pytest.raises(OAuthError) as error:
        await validator(issuer).validate(issuer.token(scope="openid"))
    assert error.value.error == "insufficient_scope"


async def test_foreign_signature_and_garbage() -> None:
    issuer, other = Issuer(), Issuer()
    with pytest.raises(OAuthError, match="rejected"):
        await validator(issuer).validate(other.token())
    with pytest.raises(OAuthError, match="unknown key"):
        await validator(issuer).validate(issuer.token(kid="key-2"))
    with pytest.raises(OAuthError, match="malformed"):
        await validator(issuer).validate("not-a-jwt")


async def test_configured_jwks_url_and_claim() -> None:
    issuer = Issuer()
    check = validator(
        issuer,
        oauth_jwks_url=issuer.url + "jwks/",
        oauth_username_claim="email",
        oauth_required_scopes=[],
    )
    identity = await check.validate(issuer.token(email="Anna@Example.org", scope=""))
    assert identity.username == "anna@example.org"
    assert issuer.requests == [issuer.url + "jwks/"]


async def test_discovery_without_jwks_uri() -> None:
    issuer = Issuer()
    empty = httpx.MockTransport(lambda request: httpx.Response(404))
    check = OAuthValidator(Settings(oauth_issuer=issuer.url), httpx.AsyncClient(transport=empty))
    with pytest.raises(OAuthError, match="no jwks_uri"):
        await check.validate(issuer.token())
    await check.aclose()


def introspecting(response: httpx.Response, **settings: object) -> OAuthValidator:
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return response

    config = Settings(
        oauth_issuer="https://idp.example.org/",
        oauth_introspection_url="https://idp.example.org/introspect",
        oauth_client_id="folianto",
        oauth_client_secret="secret",
        **settings,  # type: ignore[arg-type]
    )
    return OAuthValidator(config, httpx.AsyncClient(transport=httpx.MockTransport(handle)))


async def test_introspection() -> None:
    active = {
        "active": True,
        "iss": "https://idp.example.org/",
        "aud": ["folianto"],
        "scope": "documents:read",
        "sub": "subject-1",
        "preferred_username": "anna",
    }
    identity = await introspecting(
        httpx.Response(200, json=active), oauth_audience="folianto"
    ).validate("opaque")
    assert identity.username == "anna"


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (httpx.Response(500), "introspection failed"),
        (httpx.Response(200, json={"active": False}), "not active"),
        (httpx.Response(200, json={"active": True, "iss": "https://other/"}), "another issuer"),
        (httpx.Response(200, json={"active": True, "aud": "x"}), "another audience"),
    ],
)
async def test_introspection_rejects(response: httpx.Response, message: str) -> None:
    with pytest.raises(OAuthError, match=message):
        await introspecting(response, oauth_audience="folianto").validate("opaque")


def test_token_scopes() -> None:
    assert token_scopes({"scope": "a b"}) == {"a", "b"}
    assert token_scopes({"scp": ["a", "b"]}) == {"a", "b"}
    assert token_scopes({"scope": 3}) == frozenset()


def test_validator_needs_issuer() -> None:
    with pytest.raises(ValueError, match="ISSUER"):
        OAuthValidator(Settings())
