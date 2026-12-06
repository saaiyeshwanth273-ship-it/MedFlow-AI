"""Thread-safe in-memory rate limiting, composite (username, IP), and global username lockout."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass

from app.core.exceptions import RateLimitError

_MAX_LOCKOUT_SECONDS = 3600


@dataclass
class _LoginTracker:
    failures: int = 0
    strikes: int = 0
    locked_until: float = 0.0


class RateLimiter:
    """Enforces global IP rate limits, per-IP velocity, (username, IP), and global username caps."""

    def __init__(
        self,
        *,
        global_limit_per_min: int,
        login_max_attempts: int,
        login_lockout_seconds: int,
        login_ip_limit_per_min: int,
        login_username_max_attempts: int = 15,
    ) -> None:
        self._global_limit = global_limit_per_min
        self._login_max_attempts = login_max_attempts
        self._login_username_max_attempts = login_username_max_attempts
        self._base_lockout = login_lockout_seconds
        self._login_ip_limit = login_ip_limit_per_min
        self._lock = threading.Lock()
        self._global_hits: dict[str, deque[float]] = defaultdict(deque)
        self._login_ip_hits: dict[str, deque[float]] = defaultdict(deque)
        self._login_trackers: dict[tuple[str, str], _LoginTracker] = {}
        self._username_trackers: dict[str, _LoginTracker] = {}

    def _prune_window(self, bucket: deque[float], now: float, window_s: float = 60.0) -> None:
        cutoff = now - window_s
        while bucket and bucket[0] < cutoff:
            bucket.popleft()

    def _raise_if_locked(self, tracker: _LoginTracker | None, now: float, msg: str) -> None:
        if tracker and tracker.locked_until > now:
            retry = int(max(1.0, tracker.locked_until - now))
            raise RateLimitError(message=msg, retry_after_seconds=retry)

    def _apply_failure(self, tracker: _LoginTracker, max_attempts: int, now: float) -> None:
        if tracker.locked_until <= now and tracker.failures >= max_attempts:
            tracker.failures = 0
        tracker.failures += 1
        if tracker.failures >= max_attempts:
            tracker.strikes += 1
            duration = min(
                _MAX_LOCKOUT_SECONDS,
                self._base_lockout * (2 ** (tracker.strikes - 1)),
            )
            tracker.locked_until = now + duration

    def check_global_limit(self, client_ip: str) -> None:
        """Reject requests exceeding the per-IP requests/minute budget."""
        now = time.monotonic()
        with self._lock:
            bucket = self._global_hits[client_ip]
            self._prune_window(bucket, now)
            if len(bucket) >= self._global_limit:
                retry = int(max(1.0, 60.0 - (now - bucket[0])))
                raise RateLimitError(retry_after_seconds=retry)
            bucket.append(now)

    def check_login_allowed(self, username: str, client_ip: str) -> None:
        """Enforce (username, IP) lockout, per-username global cap, and per-IP login velocity."""
        now = time.monotonic()
        uname = username.strip().lower()
        with self._lock:
            self._raise_if_locked(
                self._login_trackers.get((uname, client_ip)),
                now,
                "Too many failed login attempts. Account temporarily locked for this IP.",
            )
            self._raise_if_locked(
                self._username_trackers.get(uname),
                now,
                "Too many failed login attempts for this account across multiple sources.",
            )
            ip_bucket = self._login_ip_hits[client_ip]
            self._prune_window(ip_bucket, now)
            if len(ip_bucket) >= self._login_ip_limit:
                retry = int(max(1.0, 60.0 - (now - ip_bucket[0])))
                raise RateLimitError(retry_after_seconds=retry)
            ip_bucket.append(now)

    def record_login_failure(self, username: str, client_ip: str) -> None:
        """Increment failure streak for both (username, IP) and per-username global cap."""
        now = time.monotonic()
        uname = username.strip().lower()
        with self._lock:
            ip_tracker = self._login_trackers.setdefault((uname, client_ip), _LoginTracker())
            self._apply_failure(ip_tracker, self._login_max_attempts, now)
            user_tracker = self._username_trackers.setdefault(uname, _LoginTracker())
            self._apply_failure(user_tracker, self._login_username_max_attempts, now)

    def record_login_success(self, username: str, client_ip: str) -> None:
        """Reset failure counters after successful authentication."""
        uname = username.strip().lower()
        with self._lock:
            self._login_trackers.pop((uname, client_ip), None)
            self._username_trackers.pop(uname, None)

    def reset(self) -> None:
        """Clear all rate-limit state (used for deterministic test isolation)."""
        with self._lock:
            self._global_hits.clear()
            self._login_ip_hits.clear()
            self._login_trackers.clear()
            self._username_trackers.clear()
