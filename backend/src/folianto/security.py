"""Password hashing (Argon2id) and session tokens."""

import asyncio
import hashlib
import os
import secrets
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_hasher = PasswordHasher()

# Hashing is slow and needs much memory on purpose. It runs in its own few threads, so that the
# server keeps answering and other background work is not held up.
_threads = ThreadPoolExecutor(min(4, os.cpu_count() or 1), thread_name_prefix="password")

MIN_PASSWORD_LENGTH = 8


def hash_password(password: str) -> str:
    """Return an Argon2id hash of ``password``."""
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Return True if ``password`` matches ``password_hash``."""
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


@lru_cache
def _unknown_user_hash() -> str:
    return hash_password(secrets.token_urlsafe(32))


def verify_unknown_user(password: str) -> bool:
    """Take as long as :func:`verify_password` does, and return False.

    Used when there is no password to check, so that the response time does not tell which user
    names exist.
    """
    verify_password(_unknown_user_hash(), password)
    return False


async def hash_password_async(password: str) -> str:
    """:func:`hash_password` without blocking the event loop."""
    return await asyncio.get_running_loop().run_in_executor(_threads, hash_password, password)


async def verify_password_async(password_hash: str | None, password: str) -> bool:
    """:func:`verify_password` without blocking the event loop. Without a hash (unknown user),
    the answer is False after the same time."""
    loop = asyncio.get_running_loop()
    if password_hash is None:
        return await loop.run_in_executor(_threads, verify_unknown_user, password)
    return await loop.run_in_executor(_threads, verify_password, password_hash, password)


def new_session_token() -> str:
    """Return a new random session token for the client's cookie."""
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    """Return the hash under which a session token is stored."""
    return hashlib.sha256(token.encode()).hexdigest()
