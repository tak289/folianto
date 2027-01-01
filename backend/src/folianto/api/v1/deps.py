"""Shared dependencies: database session and the authenticated principal.

Requests authenticate with the session cookie of the web interface or with an
``Authorization: Bearer`` token (personal access token or external OAuth access token).
Bearer tokens are read-only: they may only make GET requests and never reach administration.
"""

import logging
from typing import Annotated

from fastapi import Cookie, Depends, Header, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from folianto import accounts
from folianto.auth import AuthError, Principal, bearer_principal, bearer_token
from folianto.config import get_settings
from folianto.db import get_session
from folianto.models import User
from folianto.oauth import OAuthUnavailableError
from folianto.tokens import SCOPE_DOCUMENTS_READ

log = logging.getLogger(__name__)

SESSION_COOKIE = "folianto_session"
READ_METHODS = {"GET", "HEAD"}

# The session ends before the response is sent: a slow download must not keep a database connection.
Db = Annotated[AsyncSession, Depends(get_session, scope="function")]


def bearer_challenge(error: str | None = None) -> dict[str, str]:
    """The ``WWW-Authenticate`` header of a 401 or 403 response to a Bearer request."""
    value = 'Bearer realm="folianto"'
    if error:
        value += f', error="{error}"'
    return {"WWW-Authenticate": value}


async def current_principal(
    request: Request,
    db: Db,
    authorization: Annotated[str | None, Header()] = None,
    session_token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> Principal:
    """The caller; 401 without valid credentials, 403 if a token may not do this."""
    token = bearer_token(authorization)
    if token is not None:
        try:
            principal = await bearer_principal(
                db, token, get_settings(), getattr(request.app.state, "oauth", None)
            )
        except OAuthUnavailableError as error:
            log.warning("cannot check a token", extra={"error": str(error)})
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "the identity provider is not available",
                headers={"Retry-After": "30"},
            ) from error
        except AuthError as error:
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED, str(error), headers=bearer_challenge(error.error)
            ) from error
        await db.commit()  # keeps last_used_at and provisioned users
        if request.method not in READ_METHODS or not principal.allows(SCOPE_DOCUMENTS_READ):
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "tokens only allow reading; use the web interface for changes",
                headers=bearer_challenge("insufficient_scope"),
            )
        return principal
    user = await accounts.session_user(db, session_token) if session_token else None
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not logged in")
    return Principal(user, "session", frozenset())


CurrentPrincipal = Annotated[Principal, Depends(current_principal)]


async def current_user(principal: CurrentPrincipal) -> User:
    """The user of the logged-in principal."""
    return principal.user


async def session_user(principal: CurrentPrincipal) -> User:
    """The user of a browser session; tokens are refused (403)."""
    if principal.method != "session":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "only available in the web interface")
    return principal.user


async def admin_user(user: Annotated[User, Depends(session_user)]) -> User:
    """The logged-in user, who must be an administrator; 403 otherwise."""
    if not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "administrators only")
    return user


CurrentUser = Annotated[User, Depends(current_user)]
SessionUser = Annotated[User, Depends(session_user)]
AdminUser = Annotated[User, Depends(admin_user)]
