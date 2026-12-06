"""Explicit-invalidation in-memory analytics cache keyed by (scenario, data_version)."""

from __future__ import annotations

import threading
from typing import Generic, TypeVar

T = TypeVar("T")


class AnalyticsCache(Generic[T]):
    """Stores computed network snapshots and invalidates them on any state mutation."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._store: dict[tuple[str, int], T] = {}
        self.hits: int = 0
        self.misses: int = 0

    def get(self, scenario_key: str, data_version: int) -> T | None:
        """Retrieve a cached snapshot for exact (scenario_key, data_version)."""
        with self._lock:
            val = self._store.get((scenario_key, data_version))
            if val is not None:
                self.hits += 1
            else:
                self.misses += 1
            return val

    def set(self, scenario_key: str, data_version: int, value: T) -> None:
        """Store a computed snapshot and drop older versions for the same scenario."""
        with self._lock:
            stale_keys = [k for k in self._store if k[0] == scenario_key and k[1] != data_version]
            for k in stale_keys:
                del self._store[k]
            self._store[(scenario_key, data_version)] = value

    def invalidate(self, scenario_key: str | None = None) -> None:
        """Explicitly evict cached snapshots for one scenario or all scenarios."""
        with self._lock:
            if scenario_key is None:
                self._store.clear()
            else:
                for k in [key for key in self._store if key[0] == scenario_key]:
                    del self._store[k]
