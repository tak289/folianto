"""Personal access tokens of the logged-in user (web interface only)."""

from fastapi import APIRouter, HTTPException, status

from folianto import tokens
from folianto.api.v1.deps import Db, SessionUser
from folianto.api.v1.schemas import TokenCreate, TokenCreated, TokenOut, problems

router = APIRouter(tags=["tokens"])


@router.get("/session/tokens")
async def list_tokens(user: SessionUser, db: Db) -> list[TokenOut]:
    """The user's personal access tokens (without the secret)."""
    return [TokenOut.model_validate(t) for t in await tokens.list_tokens(db, user)]


@router.post("/session/tokens", status_code=status.HTTP_201_CREATED, responses=problems(422))
async def create_token(body: TokenCreate, user: SessionUser, db: Db) -> TokenCreated:
    """Create a token for agents and scripts. The response contains the token once."""
    try:
        new = await tokens.create_token(db, user, body.name, body.scopes, body.expires_days)
    except tokens.TokenError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error
    await db.commit()
    return TokenCreated(**TokenOut.model_validate(new.token).model_dump(), token=new.secret)


@router.delete(
    "/session/tokens/{token_id}", status_code=status.HTTP_204_NO_CONTENT, responses=problems(404)
)
async def revoke_token(token_id: int, user: SessionUser, db: Db) -> None:
    """Revoke a token at once."""
    if not await tokens.revoke_token(db, user, token_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "token not found")
    await db.commit()
