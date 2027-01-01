from __future__ import annotations

import json
import logging
import time
import uuid

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.types import Receive, Scope, Send

from app.config import settings
from app.core.logging import hide_path
from app.core.middleware import is_telemetry
from app.core.security import decode_token
from app.database import SessionFactory
from app.domains.audit import service as audit_service

STAFF_ROLE = "staff"

logger = logging.getLogger("goan.audit")

AUDITED_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
SKIP_PATHS = frozenset(
    {
        "/api/v1/auth/request-otp",
        "/api/v1/public/site/partner-lead",
        "/api/v1/geo/say",
        "/api/v1/rider/geo/say",
    }
)
MAX_BODY_BYTES = 32_000


def _reason_from_body(body: dict | None) -> str | None:
    reason = (body or {}).get("reason")
    if not isinstance(reason, str):
        return None
    return audit_service.storable(reason).strip()[:2000] or None


class AuditMiddleware(BaseHTTPMiddleware):
    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            not settings.AUDIT_ENABLED
            or scope["type"] != "http"
            or scope["method"] not in AUDITED_METHODS
            or scope["path"].rstrip("/") in SKIP_PATHS
        ):
            await self.app(scope, receive, send)
        else:
            await super().__call__(scope, receive, send)

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        raw_body = await request.body()

        async def replay_receive() -> dict:
            return {"type": "http.request", "body": raw_body, "more_body": False}

        request._receive = replay_receive

        started = time.perf_counter()
        response = await call_next(request)
        duration_ms = int((time.perf_counter() - started) * 1000)
        if response.status_code < 400 and is_telemetry(request.url.path):
            return response

        try:
            await self._write(request, response, raw_body, duration_ms)
        except Exception:
            logger.warning("Không ghi được audit log kèm nội dung, ghi lại bản rút gọn")
            try:
                await self._write(request, response, b"", duration_ms)
            except Exception:
                logger.warning("Không ghi được audit log", exc_info=True)
        return response

    async def _write(
        self, request: Request, response: Response, raw_body: bytes, duration_ms: int
    ) -> None:
        actor_id: uuid.UUID | None = None
        actor_staff_id: uuid.UUID | None = None
        actor_role: str | None = None
        auth = request.headers.get("authorization", "")
        if auth.lower().startswith("bearer "):
            try:
                payload = decode_token(auth[7:])
                actor_role = payload.get("role")
                if actor_role == STAFF_ROLE:
                    actor_staff_id = uuid.UUID(payload["sub"])
                else:
                    actor_id = uuid.UUID(payload["sub"])
            except Exception:
                pass
        if actor_staff_id is None and hasattr(request.state, "login_staff_id"):
            actor_staff_id = request.state.login_staff_id
            actor_role = STAFF_ROLE

        body: dict | None = None
        if raw_body and len(raw_body) <= MAX_BODY_BYTES:
            try:
                parsed = json.loads(raw_body)
                body = parsed if isinstance(parsed, dict) else {"_value": parsed}
            except ValueError:
                body = {"_non_json": True, "_bytes": len(raw_body)}

        async with SessionFactory() as session:
            await audit_service.record(
                session,
                action=f"{request.method} {hide_path(request.url.path)}",
                method=request.method,
                path=hide_path(request.url.path),
                status_code=response.status_code,
                actor_id=actor_id,
                actor_staff_id=actor_staff_id,
                actor_role=actor_role,
                ip_address=request.client.host if request.client else None,
                user_agent=request.headers.get("user-agent"),
                request_id=getattr(request.state, "request_id", None),
                payload=body,
                reason=request.headers.get("X-Audit-Reason") or _reason_from_body(body),
                duration_ms=duration_ms,
            )
            await session.commit()
