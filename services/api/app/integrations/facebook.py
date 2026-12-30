from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import httpx

from app.config import settings

logger = logging.getLogger("goan.facebook")

TOKEN_DEAD = 190
TRANSIENT = frozenset({1, 2})


class FacebookError(Exception):
    def __init__(self, reason: str, *, unsure: bool = False, expired: bool = False) -> None:
        super().__init__(reason)
        self.unsure = unsure
        self.expired = expired


@dataclass
class Page:
    id: str
    name: str
    token: str


async def _call(method: str, path: str, token: str = "", **kwargs: Any) -> dict[str, Any]:
    if token:
        kwargs["headers"] = {"Authorization": f"Bearer {token}"}
    url = f"{settings.FACEBOOK_GRAPH_URL.rstrip('/')}/{path}"
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(20, connect=5)) as client:
            resp = await client.request(method, url, **kwargs)
    except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
        raise FacebookError("Máy chủ chưa nối được tới Facebook, bài chưa đăng") from exc
    except httpx.HTTPError as exc:
        raise FacebookError("Mất kết nối giữa chừng", unsure=True) from exc
    try:
        body = resp.json()
    except ValueError as exc:
        raise FacebookError("Facebook trả lời không đọc được", unsure=True) from exc
    error = body.get("error") if isinstance(body, dict) else None
    if resp.is_success and isinstance(body, dict) and not error:
        return body
    error = error if isinstance(error, dict) else {}
    code = error.get("code")
    logger.warning("facebook_failed status=%s code=%s", resp.status_code, code)
    if code == TOKEN_DEAD:
        raise FacebookError("Khoá Facebook hết hiệu lực, cần nối lại trang", expired=True)
    raise FacebookError(
        f"Facebook không nhận (mã {code or resp.status_code}). {error.get('message') or ''}"[
            :290
        ].strip(),
        unsure=not resp.is_client_error
        or resp.status_code == 408
        or code is None
        or code in TRANSIENT
        or bool(error.get("is_transient")),
    )


async def pages(app_id: str, app_secret: str, user_token: str) -> list[Page]:
    long_lived = await _call(
        "GET",
        "oauth/access_token",
        params={
            "grant_type": "fb_exchange_token",
            "client_id": app_id,
            "client_secret": app_secret,
            "fb_exchange_token": user_token,
        },
    )
    found = await _call(
        "GET",
        "me/accounts",
        str(long_lived.get("access_token") or ""),
        params={"fields": "id,name,access_token", "limit": 100},
    )
    return [
        Page(id=str(p["id"]), name=str(p.get("name") or p["id"]), token=str(p["access_token"]))
        for p in found.get("data", [])
        if p.get("access_token")
    ]


async def publish(page_id: str, token: str, *, text: str, link: str, photo: bytes | None) -> str:
    if photo is not None:
        body = await _call(
            "POST",
            f"{page_id}/photos",
            token,
            data={"caption": text},
            files={"source": ("anh.png" if photo[:4] == b"\x89PNG" else "anh.jpg", photo)},
        )
    else:
        body = await _call("POST", f"{page_id}/feed", token, data={"message": text, "link": link})
    post_id = body.get("post_id") or body.get("id")
    if not post_id:
        raise FacebookError("Facebook không trả mã bài", unsure=True)
    return str(post_id)


async def _metric(post_id: str, token: str, name: str) -> int | None:
    try:
        body = await _call("GET", f"{post_id}/insights", token, params={"metric": name})
        return int(body["data"][0]["values"][0]["value"])
    except (FacebookError, KeyError, IndexError, TypeError, ValueError):
        return None


async def stats(post_id: str, token: str) -> tuple[int | None, int | None]:
    return (
        await _metric(post_id, token, "post_media_view"),
        await _metric(post_id, token, "post_reactions_like_total"),
    )
