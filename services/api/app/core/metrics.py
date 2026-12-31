from __future__ import annotations

import time

from fastapi import Request
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import settings

UNMATCHED = "unmatched"

EXCLUDED_PATHS = frozenset({"/metrics"})

REQUESTS = Counter(
    "goan_http_requests_total",
    "Tổng số request HTTP đã xử lý",
    labelnames=("method", "path", "status"),
)

LATENCY = Histogram(
    "goan_http_request_duration_seconds",
    "Thời gian xử lý request HTTP",
    labelnames=("method", "path"),
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)

IN_PROGRESS = Gauge(
    "goan_http_requests_in_progress",
    "Số request đang xử lý dở",
    labelnames=("method",),
)

APP_INFO = Gauge(
    "goan_app_info",
    "Thông tin bản dựng đang chạy (giá trị luôn bằng 1, thông tin nằm ở nhãn)",
    labelnames=("app", "env", "release"),
)


def route_label(request: Request) -> str:
    route = request.scope.get("route")
    path = getattr(route, "path", None)
    return path if isinstance(path, str) and path else UNMATCHED


class MetricsMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] in EXCLUDED_PATHS:
            return await self.app(scope, receive, send)

        method = scope["method"]
        started = time.perf_counter()
        status, took = "500", None
        IN_PROGRESS.labels(method=method).inc()

        async def watch(message: Message) -> None:
            nonlocal status, took
            if message["type"] == "http.response.start":
                status, took = str(message["status"]), time.perf_counter() - started
            await send(message)

        try:
            await self.app(scope, receive, watch)
        finally:
            IN_PROGRESS.labels(method=method).dec()
            path = route_label(Request(scope))
            REQUESTS.labels(method=method, path=path, status=status).inc()
            LATENCY.labels(method=method, path=path).observe(
                time.perf_counter() - started if took is None else took
            )


def render() -> tuple[bytes, str]:
    APP_INFO.labels(app=settings.APP_NAME, env=settings.ENV, release=settings.RELEASE or "dev").set(
        1
    )
    return generate_latest(), CONTENT_TYPE_LATEST
