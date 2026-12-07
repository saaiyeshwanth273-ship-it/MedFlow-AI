"""Phase 0 foundation tests: config guards, crypto, rate limiting, cache, append-only DB."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.cache import AnalyticsCache
from app.core.config import Settings
from app.core.exceptions import AuthenticationError, RateLimitError
from app.core.rate_limit import RateLimiter
from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_csrf_token,
    hash_password,
    verify_csrf_token,
    verify_password,
)
from app.db.models import AuditLog
from app.db.session import build_engine, create_session_factory, init_db


@pytest.mark.unit
def test_production_settings_fail_fast_on_weak_secret() -> None:
    """Production mode must refuse weak or placeholder JWT secrets and disable docs."""
    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        Settings(app_env="production", jwt_secret_key="short")

    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        Settings(
            app_env="production",
            jwt_secret_key="replace-with-at-least-32-character-random-secret-key",
        )

    strong = "a" * 48
    prod = Settings(app_env="production", jwt_secret_key=strong, cookie_secure=False)
    assert prod.cookie_secure is True
    assert prod.docs_enabled is False
    assert prod.cors_origin_list == []


@pytest.mark.unit
def test_production_rejects_exact_env_example_placeholder_and_dev_generates_random_secret() -> None:
    """Production startup must reject the exact .env.example placeholder; dev uses random key."""
    env_example = Path(__file__).resolve().parents[2] / ".env.example"
    secret_line = next(
        line.split("=", 1)[1].strip()
        for line in env_example.read_text(encoding="utf-8").splitlines()
        if line.startswith("JWT_SECRET_KEY=")
    )
    assert len(secret_line) >= 32
    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        Settings(app_env="production", jwt_secret_key=secret_line)

    dev_cfg = Settings(app_env="development", jwt_secret_key="")
    assert len(dev_cfg.jwt_secret_key) >= 48
    assert dev_cfg.jwt_secret_key != secret_line
    assert len(dev_cfg.cors_origin_list) > 0


@pytest.mark.unit
def test_cors_rejects_wildcard_with_credentials() -> None:
    """Wildcard CORS origins must be rejected when credentialed cookies are used."""
    cfg = Settings(cors_origins="*")
    with pytest.raises(ValueError, match="Wildcard"):
        _ = cfg.cors_origin_list


@pytest.mark.unit
def test_argon2id_and_dummy_hash_verification() -> None:
    """Password hashing uses argon2id and safely handles missing hashes without error."""
    hashed = hash_password("CorrectHorseBatteryStaple!99")
    assert hashed.startswith("$argon2id$")
    assert verify_password("CorrectHorseBatteryStaple!99", hashed) is True
    assert verify_password("wrong-password", hashed) is False
    assert verify_password("any-password", None) is False


@pytest.mark.unit
def test_jwt_roundtrip_and_alg_none_rejection() -> None:
    """JWT decode verifies HS256, issuer, audience, and rejects alg=none tokens."""
    cfg = Settings(app_env="development", jwt_secret_key="x" * 48)
    token = create_access_token(
        user_id=7,
        username="officer_1",
        role="supply_officer",
        facility_id=None,
        token_version=2,
        settings=cfg,
    )
    claims = decode_access_token(token, cfg)
    assert claims.user_id == 7
    assert claims.role == "supply_officer"
    assert claims.token_version == 2

    # Forged unsigned JWT with alg="none" must fail cleanly.
    forged = "eyJhbGciOiJub25lIiwidHlwIjoiSldUIn0.eyJzdWIiOiIxIn0."
    with pytest.raises(AuthenticationError):
        decode_access_token(forged, cfg)

    csrf = generate_csrf_token()
    assert verify_csrf_token(csrf, csrf) is True
    assert verify_csrf_token(csrf, "different") is False
    assert verify_csrf_token(None, csrf) is False


@pytest.mark.unit
def test_composite_username_ip_lockout_isolates_ips() -> None:
    """Lockout is keyed on (username, IP) so an attacker IP cannot lock out another IP."""
    limiter = RateLimiter(
        global_limit_per_min=100,
        login_max_attempts=3,
        login_lockout_seconds=60,
        login_ip_limit_per_min=50,
    )
    for _ in range(3):
        limiter.check_login_allowed("officer_1", "10.0.0.1")
        limiter.record_login_failure("officer_1", "10.0.0.1")

    with pytest.raises(RateLimitError):
        limiter.check_login_allowed("officer_1", "10.0.0.1")

    # Different IP for the same username is NOT locked out before the global cap.
    limiter.check_login_allowed("officer_1", "10.0.0.2")


@pytest.mark.unit
def test_per_username_global_failed_login_cap_blocks_distributed_ip_stuffing() -> None:
    """Global per-username failure cap blocks distributed multi-IP brute force on one account."""
    limiter = RateLimiter(
        global_limit_per_min=100,
        login_max_attempts=5,
        login_username_max_attempts=6,
        login_lockout_seconds=60,
        login_ip_limit_per_min=50,
    )
    for idx in range(6):
        ip = f"198.51.100.{idx + 1}"
        limiter.check_login_allowed("officer_1", ip)
        limiter.record_login_failure("officer_1", ip)

    with pytest.raises(RateLimitError, match="multiple sources"):
        limiter.check_login_allowed("officer_1", "198.51.100.99")

    # Another username remains unaffected.
    limiter.check_login_allowed("viewer_1", "198.51.100.99")


@pytest.mark.unit
def test_login_lockout_expires_automatically_and_doubles_on_repeat_strike(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Both (username, IP) and global username lockouts expire after the lockout window."""
    clock = [1000.0]
    monkeypatch.setattr("app.core.rate_limit.time.monotonic", lambda: clock[0])

    limiter = RateLimiter(
        global_limit_per_min=100,
        login_max_attempts=2,
        login_username_max_attempts=4,
        login_lockout_seconds=60,
        login_ip_limit_per_min=50,
    )

    # Strike 1 on (officer_1, 10.0.0.1) locks for 60s
    for _ in range(2):
        limiter.check_login_allowed("officer_1", "10.0.0.1")
        limiter.record_login_failure("officer_1", "10.0.0.1")
    with pytest.raises(RateLimitError):
        limiter.check_login_allowed("officer_1", "10.0.0.1")

    # Advance past 60s -> lockout expires cleanly and login is allowed again
    clock[0] += 61.0
    limiter.check_login_allowed("officer_1", "10.0.0.1")

    # Strike 2 triggers global cap (4 total failures) AND doubles (username, IP) backoff to 120s
    for _ in range(2):
        limiter.record_login_failure("officer_1", "10.0.0.1")
    with pytest.raises(RateLimitError):
        limiter.check_login_allowed("officer_1", "10.0.0.1")
    with pytest.raises(RateLimitError, match="multiple sources"):
        limiter.check_login_allowed("officer_1", "10.0.0.2")

    # Still locked at +61s on 10.0.0.1 (strike 2 = 120s), while strike 1 global cap (60s) expired
    clock[0] += 61.0
    limiter.check_login_allowed("officer_1", "10.0.0.2")
    with pytest.raises(RateLimitError):
        limiter.check_login_allowed("officer_1", "10.0.0.1")

    # Advance past 120s -> strike 2 expires too
    clock[0] += 60.0
    limiter.check_login_allowed("officer_1", "10.0.0.1")


@pytest.mark.unit
def test_audit_log_append_only_triggers_block_mutation() -> None:
    """SQLite BEFORE UPDATE/DELETE triggers must enforce append-only audit_logs."""
    engine = build_engine("sqlite:///:memory:")
    init_db(engine)
    session_factory = create_session_factory(engine)
    with session_factory() as db:
        entry = AuditLog(
            correlation_id="corr-1",
            actor_user_id=None,
            actor_username="officer_1",
            actor_role="supply_officer",
            action="LOGIN",
            resource_type="auth",
            resource_id="officer_1",
            outcome="SUCCESS",
            detail_json="{}",
        )
        db.add(entry)
        db.commit()

        with pytest.raises(IntegrityError, match="append-only"):
            db.execute(text("UPDATE audit_logs SET outcome = 'TAMPERED'"))
        db.rollback()

        with pytest.raises(IntegrityError, match="append-only"):
            db.execute(text("DELETE FROM audit_logs"))
        db.rollback()
    engine.dispose()


@pytest.mark.unit
def test_analytics_cache_versioned_invalidation() -> None:
    """Cache returns hits only for matching (scenario, data_version) and supports invalidation."""
    cache: AnalyticsCache[dict[str, int]] = AnalyticsCache()
    assert cache.get("main", 1) is None
    cache.set("main", 1, {"k": 10})
    assert cache.get("main", 1) == {"k": 10}
    assert cache.get("main", 2) is None
    cache.invalidate("main")
    assert cache.get("main", 1) is None
