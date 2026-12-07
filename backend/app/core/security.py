"""Cryptographic helpers: Argon2id hashing, HS256 JWTs with token_version, and CSRF."""

from __future__ import annotations

import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, TypedDict, Unpack

import jwt
from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import Settings
from app.core.exceptions import AuthenticationError

_ALLOWED_JWT_ALGORITHMS = ["HS256"]

# OWASP-aligned Argon2id parameters (64 MiB memory, 3 iterations, 4 lanes).
_HASHER = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)

# Precomputed dummy Argon2id hash so unknown usernames take equivalent verification time.
_DUMMY_PASSWORD_HASH: str = _HASHER.hash(secrets.token_urlsafe(32))


@dataclass(frozen=True)
class TokenClaims:
    """Validated JWT claims extracted after strict signature and claim checks."""

    user_id: int
    username: str
    role: str
    facility_id: int | None
    token_version: int
    jti: str


@dataclass(frozen=True)
class AccessTokenRequest:
    """Subject identity and runtime settings for issuing an HS256 JWT."""

    user_id: int
    username: str
    role: str
    facility_id: int | None
    token_version: int
    settings: Settings


class AccessTokenKwargs(TypedDict):
    """Keyword-argument contract for ``create_access_token``."""

    user_id: int
    username: str
    role: str
    facility_id: int | None
    token_version: int
    settings: Settings


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _HASHER.hash(plain_password)


def verify_password(plain_password: str, stored_hash: str | None) -> bool:
    """Verify a password in constant work even when the account does not exist."""
    target_hash = stored_hash if stored_hash else _DUMMY_PASSWORD_HASH
    try:
        matched = bool(_HASHER.verify(target_hash, plain_password))
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False
    return matched and stored_hash is not None


def create_access_token(**kwargs: Unpack[AccessTokenKwargs]) -> str:
    """Create a short-lived HS256 JWT bound to issuer, audience, and token_version."""
    req = AccessTokenRequest(**kwargs)
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": str(req.user_id),
        "usr": req.username,
        "role": req.role,
        "fid": req.facility_id,
        "tv": req.token_version,
        "jti": secrets.token_urlsafe(16),
        "iss": req.settings.jwt_issuer,
        "aud": req.settings.jwt_audience,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=req.settings.jwt_access_ttl_minutes)).timestamp()),
    }
    return jwt.encode(payload, req.settings.jwt_secret_key, algorithm="HS256")


def decode_access_token(token: str, settings: Settings) -> TokenClaims:
    """Decode and strictly verify a JWT using an explicit HS256 algorithm allow-list."""
    try:
        header = jwt.get_unverified_header(token)
        if header.get("alg") not in _ALLOWED_JWT_ALGORITHMS:
            raise AuthenticationError("Invalid authentication token.", code="INVALID_TOKEN")
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=_ALLOWED_JWT_ALGORITHMS,
            audience=settings.jwt_audience,
            issuer=settings.jwt_issuer,
            options={"require": ["exp", "iat", "iss", "aud", "sub", "usr", "role", "tv", "jti"]},
        )
        return TokenClaims(
            user_id=int(payload["sub"]),
            username=str(payload["usr"]),
            role=str(payload["role"]),
            facility_id=int(payload["fid"]) if payload.get("fid") is not None else None,
            token_version=int(payload["tv"]),
            jti=str(payload["jti"]),
        )
    except AuthenticationError:
        raise
    except (jwt.PyJWTError, KeyError, TypeError, ValueError) as exc:
        raise AuthenticationError("Invalid or expired session.", code="INVALID_TOKEN") from exc


def generate_csrf_token() -> str:
    """Generate a cryptographically random double-submit CSRF token."""
    return secrets.token_urlsafe(32)


def verify_csrf_token(cookie_token: str | None, header_token: str | None) -> bool:
    """Compare CSRF cookie and header values using constant-time digest comparison."""
    if not cookie_token or not header_token:
        return False
    return hmac.compare_digest(cookie_token.encode("utf-8"), header_token.encode("utf-8"))
