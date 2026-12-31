from __future__ import annotations

import time
import uuid

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import settings
from app.redis_client import RATE_LIMIT_KEY, get_redis

EXEMPT_PATHS = {"/health", "/ready", "/docs", "/openapi.json", "/redoc", "/docs/oauth2-redirect"}

STRICT_RULES: tuple[tuple[str, int, int], ...] = (
    ("/api/v1/auth/request-otp", 60, 300),
    ("/api/v1/auth/email/request", 60, 300),
    ("/api/v1/auth/email/verify", 60, 300),
    ("/api/v1/auth/email/signup", 60, 300),
    ("/api/v1/auth/verify-otp", 60, 300),
    ("/api/v1/auth/redeem", 60, 300),
    ("/api/v1/site/places", 120, 60),
)
TRIP_CREATE_RULE: tuple[str, int, int] = ("/api/v1/trips", 20, 60)
TELEMETRY_RULE: tuple[str, int, int] = ("gps", 600, 60)


_AUDIENCE_SEGMENTS = ("public", "rider", "driver", "ops")


def canonical_path(path: str) -> str:
    base = settings.API_V1_PREFIX + "/"
    if path.startswith(base):
        rest = path[len(base) :]
        head, _, tail = rest.partition("/")
        if head in _AUDIENCE_SEGMENTS and tail:
            return base + tail
    return path


def is_telemetry(path: str) -> bool:
    path = canonical_path(path)
    return path == "/api/v1/drivers/me/location" or (
        path.startswith("/api/v1/trips/") and path.endswith("/gps-ping")
    )


def _resolve_rule(path: str, method: str = "GET") -> tuple[str, int, int]:
    path = canonical_path(path).rstrip("/")
    if method == "POST" and is_telemetry(path):
        return TELEMETRY_RULE
    if method == "POST" and path == TRIP_CREATE_RULE[0]:
        return TRIP_CREATE_RULE
    for prefix, limit, window in STRICT_RULES:
        if path.startswith(prefix):
            return prefix, limit, window
    return "default", settings.RATE_LIMIT_PER_MINUTE, 60


def signed_in(request: Request) -> bool:
    return _identity(request).startswith("u:")


def _identity(request: Request) -> str:
    client_ip = request.client.host if request.client else "unknown"
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        try:
            from app.core.security import decode_token

            sub = decode_token(auth[7:].strip()).get("sub")
            if sub:
                return f"u:{sub}"
        except Exception:
            pass
    return f"ip:{client_ip}"


class RateLimitMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or scope["path"] in EXEMPT_PATHS
            or scope["path"].startswith("/static/")
        ):
            return await self.app(scope, receive, send)

        bucket, limit, window = _resolve_rule(scope["path"], scope["method"])
        key = RATE_LIMIT_KEY.format(scope=f"{bucket}:{_identity(Request(scope))}")

        now = time.time()
        try:
            pipe = get_redis().pipeline(transaction=False)
            pipe.zremrangebyscore(key, 0, now - window)
            pipe.zadd(key, {f"{now}:{uuid.uuid4().hex[:8]}": now})
            pipe.zcard(key)
            pipe.expire(key, window + 10)
            count = (await pipe.execute())[2]
        except Exception:
            return await self.app(scope, receive, send)

        if count > limit:
            refusal = JSONResponse(
                status_code=429,
                headers={"Retry-After": str(window)},
                content={
                    "error": {
                        "code": "rate_limited",
                        "message": "Quá nhiều request, thử lại sau",
                        "details": {"limit": limit, "window_seconds": window},
                    }
                },
            )
            return await refusal(scope, receive, send)

        async def stamp(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-RateLimit-Limit"] = str(limit)
                headers["X-RateLimit-Remaining"] = str(max(limit - count, 0))
            await send(message)

        await self.app(scope, receive, stamp)
