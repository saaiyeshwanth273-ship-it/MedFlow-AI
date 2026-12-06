"""Cached 7-stage network analytics service anchored strictly to persisted as_of_date."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.cache import AnalyticsCache
from app.core.exceptions import ValidationError
from app.domain.pipeline import PipelineSnapshot, run_network_pipeline
from app.domain.validation import DomainValidationError
from app.repositories.inventory_repo import InventoryRepository, LoadedScenario


@dataclass(frozen=True)
class CachedAnalysis:
    """Paired LoadedScenario + computed PipelineSnapshot cached per data_version."""

    loaded: LoadedScenario
    snapshot: PipelineSnapshot


class AnalyticsService:
    """Computes and caches deterministic network snapshots with explicit invalidation."""

    def __init__(self) -> None:
        self._cache: AnalyticsCache[CachedAnalysis] = AnalyticsCache()

    @property
    def cache_stats(self) -> dict[str, int]:
        """Expose cache hit/miss counts for benchmark instrumentation."""
        return {"hits": self._cache.hits, "misses": self._cache.misses}

    def get_analysis(self, db: Session, scenario_key: str) -> CachedAnalysis:
        """Return cached snapshot for current data_version or recompute the 7-stage pipeline."""
        repo = InventoryRepository(db)
        meta = repo.get_metadata(scenario_key)
        cached = self._cache.get(scenario_key, meta.data_version)
        if cached is not None:
            return cached

        loaded = repo.load_scenario(scenario_key)
        try:
            snapshot = run_network_pipeline(
                facilities=loaded.facilities,
                medicines=loaded.medicines,
                batches=loaded.batches,
                consumption_by_pair=loaded.consumption_by_pair,
                lead_times=loaded.lead_times,
                distances=loaded.distances,
                as_of_date=loaded.as_of_date,
                seed=loaded.seed_value,
                persisted_transfers=loaded.persisted_transfers,
            )
        except DomainValidationError as exc:
            raise ValidationError(str(exc), code="DATA_VALIDATION_ERROR") from exc

        result = CachedAnalysis(loaded=loaded, snapshot=snapshot)
        self._cache.set(scenario_key, loaded.data_version, result)
        return result

    def invalidate(self, scenario_key: str | None = None) -> None:
        """Explicitly evict cached snapshots after any state mutation."""
        self._cache.invalidate(scenario_key)
