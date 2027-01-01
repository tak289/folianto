"""First-run setup, login and logout."""

import asyncio
import ipaddress
import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from fastapi import APIRouter, HTTPException, Request, Response, status

from folianto import accounts, ldap
from folianto.api.v1.deps import SESSION_COOKIE, CurrentUser, Db, SessionUser
from folianto.api.v1.schemas import (
    LoginRequest,
    PasswordChange,
    Preferences,
    SetupRequest,
    SetupStatus,
    UserOut,
    problems,
)
from folianto.auth import password_login
from folianto.config import get_settings
from folianto.logs import untrusted
from folianto.models import User
from folianto.security import verify_password_async
from folianto.throttle import LoginThrottle

router = APIRouter(tags=["session"])
log = logging.getLogger(__name__)

# Refused logins are answered after this time at the earliest. How long the check took (is there
# such a user, is it a local or a directory user) is not visible from outside then.
MIN_REFUSAL_SECONDS = 0.5
# Logins checked at the same time, and waiting for that. Every check holds a database connection
# and, for local users, much memory.
MAX_LOGINS = 4
MAX_WAITING_LOGINS = 40


class LoginSlots:
    """Limits how many logins are checked at the same time and how many may wait."""

    def __init__(self, active: int = MAX_LOGINS, waiting: int = MAX_WAITING_LOGINS) -> None:
        self._slots = asyncio.Semaphore(active)
        self._limit = active + waiting
        self._entered = 0

    @asynccontextmanager
    async def enter(self) -> AsyncIterator[None]:
        if self._entered >= self._limit:
            log.warning("too many logins at the same time")
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "too many logins at the moment; try again shortly",
                headers={"Retry-After": "5"},
            )
        self._entered += 1
        try:
            async with self._slots:
                yield
        finally:
            self._entered -= 1


@dataclass(frozen=True)
class Attempt:
    """A counted password attempt."""

    throttle: LoginThrottle
    username: str
    address: str | None
    shared: bool

    def forgive(self, *, success: bool) -> None:
        """Do not count it: the password was right, or could not be checked."""
        self.throttle.forgive(self.username, self.address, success=success, shared=self.shared)


def behind_unknown_proxy(request: Request, address: str | None) -> bool:
    """True if a proxy in the local network forwards the request but is not trusted, so that all
    its clients seem to have the same address."""
    if "x-forwarded-for" not in request.headers or address is None:
        return False
    try:
        local = ipaddress.ip_address(address).is_private
    except ValueError:
        return False
    # For a trusted proxy, the server has replaced the address with the client's.
    forwarded = request.headers["x-forwarded-for"].split(",")
    return local and address not in {entry.strip() for entry in forwarded}


def begin_attempt(request: Request, username: str) -> Attempt:
    """Count a password attempt; 429 if there were too many wrong ones."""
    throttle: LoginThrottle = request.app.state.login_throttle
    address = request.client.host if request.client else None
    shared = behind_unknown_proxy(request, address)
    if shared:
        log.warning(
            "login through a proxy that is not in FOLIANTO_TRUSTED_PROXIES",
            extra={"proxy": address},
        )
    wait = throttle.begin(username, address, shared=shared)
    if wait:
        log.warning(
            "too many failed logins",
            extra={"user": untrusted(username), "address": untrusted(address or ""), "wait": wait},
        )
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"too many failed attempts; try again in {(wait + 59) // 60} minutes",
            headers={"Retry-After": str(wait)},
        )
    return Attempt(throttle, username, address, shared)


def set_session_cookie(request: Request, response: Response, token: str) -> None:
    settings = get_settings()
    secure = settings.cookie_secure
    if secure is None:
        secure = settings.https_expected or request.url.scheme == "https"
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.session_days * 86400,
        httponly=True,
        samesite="lax",
        secure=secure,
        path="/",
    )


async def login_response(db: Db, user: User, request: Request, response: Response) -> UserOut:
    token = await accounts.start_session(db, user, get_settings().session_days)
    await db.commit()
    set_session_cookie(request, response, token)
    return UserOut.model_validate(user)


@router.get("/setup")
async def setup_status(db: Db) -> SetupStatus:
    """Whether the first-run setup still has to be done."""
    return SetupStatus(setup_required=not await accounts.setup_completed(db))


@router.post("/setup", status_code=status.HTTP_201_CREATED, responses=problems(403, 409))
async def setup(body: SetupRequest, db: Db, request: Request, response: Response) -> UserOut:
    """Create the first administrator and log in. Only possible once, and only with the setup
    code, which the server logs at start and `folianto setup-code` prints."""
    preset = get_settings().setup_code
    code = await accounts.setup_code(db, preset.get_secret_value() if preset else None)
    if code is not None and not accounts.same_setup_code(code, body.setup_code):
        await db.commit()  # keeps a code that was only created now
        log.warning("setup refused: wrong setup code")
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "wrong setup code; it is in the server's log, or run: folianto setup-code",
        )
    try:
        user = await accounts.complete_setup(db, body.username, body.password, body.display_name)
    except accounts.AccountError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    return await login_response(db, user, request, response)


@router.post("/session", responses=problems(401, 429, 503))
async def login(body: LoginRequest, db: Db, request: Request, response: Response) -> UserOut:
    """Log in with username and password (local or LDAP account); sets the session cookie."""
    started = time.monotonic()
    attempt = begin_attempt(request, body.username)
    try:
        async with request.app.state.login_slots.enter():
            user = await password_login(
                db, get_settings(), request.app.state.ldap, body.username, body.password
            )
            if user is None:
                await db.rollback()  # gives the connection back before the wait below
    except ldap.LdapUnavailableError as error:
        attempt.forgive(success=False)
        await db.rollback()
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "the user directory is not available"
        ) from error
    except HTTPException:  # no free slot: the password was not checked
        attempt.forgive(success=False)
        raise
    if user is None:
        await asyncio.sleep(max(0.0, started + MIN_REFUSAL_SECONDS - time.monotonic()))
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "wrong username or password")
    attempt.forgive(success=True)
    return await login_response(db, user, request, response)


@router.delete("/session", status_code=status.HTTP_204_NO_CONTENT)
async def logout(db: Db, request: Request, response: Response) -> None:
    """Log out: ends the session and removes the cookie."""
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        await accounts.end_session(db, token)
        await db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/session", responses=problems(401))
async def me(user: CurrentUser) -> UserOut:
    """The logged-in user."""
    return UserOut.model_validate(user)


@router.put(
    "/session/password",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=problems(400, 409, 429),
)
async def change_password(
    body: PasswordChange, user: SessionUser, db: Db, request: Request
) -> None:
    """Change the own password. Ends all sessions of the user and revokes their access tokens
    (unless `revoke_tokens` is false). Only for local accounts."""
    if user.source != "local":
        raise HTTPException(status.HTTP_409_CONFLICT, "the password is managed by the directory")
    attempt = begin_attempt(request, user.username)
    if not await verify_password_async(user.password_hash, body.current_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "current password is wrong")
    attempt.forgive(success=True)
    await accounts.set_password(db, user, body.new_password, revoke_tokens=body.revoke_tokens)
    await db.commit()


@router.put("/session/preferences", responses=problems(401, 403))
async def update_preferences(body: Preferences, user: SessionUser, db: Db) -> UserOut:
    """Change the own personal settings, such as the colour theme of the web interface."""
    await accounts.set_theme(db, user, body.theme)
    await db.commit()
    return UserOut.model_validate(user)
