from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager
from ipaddress import ip_address, ip_network
from math import ceil
from threading import Lock
from time import monotonic

from fastapi import HTTPException

from .constants import (
    LIMITER_MAX_TRACKED_KEYS,
    LIMITER_SWEEP_INTERVAL_SECONDS,
    LOGIN_ACCOUNT_KEY_MAX_LENGTH,
    LOGIN_IPV6_PREFIX_LENGTH,
    LOGIN_MAX_ATTEMPTS_PER_ACCOUNT,
    LOGIN_MAX_ATTEMPTS_PER_IP,
    LOGIN_MAX_PARALLEL_HASHES,
    LOGIN_PARALLEL_RETRY_AFTER_SECONDS,
    LOGIN_WINDOW_SECONDS,
    REGISTER_MAX_PER_IP,
    REGISTER_WINDOW_SECONDS,
)
from .identifiers import login_key


def account_key(identifier: str) -> str:
    """Key the per-account budget on the same value the account lookup matches.

    The login route passes "user:<id>" for an existing account, so its username and email
    share one budget. Unknown identifiers are keyed like the lookup: emails normalized,
    legacy usernames exact, so accounts that differ only in letter case never share a budget.
    """
    return login_key(identifier)[:LOGIN_ACCOUNT_KEY_MAX_LENGTH]


def ip_key(ip: str) -> str:
    """Group IPv6 clients by prefix so rotating addresses inside one allocation does not
    yield fresh budgets. IPv4 addresses and non-address peers are used as they are."""
    try:
        address = ip_address(ip)
    except ValueError:
        return ip
    if address.version == 6:
        return str(ip_network(f"{address}/{LOGIN_IPV6_PREFIX_LENGTH}", strict=False))
    return str(address)


def too_many(retry_after: int, message: str) -> HTTPException:
    return HTTPException(429, message, headers={"Retry-After": str(retry_after)})


class _SlidingWindows:
    """Attempt timestamps per key, kept only while they are inside the window."""

    def __init__(self, limit: int, window: float) -> None:
        self.limit = limit
        self.window = window
        self._attempts: dict[str, deque[float]] = {}

    def retry_after(self, key: str, now: float) -> int | None:
        attempts = self._attempts.get(key)
        if attempts is None:
            return None
        while attempts and now - attempts[0] >= self.window:
            attempts.popleft()
        if not attempts:
            del self._attempts[key]
            return None
        if len(attempts) >= self.limit:
            return max(1, ceil(self.window - (now - attempts[0])))
        return None

    def record(self, key: str, now: float) -> None:
        self._attempts.setdefault(key, deque()).append(now)

    def sweep(self, now: float) -> None:
        for key in [key for key, attempts in self._attempts.items() if now - attempts[-1] >= self.window]:
            del self._attempts[key]

    def tracks(self, key: str) -> bool:
        return key in self._attempts

    def __len__(self) -> int:
        return len(self._attempts)


class HashSlots:
    """Bound on concurrent Argon2id hashes shared by login and registration.

    A capacity guard for the 256 MiB container, not a per-user quota: slots are released as
    soon as a hash finishes.
    """

    def __init__(self, capacity: int = LOGIN_MAX_PARALLEL_HASHES) -> None:
        self._capacity = capacity
        self._in_use = 0
        self._lock = Lock()

    def try_acquire(self) -> bool:
        with self._lock:
            if self._in_use >= self._capacity:
                return False
            self._in_use += 1
            return True

    def release(self) -> None:
        with self._lock:
            self._in_use -= 1


class _WindowedLimiter:
    """Shared machinery: sliding windows per dimension plus a hash slot per admitted attempt.

    Rejected attempts are never recorded. State lives in one worker process and resets when it
    restarts; idle keys are swept once per window so memory follows recent traffic.
    """

    def __init__(
        self,
        windows: dict[str, _SlidingWindows],
        slots: HashSlots | None,
        message: str,
        max_keys: int = LIMITER_MAX_TRACKED_KEYS,
    ) -> None:
        self._windows = windows
        self._slots = slots or HashSlots()
        self._message = message
        self._max_keys = max_keys
        self._last_sweep = monotonic()
        self._lock = Lock()

    def tracked_keys(self) -> int:
        with self._lock:
            return sum(len(window) for window in self._windows.values())

    def _sweep(self, now: float) -> None:
        for window in self._windows.values():
            window.sweep(now)
        self._last_sweep = now

    @contextmanager
    def _attempt(self, keys: dict[str, str]) -> Iterator[None]:
        with self._lock:
            now = monotonic()
            if now - self._last_sweep >= LIMITER_SWEEP_INTERVAL_SECONDS:
                self._sweep(now)
            waits = [
                wait
                for name, key in keys.items()
                if (wait := self._windows[name].retry_after(key, now)) is not None
            ]
            if waits:
                raise too_many(max(waits), self._message)
            new_keys = [name for name, key in keys.items() if not self._windows[name].tracks(key)]
            if any(len(self._windows[name]) >= self._max_keys for name in new_keys):
                self._sweep(now)
                if any(len(self._windows[name]) >= self._max_keys for name in new_keys):
                    # Fail closed for unseen clients rather than grow without bound.
                    raise too_many(LIMITER_SWEEP_INTERVAL_SECONDS, self._message)
            if not self._slots.try_acquire():
                raise too_many(LOGIN_PARALLEL_RETRY_AFTER_SECONDS, self._message)
            for name, key in keys.items():
                self._windows[name].record(key, now)
        try:
            yield
        finally:
            self._slots.release()


class LoginLimiter(_WindowedLimiter):
    """Per-client-IP and per-account login budgets plus the shared hash bound."""

    def __init__(
        self,
        *,
        per_ip: int = LOGIN_MAX_ATTEMPTS_PER_IP,
        per_account: int = LOGIN_MAX_ATTEMPTS_PER_ACCOUNT,
        window: float = LOGIN_WINDOW_SECONDS,
        max_parallel: int = LOGIN_MAX_PARALLEL_HASHES,
        slots: HashSlots | None = None,
        max_keys: int = LIMITER_MAX_TRACKED_KEYS,
    ) -> None:
        super().__init__(
            {"ip": _SlidingWindows(per_ip, window), "account": _SlidingWindows(per_account, window)},
            slots or HashSlots(max_parallel),
            "Too many login attempts.",
            max_keys,
        )

    def attempt(self, ip: str, account: str):
        return self._attempt({"ip": ip_key(ip), "account": account_key(account)})


class RegisterLimiter(_WindowedLimiter):
    """Per-client-IP registration budget plus the shared hash bound."""

    def __init__(
        self,
        *,
        per_ip: int = REGISTER_MAX_PER_IP,
        window: float = REGISTER_WINDOW_SECONDS,
        slots: HashSlots | None = None,
        max_keys: int = LIMITER_MAX_TRACKED_KEYS,
    ) -> None:
        super().__init__({"ip": _SlidingWindows(per_ip, window)}, slots, "Too many registrations.", max_keys)

    def attempt(self, ip: str):
        return self._attempt({"ip": ip_key(ip)})
