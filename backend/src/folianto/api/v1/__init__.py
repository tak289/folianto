"""Version 1 of the HTTP API."""

from fastapi import APIRouter

from folianto.api.v1 import documents, libraries, search, session, system, tokens, users

router = APIRouter(prefix="/api/v1")
for module in (system, session, tokens, users, libraries, documents, search):
    router.include_router(module.router)
