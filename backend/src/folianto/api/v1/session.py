"""First-run setup, login and logout."""

from fastapi import APIRouter, HTTPException, Request, Response, status

from folianto import accounts
from folianto.api.v1.deps import SESSION_COOKIE, CurrentUser, Db, SessionUser
from folianto.api.v1.schemas import (
    LoginRequest,
    PasswordChange,
    SetupRequest,
    SetupStatus,
    UserOut,
    problems,
)
from folianto.config import get_settings
from folianto.models import User
from folianto.security import verify_password

router = APIRouter(tags=["session"])


def set_session_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.session_days * 86400,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )


async def login_response(db: Db, user: User, response: Response) -> UserOut:
    token = await accounts.start_session(db, user, get_settings().session_days)
    await db.commit()
    set_session_cookie(response, token)
    return UserOut.model_validate(user)


@router.get("/setup")
async def setup_status(db: Db) -> SetupStatus:
    """Whether the first-run setup still has to be done."""
    return SetupStatus(setup_required=not await accounts.setup_completed(db))


@router.post("/setup", status_code=status.HTTP_201_CREATED, responses=problems(409))
async def setup(body: SetupRequest, db: Db, response: Response) -> UserOut:
    """Create the first administrator and log in. Only possible once."""
    try:
        user = await accounts.complete_setup(db, body.username, body.password, body.display_name)
    except accounts.AccountError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    return await login_response(db, user, response)


@router.post("/session", responses=problems(401))
async def login(body: LoginRequest, db: Db, response: Response) -> UserOut:
    """Log in with username and password; sets the session cookie."""
    user = await accounts.authenticate(db, body.username, body.password)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "wrong username or password")
    return await login_response(db, user, response)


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
    responses=problems(400),
)
async def change_password(body: PasswordChange, user: SessionUser, db: Db) -> None:
    """Change the own password. Ends all sessions of the user."""
    if not verify_password(user.password_hash, body.current_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "current password is wrong")
    await accounts.set_password(db, user, body.new_password)
    await db.commit()
