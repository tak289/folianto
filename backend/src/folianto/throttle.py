"""Slows down guessing of passwords.

Failed logins are counted per user name and address, and per address. Too many within the window
block further attempts for a while; a correct password does not help then. Counting user names
only together with an address means that nobody can lock a user out from elsewhere. The counters
live in memory: the server is one process, and a restart may forget them.
"""

import ipaddress
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

WINDOW_SECONDS = 15 * 60
# Forget old counters when there are this many, so that they cannot fill the memory.
MAX_KEYS = 10_000


def client_key(address: str | None) -> str:
    """The address to count for a client; IPv6 clients usually own a whole /64 network."""
    try:
        ip = ipaddress.ip_address((address or "").partition("%")[0])
    except ValueError:
        return address or "unknown"
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return str(ip.ipv4_mapped)
        return str(ipaddress.ip_network((ip, 64), strict=False))
    return str(ip)


@dataclass
class LoginThrottle:
    """Limits failed logins. A limit of 0 switches that limit off."""

    per_user: int
    per_address: int
    window: float = WINDOW_SECONDS
    clock: Callable[[], float] = time.monotonic
    _attempts: dict[tuple[str, ...], deque[float]] = field(default_factory=dict)

    def _limits(
        self, username: str, address: str | None, shared: bool
    ) -> list[tuple[tuple[str, ...], int]]:
        client = client_key(address)
        keys: list[tuple[tuple[str, ...], int]] = [
            ((client, username.strip().lower()), self.per_user)
        ]
        if not shared:
            keys.append(((client,), self.per_address))
        return [(key, limit) for key, limit in keys if limit > 0]

    def begin(self, username: str, address: str | None, *, shared: bool = False) -> int:
        """Count an attempt; return 0 if it may go ahead, else the seconds to wait.

        The attempt counts from its start, so that many at the same time are limited as well;
        :meth:`forgive` takes it back. ``shared`` says that the address stands for many clients
        (an unknown proxy): the limit per address would block all of them, so it is left out.
        """
        now = self.clock()
        if len(self._attempts) >= MAX_KEYS:
            self._prune(now)
        limits = self._limits(username, address, shared)
        wait = 0.0
        for key, limit in limits:
            attempts = self._attempts.get(key, deque())
            while attempts and attempts[0] <= now - self.window:
                attempts.popleft()
            if len(attempts) >= limit:
                wait = max(wait, attempts[-limit] + self.window - now)
        if wait > 0:
            return int(wait) + 1
        for key, _ in limits:
            self._attempts.setdefault(key, deque()).append(now)
        return 0

    def forgive(
        self, username: str, address: str | None, *, success: bool, shared: bool = False
    ) -> None:
        """The attempt was no wrong guess: do not count it. A successful login also forgets the
        earlier failures of this user from this address."""
        client = client_key(address)
        for key, _ in self._limits(username, address, shared):
            attempts = self._attempts.get(key)
            if not attempts:
                continue
            attempts.pop()
            if not attempts or (success and key != (client,)):
                del self._attempts[key]

    def _prune(self, now: float) -> None:
        """Drop counters without recent attempts; if that is not enough, the oldest ones."""
        recent = {k: a for k, a in self._attempts.items() if a and a[-1] > now - self.window}
        newest_first = sorted(recent.items(), key=lambda item: item[1][-1], reverse=True)
        self._attempts = dict(newest_first[: MAX_KEYS // 2])
