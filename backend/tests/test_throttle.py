import pytest

from folianto import throttle
from folianto.throttle import LoginThrottle, client_key


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.mark.parametrize(
    ("address", "key"),
    [
        ("192.0.2.1", "192.0.2.1"),
        ("2001:db8::1", "2001:db8::/64"),
        ("2001:db8::ffff:1", "2001:db8::/64"),
        ("fe80::1%eth0", "fe80::/64"),
        ("::ffff:192.0.2.1", "192.0.2.1"),
        ("testclient", "testclient"),
        (None, "unknown"),
    ],
)
def test_client_key(address: str | None, key: str) -> None:
    assert client_key(address) == key


def test_failures_of_one_user_block_only_that_user_and_address(clock: Clock) -> None:
    limit = LoginThrottle(3, 100, clock=clock)
    assert [limit.begin("anna", "192.0.2.1") for _ in range(3)] == [0, 0, 0]
    assert limit.begin(" Anna", "192.0.2.1") == 901
    assert limit.begin("bob", "192.0.2.1") == 0
    assert limit.begin("anna", "192.0.2.2") == 0
    clock.now += 600
    assert limit.begin("anna", "192.0.2.1") == 301
    clock.now += 301
    assert limit.begin("anna", "192.0.2.1") == 0


def test_an_address_is_limited_over_all_users(clock: Clock) -> None:
    limit = LoginThrottle(3, 5, clock=clock)
    assert [limit.begin(f"user{i}", "192.0.2.1") for i in range(5)] == [0] * 5
    assert limit.begin("user6", "192.0.2.1") > 0
    assert limit.begin("user6", "192.0.2.2") == 0


def test_success_forgets_the_failures_of_the_user(clock: Clock) -> None:
    limit = LoginThrottle(3, 4, clock=clock)
    for _ in range(3):
        limit.begin("anna", "192.0.2.1")
    limit.forgive("anna", "192.0.2.1", success=True)
    assert limit.begin("anna", "192.0.2.1") == 0
    # The address still remembers the two wrong guesses: one of four is left.
    assert limit.begin("anna", "192.0.2.1") == 0
    assert limit.begin("anna", "192.0.2.1") > 0


def test_an_attempt_that_was_no_guess_does_not_count(clock: Clock) -> None:
    limit = LoginThrottle(1, 1, clock=clock)
    for _ in range(5):
        assert limit.begin("anna", "192.0.2.1") == 0
        limit.forgive("anna", "192.0.2.1", success=False)
    limit.forgive("anna", "192.0.2.1", success=False)
    assert limit._attempts == {}


def test_limits_can_be_switched_off(clock: Clock) -> None:
    limit = LoginThrottle(0, 0, clock=clock)
    assert [limit.begin("anna", "192.0.2.1") for _ in range(50)] == [0] * 50


def test_memory_is_bounded(clock: Clock, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(throttle, "MAX_KEYS", 10)
    limit = LoginThrottle(3, 0, clock=clock)
    for i in range(100):
        clock.now += 1
        limit.begin(f"user{i}", "192.0.2.1")
    assert len(limit._attempts) <= 10
    assert ("192.0.2.1", "user99") in limit._attempts


def test_a_shared_address_has_no_limit_of_its_own(clock: Clock) -> None:
    limit = LoginThrottle(2, 3, clock=clock)
    for i in range(10):
        assert limit.begin(f"user{i}", "127.0.0.1", shared=True) == 0
    limit.forgive("user1", "127.0.0.1", success=False, shared=True)
    assert limit.begin("user2", "127.0.0.1", shared=True) == 0
    assert limit.begin("user2", "127.0.0.1", shared=True) > 0
