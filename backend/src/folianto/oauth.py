"""Validation of access tokens issued by an external OAuth 2.1 authorization server.

Folianto is only a *resource server*: users log in at the identity provider (Authentik,
Keycloak, ...), which issues the tokens; Folianto checks them and maps them to its own users.
JWT access tokens are verified with the provider's published keys (JWKS). Opaque tokens can be
checked through token introspection (RFC 7662) instead.
"""

import logging
import time
from dataclasses import dataclass
from typing import Any

import httpx2 as httpx
import jwt

from folianto.config import Settings

log = logging.getLogger(__name__)

JWKS_CACHE_SECONDS = 600
DISCOVERY_PATHS = ("/.well-known/openid-configuration", "/.well-known/oauth-authorization-server")


class OAuthError(Exception):
    """An access token was rejected. ``error`` is the RFC 6750 error code."""

    def __init__(self, message: str, error: str = "invalid_token") -> None:
        super().__init__(message)
        self.error = error


@dataclass(frozen=True)
class ExternalIdentity:
    username: str
    subject: str
    issuer: str
    scopes: frozenset[str]
    claims: dict[str, Any]

    @property
    def key(self) -> str:
        """Identifies the person at the provider, whatever their current user name is."""
        return f"{self.issuer} {self.subject}"


def token_scopes(claims: dict[str, Any]) -> frozenset[str]:
    """Scopes from the ``scope`` (space-separated) or ``scp`` (list) claim."""
    value = claims.get("scope", claims.get("scp", ""))
    if isinstance(value, str):
        return frozenset(value.split())
    if isinstance(value, list):
        return frozenset(str(item) for item in value)
    return frozenset()


class OAuthValidator:
    """Validates external access tokens according to the ``FOLIANTO_OAUTH_*`` settings."""

    def __init__(self, settings: Settings, http: httpx.AsyncClient | None = None) -> None:
        if settings.oauth_issuer is None:
            raise ValueError("FOLIANTO_OAUTH_ISSUER is not set")
        self.settings = settings
        self.issuer = settings.oauth_issuer
        self._http = http or httpx.AsyncClient(timeout=10)
        self._jwks_uri = settings.oauth_jwks_url
        self._keys: jwt.PyJWKSet | None = None
        self._keys_fetched = 0.0

    async def validate(self, token: str) -> ExternalIdentity:
        """Check the token and return who it belongs to, or raise :class:`OAuthError`."""
        if self.settings.oauth_introspection_url:
            claims = await self._introspect(token)
        else:
            claims = await self._decode(token)
        scopes = token_scopes(claims)
        missing = set(self.settings.oauth_required_scopes) - scopes
        if missing:
            raise OAuthError(f"token lacks scopes {sorted(missing)}", "insufficient_scope")
        username = claims.get(self.settings.oauth_username_claim)
        if not isinstance(username, str) or not username.strip():
            raise OAuthError(f"token has no {self.settings.oauth_username_claim!r} claim")
        subject = claims.get("sub")
        if not isinstance(subject, str) or not subject:
            raise OAuthError("token has no 'sub' claim")
        return ExternalIdentity(
            username=username.strip().lower(),
            subject=subject,
            issuer=self.issuer,
            scopes=scopes,
            claims=claims,
        )

    async def _decode(self, token: str) -> dict[str, Any]:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.InvalidTokenError as error:
            raise OAuthError("malformed token") from error
        key = await self._signing_key(header.get("kid"))
        audience = self.settings.oauth_audience
        try:
            claims: dict[str, Any] = jwt.decode(
                token,
                key=key,
                algorithms=self.settings.oauth_algorithms,
                issuer=self.issuer,
                audience=audience,
                options={"require": ["exp", "iss"], "verify_aud": audience is not None},
                leeway=30,
            )
        except jwt.InvalidTokenError as error:
            raise OAuthError(f"token rejected: {error}") from error
        return claims

    async def _signing_key(self, kid: str | None) -> jwt.PyJWK:
        keys = await self._key_set(refresh=False)
        key = _find_key(keys, kid)
        if key is None:
            # The provider may have rotated its keys since we fetched them.
            key = _find_key(await self._key_set(refresh=True), kid)
        if key is None:
            raise OAuthError("token signed with an unknown key")
        return key

    async def _key_set(self, *, refresh: bool) -> jwt.PyJWKSet:
        fresh = time.monotonic() - self._keys_fetched < JWKS_CACHE_SECONDS
        if self._keys is not None and fresh and not refresh:
            return self._keys
        uri = self._jwks_uri or await self._discover_jwks_uri()
        response = await self._http.get(uri)
        response.raise_for_status()
        self._keys = jwt.PyJWKSet.from_dict(response.json())
        self._keys_fetched = time.monotonic()
        log.info("signing keys loaded", extra={"jwks": uri, "keys": len(self._keys.keys)})
        return self._keys

    async def _discover_jwks_uri(self) -> str:
        base = self.issuer.rstrip("/")
        for path in DISCOVERY_PATHS:
            response = await self._http.get(base + path)
            if response.status_code == 200 and "jwks_uri" in response.json():
                self._jwks_uri = str(response.json()["jwks_uri"])
                return self._jwks_uri
        raise OAuthError(f"no jwks_uri found for issuer {self.issuer}")

    async def _introspect(self, token: str) -> dict[str, Any]:
        settings = self.settings
        assert settings.oauth_introspection_url is not None  # noqa: S101 - checked by caller
        secret = (
            settings.oauth_client_secret.get_secret_value() if settings.oauth_client_secret else ""
        )
        response = await self._http.post(
            settings.oauth_introspection_url,
            data={"token": token, "token_type_hint": "access_token"},
            auth=(settings.oauth_client_id or "", secret),
        )
        if response.status_code != 200:
            log.warning("introspection failed", extra={"status": response.status_code})
            raise OAuthError("token introspection failed")
        claims: dict[str, Any] = response.json()
        if not claims.get("active"):
            raise OAuthError("token is not active")
        if claims.get("iss", self.issuer) != self.issuer:
            raise OAuthError("token from another issuer")
        audience = settings.oauth_audience
        aud = claims.get("aud")
        if audience and audience not in (aud if isinstance(aud, list) else [aud]):
            raise OAuthError("token for another audience")
        return claims

    async def aclose(self) -> None:
        await self._http.aclose()


def _find_key(keys: jwt.PyJWKSet, kid: str | None) -> jwt.PyJWK | None:
    for key in keys.keys:
        if kid is None or key.key_id == kid:
            return key
    return None
