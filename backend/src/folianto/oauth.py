"""Validation of access tokens issued by an external OAuth 2.1 authorization server.

Folianto is only a *resource server*: users log in at the identity provider (Authentik,
Keycloak, ...), which issues the tokens; Folianto checks them and maps them to its own users.
JWT access tokens are verified with the provider's published keys (JWKS). Opaque tokens can be
checked through token introspection (RFC 7662) instead.
"""

import asyncio
import logging
import math
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx2 as httpx
import jwt

from folianto.config import Settings

log = logging.getLogger(__name__)

JWKS_CACHE_SECONDS = 600
# Ask the provider for its keys at most this often, whatever tokens come in.
JWKS_RETRY_SECONDS = 30
# How long known keys stay in use while the provider cannot be reached.
JWKS_MAX_AGE_SECONDS = 24 * 3600
MAX_CONNECTIONS = 10
DISCOVERY_PATHS = ("/.well-known/openid-configuration", "/.well-known/oauth-authorization-server")


class OAuthError(Exception):
    """An access token was rejected. ``error`` is the RFC 6750 error code."""

    def __init__(self, message: str, error: str = "invalid_token") -> None:
        super().__init__(message)
        self.error = error


class OAuthUnavailableError(Exception):
    """The identity provider could not be asked, so the token may or may not be valid."""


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

    def __init__(
        self,
        settings: Settings,
        http: httpx.AsyncClient | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if settings.oauth_issuer is None:
            raise ValueError("FOLIANTO_OAUTH_ISSUER is not set")
        self.settings = settings
        self.issuer = settings.oauth_issuer
        self._http = http or httpx.AsyncClient(
            timeout=10, limits=httpx.Limits(max_connections=MAX_CONNECTIONS)
        )
        self.clock = clock
        self._jwks_uri = settings.oauth_jwks_url
        self._keys: jwt.PyJWKSet | None = None
        self._keys_fetched = -math.inf
        self._keys_tried = -math.inf
        self._keys_lock = asyncio.Lock()

    async def validate(self, token: str) -> ExternalIdentity:
        """Check the token and return who it belongs to, or raise :class:`OAuthError`, or
        :class:`OAuthUnavailableError` if the provider is needed but cannot be asked."""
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
            unverified = jwt.decode(token, options={"verify_signature": False})
        except jwt.InvalidTokenError as error:
            raise OAuthError("malformed token") from error
        # Do not ask the provider for keys because of a token that is refused anyway.
        if unverified.get("iss") != self.issuer:
            raise OAuthError("token rejected: it is from another issuer")
        key = await self._signing_key(header.get("kid"))
        try:
            claims: dict[str, Any] = jwt.decode(
                token,
                key=key,
                algorithms=self.settings.oauth_algorithms,
                issuer=self.issuer,
                audience=self.settings.oauth_audience,
                options={"require": ["exp", "iss", "aud"]},
                leeway=30,
            )
        except jwt.InvalidTokenError as error:
            raise OAuthError(f"token rejected: {error}") from error
        return claims

    async def _signing_key(self, kid: str | None) -> jwt.PyJWK:
        async with self._keys_lock:  # many requests at once load the keys only once
            keys = self._keys
            if keys is None or self._keys_age() >= JWKS_CACHE_SECONDS:
                keys = await self._load_keys()
            key = _find_key(keys, kid)
            if key is None:
                # The provider may have rotated its keys since we fetched them. Anyone can send
                # tokens with made-up key ids, so this is not done for every one of them.
                key = _find_key(await self._load_keys(), kid)
        if key is None:
            raise OAuthError("token signed with an unknown key")
        return key

    def _keys_age(self) -> float:
        return self.clock() - self._keys_fetched

    async def _load_keys(self) -> jwt.PyJWKSet:
        """Fetch the provider's keys, unless that was tried just now. If the provider cannot be
        reached, the last known keys stay in use for a while."""
        now = self.clock()
        if now - self._keys_tried >= JWKS_RETRY_SECONDS:
            self._keys_tried = now
            try:
                self._keys = await self._fetch_keys()
                self._keys_fetched = now
            except OAuthUnavailableError as error:
                log.warning("cannot load signing keys", extra={"error": str(error)})
        if self._keys is None or self._keys_age() >= JWKS_MAX_AGE_SECONDS:
            raise OAuthUnavailableError("the identity provider's keys are not available")
        return self._keys

    async def _fetch_keys(self) -> jwt.PyJWKSet:
        uri = self._jwks_uri or await self._discover_jwks_uri()
        response = await self._request("GET", uri)
        if response.status_code != 200:
            raise OAuthUnavailableError(f"{uri} answered {response.status_code}")
        try:
            keys = jwt.PyJWKSet.from_dict(response.json())
        except (ValueError, AttributeError, jwt.PyJWTError) as error:
            raise OAuthUnavailableError(f"no usable keys at {uri}: {error}") from error
        log.info("signing keys loaded", extra={"jwks": uri, "keys": len(keys.keys)})
        return keys

    async def _discover_jwks_uri(self) -> str:
        base = self.issuer.rstrip("/")
        for path in DISCOVERY_PATHS:
            response = await self._request("GET", base + path)
            if response.status_code == 200:
                uri = _json_object(response).get("jwks_uri")
                if isinstance(uri, str):
                    self._jwks_uri = uri
                    return uri
        raise OAuthUnavailableError(f"no jwks_uri found for issuer {self.issuer}")

    async def _request(self, method: str, url: str, **options: Any) -> httpx.Response:
        try:
            return await self._http.request(method, url, **options)
        except httpx.HTTPError as error:
            raise OAuthUnavailableError(
                f"cannot reach the identity provider: {error or type(error).__name__}"
            ) from error

    async def _introspect(self, token: str) -> dict[str, Any]:
        settings = self.settings
        assert settings.oauth_introspection_url is not None  # noqa: S101 - checked by caller
        secret = (
            settings.oauth_client_secret.get_secret_value() if settings.oauth_client_secret else ""
        )
        response = await self._request(
            "POST",
            settings.oauth_introspection_url,
            data={"token": token, "token_type_hint": "access_token"},
            auth=(settings.oauth_client_id or "", secret),
        )
        if response.status_code != 200:
            log.warning("introspection failed", extra={"status": response.status_code})
            raise OAuthUnavailableError("token introspection failed")
        claims = _json_object(response)
        if not claims.get("active"):
            raise OAuthError("token is not active")
        if claims.get("iss", self.issuer) != self.issuer:
            raise OAuthError("token from another issuer")
        aud = claims.get("aud")
        if settings.oauth_audience not in (aud if isinstance(aud, list) else [aud]):
            raise OAuthError("token for another audience")
        return claims

    async def aclose(self) -> None:
        await self._http.aclose()


def _find_key(keys: jwt.PyJWKSet, kid: str | None) -> jwt.PyJWK | None:
    for key in keys.keys:
        if kid is None or key.key_id == kid:
            return key
    return None


def _json_object(response: httpx.Response) -> dict[str, Any]:
    try:
        value = response.json()
    except ValueError as error:
        raise OAuthUnavailableError("the identity provider did not answer with JSON") from error
    return value if isinstance(value, dict) else {}
