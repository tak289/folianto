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
