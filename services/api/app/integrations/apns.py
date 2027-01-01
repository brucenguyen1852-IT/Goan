import asyncio
import base64
import logging
import time
from typing import Any, Literal

import httpx
from jose import jwt

from app.config import settings

logger = logging.getLogger("goan.apns")

TOKEN_SECONDS = 3000
Outcome = Literal["shown", "gone", "failed"]
_signed: tuple[float, str] = (0.0, "")


def enabled() -> bool:
    return bool(settings.APNS_KEY_B64 and settings.APNS_KEY_ID and settings.APNS_TEAM_ID)


def _bearer() -> str:
    global _signed
    now = time.time()
    if now - _signed[0] > TOKEN_SECONDS:
        key = base64.b64decode(settings.APNS_KEY_B64).decode()
        claims = {"iss": settings.APNS_TEAM_ID, "iat": int(now)}
        _signed = (
            now,
            jwt.encode(claims, key, algorithm="ES256", headers={"kid": settings.APNS_KEY_ID}),
        )
    return _signed[1]


def _body(rev: int, data: dict[str, str] | None) -> dict[str, Any]:
    aps: dict[str, Any] = {"timestamp": rev // 1000}
    if data is None:
        return {"aps": aps | {"event": "end", "dismissal-date": rev // 1000}}
    keep = int(data.get("stale_s") or data["keep_s"])
    return {
        "aps": aps
        | {"event": "update", "stale-date": rev // 1000 + keep, "content-state": {"card": data}}
    }


async def update(token: str, rev: int, data: dict[str, str] | None) -> Outcome:
    try:
        headers = {
            "authorization": f"bearer {_bearer()}",
            "apns-topic": f"{settings.APNS_BUNDLE_ID}.push-type.liveactivity",
            "apns-push-type": "liveactivity",
            "apns-priority": "10",
        }
        async with (
            asyncio.timeout(settings.LIVE_CARD_SEND_SECONDS),
            httpx.AsyncClient(http2=True) as client,
        ):
            r = await client.post(
                f"{settings.APNS_HOST}/3/device/{token}", json=_body(rev, data), headers=headers
            )
    except Exception as exc:
        logger.warning("apns_failed kind=%s", type(exc).__name__)
        return "failed"
    if r.status_code == 200:
        return "shown"
    logger.warning("apns_refused status=%s body=%s", r.status_code, r.text[:200])
    return "gone" if r.status_code == 410 else "failed"
