"""Thread-safe in-memory rate limiting and composite (username, IP) login lockout."""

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
    """Enforces global IP rate limits, per-IP login velocity, and (username, IP) lockouts."""

    def __init__(
        self,
        *,
        global_limit_per_min: int,
        login_max_attempts: int,
        login_lockout_seconds: int,
        login_ip_limit_per_min: int,
    ) -> None:
        self._global_limit = global_limit_per_min
        self._login_max_attempts = login_max_attempts
        self._base_lockout = login_lockout_seconds
        self._login_ip_limit = login_ip_limit_per_min
        self._lock = threading.Lock()
        self._global_hits: dict[str, deque[float]] = defaultdict(deque)
        self._login_ip_hits: dict[str, deque[float]] = defaultdict(deque)
        self._login_trackers: dict[tuple[str, str], _LoginTracker] = {}

    def _prune_window(self, bucket: deque[float], now: float, window_s: float = 60.0) -> None:
        cutoff = now - window_s
        while bucket and bucket[0] < cutoff:
            bucket.popleft()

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
        """Enforce both composite (username, IP) lockout and per-IP login velocity cap."""
        now = time.monotonic()
        key = (username.strip().lower(), client_ip)
        with self._lock:
            tracker = self._login_trackers.get(key)
            if tracker and tracker.locked_until > now:
                retry = int(max(1.0, tracker.locked_until - now))
                raise RateLimitError(
                    message=(
                        "Too many failed login attempts. Account temporarily locked for this IP."
                    ),
                    retry_after_seconds=retry,
                )
            ip_bucket = self._login_ip_hits[client_ip]
            self._prune_window(ip_bucket, now)
            if len(ip_bucket) >= self._login_ip_limit:
                retry = int(max(1.0, 60.0 - (now - ip_bucket[0])))
                raise RateLimitError(retry_after_seconds=retry)
            ip_bucket.append(now)

    def record_login_failure(self, username: str, client_ip: str) -> None:
        """Increment failed login streak for (username, IP) and apply backoff lockout."""
        now = time.monotonic()
        key = (username.strip().lower(), client_ip)
        with self._lock:
            tracker = self._login_trackers.setdefault(key, _LoginTracker())
            if tracker.locked_until <= now and tracker.failures >= self._login_max_attempts:
                tracker.failures = 0
            tracker.failures += 1
            if tracker.failures >= self._login_max_attempts:
                tracker.strikes += 1
                duration = min(
                    _MAX_LOCKOUT_SECONDS,
                    self._base_lockout * (2 ** (tracker.strikes - 1)),
                )
                tracker.locked_until = now + duration

    def record_login_success(self, username: str, client_ip: str) -> None:
        """Reset failure counters for (username, IP) after successful authentication."""
        key = (username.strip().lower(), client_ip)
        with self._lock:
            self._login_trackers.pop(key, None)

    def reset(self) -> None:
        """Clear all rate-limit state (used for deterministic test isolation)."""
        with self._lock:
            self._global_hits.clear()
            self._login_ip_hits.clear()
            self._login_trackers.clear()
