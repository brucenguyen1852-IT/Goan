"""Rate limiting bằng cửa sổ trượt trên Redis (SPEC 12 — hardening).

Vì sao cửa sổ trượt: cửa sổ cố định theo phút cho phép gửi gấp đôi hạn mức quanh ranh giới phút
(cuối phút N và đầu phút N+1). Với endpoint gửi OTP thì đó là kẽ hở thật — mỗi tin nhắn là tiền.

Cài đặt: sorted set theo scope, score = timestamp. Mỗi request xoá phần tử cũ hơn cửa sổ rồi đếm.
Toàn bộ chạy trong một pipeline để không phải round-trip nhiều lần.
"""

from __future__ import annotations

import time
import uuid

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from app.config import settings
from app.redis_client import RATE_LIMIT_KEY, get_redis

EXEMPT_PATHS = {"/health", "/ready", "/docs", "/openapi.json", "/redoc", "/docs/oauth2-redirect"}

# Hạn mức riêng cho các endpoint tốn tiền hoặc dễ bị lạm dụng.
# (tiền tố đường dẫn, số request, cửa sổ tính bằng giây)
# Lưu ý về hạn mức theo IP: nhà mạng di động Việt Nam dùng NAT quy mô lớn, hàng nghìn
# thuê bao chia sẻ vài IP công cộng; một toà văn phòng cũng chỉ có một IP. Hạn mức IP vì
# vậy chỉ để chặn quét hàng loạt, phải đủ rộng để không chặn nhầm người dùng thật.
# Hạn mức chặt gắn với chi phí thật nằm ở tầng nghiệp vụ, tính theo SỐ ĐIỆN THOẠI
# (app/domains/auth/service.py::consume_otp_quota).
STRICT_RULES: tuple[tuple[str, int, int], ...] = (
    ("/api/v1/auth/request-otp", 60, 300),  # chặn quét hàng loạt từ một IP
    ("/api/v1/auth/email/request", 60, 300),
    ("/api/v1/auth/email/verify", 60, 300),
    ("/api/v1/auth/verify-otp", 60, 300),  # dò mã OTP còn bị chặn bởi OTP_MAX_ATTEMPTS
)
# Chỉ áp cho lệnh TẠO chuyến (POST đúng đường dẫn), không áp cho GPS ping hay theo dõi chuyến —
# app gọi các đường đó vài giây một lần.
TRIP_CREATE_RULE: tuple[str, int, int] = ("/api/v1/trips", 20, 60)


_AUDIENCE_SEGMENTS = ("public", "rider", "driver", "ops")


def canonical_path(path: str) -> str:
    """`/api/v1/public/auth/verify-otp` -> `/api/v1/auth/verify-otp`.

    API theo đối tượng (rider/driver/ops/public) là bản sao của API cũ. Không quy về một dạng
    thì hạn mức chặt cho OTP và đặt chuyến chỉ áp lên đường dẫn cũ — kẻ dò OTP chỉ cần gọi
    đường dẫn mới là thoát hạn mức.
    """
    base = settings.API_V1_PREFIX + "/"
    if path.startswith(base):
        rest = path[len(base) :]
        head, _, tail = rest.partition("/")
        if head in _AUDIENCE_SEGMENTS and tail:
            return base + tail
    return path


def _resolve_rule(path: str, method: str = "GET") -> tuple[str, int, int]:
    path = canonical_path(path).rstrip("/")
    if method == "POST" and path == TRIP_CREATE_RULE[0]:
        return TRIP_CREATE_RULE
    for prefix, limit, window in STRICT_RULES:
        if path.startswith(prefix):
            return prefix, limit, window
    return "default", settings.RATE_LIMIT_PER_MINUTE, 60


def _identity(request: Request) -> str:
    """Ai đang gọi: người dùng (theo token đã KÝ HỢP LỆ) hoặc địa chỉ IP.

    Trước đây lấy 16 ký tự cuối của header Authorization làm danh tính — gửi một chuỗi ngẫu
    nhiên khác mỗi lần là có xô hạn mức mới, tức không bị giới hạn. Token không hợp lệ thì
    tính theo IP.
    """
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


class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.scope["type"] != "http" or request.url.path in EXEMPT_PATHS:
            return await call_next(request)

        bucket, limit, window = _resolve_rule(request.url.path, request.method)
        identity = _identity(request)
        key = RATE_LIMIT_KEY.format(scope=f"{bucket}:{identity}")

        now = time.time()
        try:
            redis = get_redis()
            pipe = redis.pipeline()
            pipe.zremrangebyscore(key, 0, now - window)
            pipe.zadd(key, {f"{now}:{uuid.uuid4().hex[:8]}": now})
            pipe.zcard(key)
            pipe.expire(key, window + 10)
            count = (await pipe.execute())[2]
        except Exception:
            # Redis lỗi thì không chặn request nghiệp vụ — ưu tiên phục vụ khách.
            return await call_next(request)

        if count > limit:
            return JSONResponse(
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

        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(limit)
        response.headers["X-RateLimit-Remaining"] = str(max(limit - count, 0))
        return response
