import asyncio
import time

import pytest

from folianto import security
from folianto.security import hash_password, new_session_token, token_hash, verify_password


def test_hash_and_verify() -> None:
    hashed = hash_password("secret-password")
    assert hashed.startswith("$argon2id$")
    assert verify_password(hashed, "secret-password")
    assert not verify_password(hashed, "wrong-password")


def test_verify_rejects_invalid_hash() -> None:
    assert not verify_password("not-a-hash", "secret-password")


def test_session_tokens_are_random_and_hashed() -> None:
    first, second = new_session_token(), new_session_token()
    assert first != second
    assert token_hash(first) == token_hash(first)
    assert len(token_hash(first)) == 64


async def test_async_hashing_and_verification() -> None:
    hashed = await security.hash_password_async("secret-password")
    assert await security.verify_password_async(hashed, "secret-password")
    assert not await security.verify_password_async(hashed, "wrong")
    assert not await security.verify_password_async(None, "secret-password")


async def test_hashing_does_not_block_the_event_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    def slow(password_hash: str, password: str) -> bool:
        time.sleep(0.3)
        return True

    monkeypatch.setattr(security, "verify_password", slow)
    check = asyncio.create_task(security.verify_password_async("hash", "password"))
    started = time.monotonic()
    await asyncio.sleep(0.01)
    assert time.monotonic() - started < 0.2
    assert await check


def test_an_unknown_user_costs_a_real_verification(monkeypatch: pytest.MonkeyPatch) -> None:
    checked: list[str] = []
    monkeypatch.setattr(security, "verify_password", lambda hashed, _: checked.append(hashed))
    assert security.verify_unknown_user("password") is False
    assert checked[0].startswith("$argon2id$")
