from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import uuid
from typing import cast

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import StreamingResponse
from starlette.types import Receive, Scope, Send

from app.config import settings
from app.core.middleware import canonical_path
from app.core.security import decode_token
from app.redis_client import get_redis

logger = logging.getLogger("goan.idempotency")

IDEMPOTENCY_HEADER = "Idempotency-Key"
REPLAY_HEADER = "Idempotent-Replay"

PROTECTED_SUFFIXES: tuple[str, ...] = (
    "/complete",
    "/cancel",
    "/withdraw",
    "/request-refund",
    "/accept",
    "/appeal",
    "/transfer",
    "/settle",
    "/pay",
    "/paid",
    "/prepaid",
    "/refund",
    "/commission-paid",
    "/close",
    "/approve",
    "/entry",
    "/build",
    "/send",
    "/fix",
    "/from-commission",
)
PROTECTED_EXACT: tuple[str, ...] = (
    "/api/v1/trips",
    "/api/v1/support/tickets",
    "/api/v1/ops/support/tickets",
    "/api/v1/membership/orders",
    "/api/v1/parties",
    "/api/v1/parties/request",
    "/api/v1/drivers/me/qr-points",
    "/api/v1/company/entries",
    "/api/v1/company/transfers",
    "/api/v1/company/bills",
    "/api/v1/company/requests",
    "/api/v1/company/invoices",
    "/api/v1/company/marketing/posts",
    "/api/v1/company/marketing/posts/starter",
    "/api/v1/company/marketing/campaigns",
)
MAX_CACHED_BODY = 64_000


def is_protected(method: str, path: str) -> bool:
    if method != "POST":
        return False
    if canonical_path(path).rstrip("/") in PROTECTED_EXACT:
        return True
    return path.endswith(PROTECTED_SUFFIXES)


def _actor_from_request(request: Request) -> str:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        try:
            return str(decode_token(auth[7:])["sub"])
        except Exception:
            return "anon"
    return "anon"


def build_key(actor: str, method: str, path: str, raw_key: str) -> str:
    digest = hashlib.sha256(f"{actor}|{method}|{path}|{raw_key}".encode()).hexdigest()[:40]
    return f"idem:{digest}"


class IdempotencyMiddleware(BaseHTTPMiddleware):
    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and is_protected(scope["method"], scope["path"]):
            await super().__call__(scope, receive, send)
        else:
            await self.app(scope, receive, send)

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        path = request.url.path
        raw_key = request.headers.get(IDEMPOTENCY_HEADER, "").strip()
        if not raw_key:
            if settings.IDEMPOTENCY_REQUIRED:
                return JSONResponse(
                    status_code=400,
                    content={
                        "error": {
                            "code": "idempotency_key_required",
                            "message": f"Thiếu header {IDEMPOTENCY_HEADER} cho thao tác này",
                        }
                    },
                )
            return await call_next(request)

        key = build_key(_actor_from_request(request), request.method, path, raw_key[:128])
        lock_key, mine = key + ":lock", uuid.uuid4().hex

        try:
            redis = get_redis()
            acquired = await redis.set(lock_key, mine, nx=True, ex=180)
            cached = await redis.get(key)
            if acquired and cached is not None:
                with contextlib.suppress(RedisError):
                    await redis.delete(lock_key)
        except Exception:
            logger.warning("Redis không sẵn sàng, bỏ qua idempotency", exc_info=True)
            return await call_next(request)

        if cached is not None:
            stored = json.loads(cached)
            return JSONResponse(
                status_code=stored["status"],
                content=stored["body"],
                headers={REPLAY_HEADER: "true"},
            )

        if not acquired:
            return JSONResponse(
                status_code=409,
                content={
                    "error": {
                        "code": "idempotency_in_progress",
                        "message": "Yêu cầu tương tự đang được xử lý, vui lòng chờ",
                    }
                },
            )

        try:
            response = await call_next(request)
            chunks: list[bytes] = []
            async for chunk in cast(StreamingResponse, response).body_iterator:
                chunks.append(chunk if isinstance(chunk, bytes) else str(chunk).encode())
            body = b"".join(chunks)
            if 200 <= response.status_code < 300 and len(body) <= MAX_CACHED_BODY:
                with contextlib.suppress(ValueError, TypeError, RedisError):
                    await redis.set(
                        key,
                        json.dumps({"status": response.status_code, "body": json.loads(body)}),
                        ex=settings.IDEMPOTENCY_TTL_SECONDS,
                    )
            return Response(
                content=body,
                status_code=response.status_code,
                headers=dict(response.headers),
                media_type=response.media_type,
            )
        finally:
            with contextlib.suppress(RedisError):
                if await redis.get(lock_key) == mine:
                    await redis.delete(lock_key)
