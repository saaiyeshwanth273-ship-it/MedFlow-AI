"""Typed application exception hierarchy mapped to safe client HTTP responses."""

from __future__ import annotations


class MedFlowError(Exception):
    """Base error exposing only a client-safe message and machine-readable code."""

    def __init__(
        self,
        message: str,
        code: str = "INTERNAL_ERROR",
        status_code: int = 500,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


class ValidationError(MedFlowError):
    """Raised when domain or API input fails semantic validation."""

    def __init__(self, message: str, code: str = "VALIDATION_ERROR") -> None:
        super().__init__(message=message, code=code, status_code=400)


class AuthenticationError(MedFlowError):
    """Raised when credentials or session tokens are missing, invalid, or revoked."""

    def __init__(
        self, message: str = "Authentication required.", code: str = "AUTH_FAILED"
    ) -> None:
        super().__init__(message=message, code=code, status_code=401)


class AuthorizationError(MedFlowError):
    """Raised when an authenticated actor lacks role or object-level permission."""

    def __init__(self, message: str = "Access denied.", code: str = "FORBIDDEN") -> None:
        super().__init__(message=message, code=code, status_code=403)


class NotFoundError(MedFlowError):
    """Raised when a requested resource does not exist."""

    def __init__(self, message: str = "Resource not found.", code: str = "NOT_FOUND") -> None:
        super().__init__(message=message, code=code, status_code=404)


class ConflictError(MedFlowError):
    """Raised on optimistic-lock races, expired proposals, or failed live constraints."""

    def __init__(self, message: str, code: str = "CONFLICT") -> None:
        super().__init__(message=message, code=code, status_code=409)


class PayloadTooLargeError(MedFlowError):
    """Raised when an incoming request body exceeds configured byte limits."""

    def __init__(self, message: str = "Request body too large.") -> None:
        super().__init__(message=message, code="PAYLOAD_TOO_LARGE", status_code=413)


class RateLimitError(MedFlowError):
    """Raised when IP or composite (username, IP) rate/lockout thresholds trigger."""

    def __init__(
        self,
        message: str = "Too many requests. Please try again later.",
        retry_after_seconds: int = 60,
    ) -> None:
        super().__init__(message=message, code="RATE_LIMITED", status_code=429)
        self.retry_after_seconds = max(1, retry_after_seconds)
