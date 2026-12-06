"""Pure ASGI security headers, correlation ID, body size limit, and rate limit middleware."""

from __future__ import annotations

import logging
import secrets

from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import Settings
from app.core.exceptions import MedFlowError, PayloadTooLargeError, RateLimitError
from app.core.logging import correlation_id_ctx
from app.core.rate_limit import RateLimiter
from app.schemas.common import ErrorResponse

# Strict zero-inline-style CSP (no 'unsafe-inline', no 'unsafe-eval').
STRICT_CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "img-src 'self' data:; "
    "font-src 'self'; "
    "connect-src 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "object-src 'none'"
)


def build_error_response(
    status_code: int, code: str, message: str, extra_headers: dict[str, str] | None = None
) -> JSONResponse:
    """Create a generic safe error JSON response with active correlation ID."""
    payload = ErrorResponse(
        code=code, message=message, correlation_id=correlation_id_ctx.get()
    ).model_dump()
    return JSONResponse(status_code=status_code, content=payload, headers=extra_headers)


class SecurityAndLimitsMiddleware:
    """Pure ASGI middleware avoiding BaseHTTPMiddleware streaming overhead and deadlocks."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        settings: Settings,
        rate_limiter: RateLimiter,
        logger: logging.Logger,
    ) -> None:
        self._app = app
        self._settings = settings
        self._rate_limiter = rate_limiter
        self._logger = logger

    def _security_headers(self, corr_id: str) -> list[tuple[bytes, bytes]]:
        headers: list[tuple[bytes, bytes]] = [
            (b"x-correlation-id", corr_id.encode("ascii")),
            (b"content-security-policy", STRICT_CSP.encode("ascii")),
            (b"x-content-type-options", b"nosniff"),
            (b"x-frame-options", b"DENY"),
            (b"referrer-policy", b"no-referrer"),
            (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
        ]
        if self._settings.app_env == "production":
            headers.append((b"strict-transport-security", b"max-age=31536000; includeSubDomains"))
        return headers

    def _extract_header(self, scope: Scope, name: bytes) -> str | None:
        for k, v in scope.get("headers", ()):
            if k.lower() == name and isinstance(v, (bytes, bytearray)):
                return bytes(v).decode("latin-1")
        return None

    def _check_content_length_and_rate(self, scope: Scope) -> None:
        cl_hdr = self._extract_header(scope, b"content-length")
        if cl_hdr is not None:
            try:
                if int(cl_hdr) > self._settings.max_request_body_bytes:
                    raise PayloadTooLargeError()
            except ValueError:
                pass
        client = scope.get("client")
        client_ip = str(client[0]) if client and client[0] else "unknown"
        self._rate_limiter.check_global_limit(client_ip)

    def _wrap_receive(self, receive: Receive) -> Receive:
        max_bytes = self._settings.max_request_body_bytes
        bytes_read = 0

        async def _guarded_receive() -> Message:
            nonlocal bytes_read
            msg = await receive()
            if msg["type"] == "http.request":
                bytes_read += len(msg.get("body", b""))
                if bytes_read > max_bytes:
                    raise PayloadTooLargeError()
            return msg

        return _guarded_receive

    def _wrap_send(
        self, send: Send, sec_headers: list[tuple[bytes, bytes]], started: list[bool]
    ) -> Send:
        async def _send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                started[0] = True
                raw_headers: list[tuple[bytes, bytes]] = list(message.get("headers", []))
                existing = {k.lower() for k, _ in raw_headers}
                for hk, hv in sec_headers:
                    if hk not in existing:
                        raw_headers.append((hk, hv))
                message = {**message, "headers": raw_headers}
            await send(message)

        return _send_with_headers

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        corr_id = secrets.token_hex(8)
        token = correlation_id_ctx.set(corr_id)
        started = [False]
        wrapped_send = self._wrap_send(send, self._security_headers(corr_id), started)
        try:
            self._check_content_length_and_rate(scope)
            await self._app(scope, self._wrap_receive(receive), wrapped_send)
        except RateLimitError as exc:
            if not started[0]:
                resp = build_error_response(
                    exc.status_code,
                    exc.code,
                    exc.message,
                    extra_headers={"Retry-After": str(exc.retry_after_seconds)},
                )
                await resp(scope, receive, wrapped_send)
        except MedFlowError as exc:
            if not started[0]:
                resp = build_error_response(exc.status_code, exc.code, exc.message)
                await resp(scope, receive, wrapped_send)
        except Exception:  # noqa: BLE001 - prevent stack trace leakage to clients
            self._logger.exception("Unhandled error in ASGI pipeline")
            if not started[0]:
                resp = build_error_response(500, "INTERNAL_ERROR", "An unexpected error occurred.")
                await resp(scope, receive, wrapped_send)
        finally:
            correlation_id_ctx.reset(token)
