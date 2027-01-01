from __future__ import annotations

import logging
import math
import re
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.audit.models import AuditLog

logger = logging.getLogger("goan.audit")

SENSITIVE_FIELDS = frozenset(
    {
        "password",
        "current_password",
        "new_password",
        "totp_code",
        "device_token",
        "otp",
        "phone_otp",
        "ticket",
        "access_token",
        "refresh_token",
        "handoff_code",
        "token",
        "qr_token",
        "national_id",
        "national_id_number",
        "cccd",
        "license_number",
        "license_name",
        "license_birth",
        "date_of_birth",
        "national_id_issued_on",
        "gender",
        "address",
        "authorization",
        "secret",
        "card_number",
        "cvv",
        "pin",
        "idempotency_key",
        "key_spot",
        "account_no",
        "buyer_tax_code",
        "buyer_address",
        "buyer_email",
        "buyer_phone",
        "sdp",
    }
)
PARTY_FIELDS = SENSITIVE_FIELDS | {
    "event_name",
    "name",
    "company",
    "company_name",
    "tax_code",
    "contact",
    "phone",
    "email",
}
REDACTED = "***"
MAX_PAYLOAD_BYTES = 8_000

_RESOURCE_RE = re.compile(r"/api/v1/(?P<type>[a-z-]+)/(?P<id>[0-9a-fA-F-]{8,36})(?:/|$)")
_SINGULAR = {
    "trips": "trip",
    "drivers": "driver",
    "users": "user",
    "partners": "partner",
    "payments": "payment",
}


def storable(text: str) -> str:
    return text.replace("\x00", "").encode("utf-8", "replace").decode("utf-8")


def redact(value: Any, _depth: int = 0, hide: frozenset[str] = SENSITIVE_FIELDS) -> Any:
    if _depth > 6:
        return REDACTED
    if isinstance(value, dict):
        return {
            key: (REDACTED if key.lower() in hide else redact(v, _depth + 1, hide))
            for key, v in ((storable(k), v) for k, v in value.items())
        }
    if isinstance(value, list):
        return [redact(v, _depth + 1, hide) for v in value[:50]]
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, str):
        value = storable(value)
        return value[:500] + "…" if len(value) > 500 else value
    return value


def resolve_resource(path: str) -> tuple[str | None, str | None]:
    m = _RESOURCE_RE.search(path)
    if not m:
        return None, None
    raw = m.group("type")
    return _SINGULAR.get(raw, raw.rstrip("s")), m.group("id")


async def record(
    db: AsyncSession,
    *,
    action: str,
    method: str,
    path: str,
    status_code: int,
    actor_id: uuid.UUID | None = None,
    actor_staff_id: uuid.UUID | None = None,
    actor_role: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
    request_id: str | None = None,
    payload: dict | None = None,
    reason: str | None = None,
    duration_ms: int | None = None,
) -> AuditLog:
    resource_type, resource_id = resolve_resource(path)
    hide = PARTY_FIELDS if "/parties" in path else SENSITIVE_FIELDS
    safe_payload = redact(payload, hide=hide) if payload is not None else None
    if safe_payload is not None and len(str(safe_payload)) > MAX_PAYLOAD_BYTES:
        safe_payload = {"_truncated": True, "_size": len(str(safe_payload))}

    entry = AuditLog(
        actor_id=actor_id,
        actor_staff_id=actor_staff_id,
        actor_role=actor_role,
        action=storable(action)[:128],
        method=method,
        path=storable(path)[:512],
        status_code=status_code,
        resource_type=resource_type,
        resource_id=resource_id,
        ip_address=(ip_address or "")[:64] or None,
        user_agent=(user_agent or "")[:512] or None,
        request_id=request_id,
        payload=safe_payload,
        reason=reason,
        duration_ms=duration_ms,
    )
    db.add(entry)
    await db.flush()
    return entry
