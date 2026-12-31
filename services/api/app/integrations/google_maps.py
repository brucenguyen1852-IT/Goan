import json
import logging
import re
import time
from collections.abc import Awaitable
from contextvars import ContextVar
from datetime import datetime
from decimal import Decimal
from html import unescape
from typing import Any, Literal, NamedTuple, TypeVar, cast
from zoneinfo import ZoneInfo

import httpx
from redis.exceptions import RedisError

from app.config import settings
from app.core import alerts
from app.core.geo import haversine_m
from app.redis_client import get_redis

logger = logging.getLogger("goan.maps")

T = TypeVar("T")
Kind = Literal["suggest", "place", "reverse", "quote", "route", "photo"]
Level = Literal["exact", "near", "street"]

BASE = "https://maps.googleapis.com/maps/api"
RADIUS_M = 40_000
ROUTE_KEEP_SECONDS = 600
ROUTE_MAX_POINTS = 300
PHOTO_RETRY_SECONDS = 300
PHOTO_WIDTH = 640
TIMEOUT = httpx.Timeout(4.0, connect=1.5)
NET_FAILS = 3
NET_WINDOW_SECONDS = 600
NET_FAILS_KEY = "google:net:fails"
REVERSE_EXACT_M = 8
REVERSE_M = 40
ALLEY = re.compile(r"^\s*(?:k(?=\d)|(?:kiệt|kiet|hẻm|hem|ngõ|ngo|ngách)\s+(?=\d))", re.IGNORECASE)
guest: ContextVar[bool] = ContextVar("google_guest", default=False)
AREAS = {"route", "political", "locality", "sublocality", "neighborhood", "intersection"}


class GoogleError(Exception):
    pass


class Hint(NamedTuple):
    name: str
    address: str
    place_id: str
    level: Level
    distance_m: int | None


class Place(NamedTuple):
    name: str
    lat: float
    lng: float
    level: Level


class Address(NamedTuple):
    name: str
    address: str
    lat: float
    lng: float
    level: Level


class Photo(NamedTuple):
    url: str
    credit: str


class Way(NamedTuple):
    distance_km: Decimal
    duration_minutes: int
    polyline: str


def enabled() -> bool:
    return settings.MAPS_PROVIDER == "google" and bool(settings.GOOGLE_MAPS_KEY)


def web_enabled() -> bool:
    return enabled() and bool(settings.GOOGLE_MAPS_WEB_KEY)


def _counter(kind: Kind, web: bool) -> str:
    return (
        f"google:{'web:' if web else ''}{kind}:{datetime.now(ZoneInfo(settings.LOCAL_TZ)):%Y%m%d}"
    )


def _cap(kind: Kind, web: bool) -> int:
    cap = settings.GOOGLE_DAILY_CAPS.get(kind, 0)
    return cap // 4 if web else cap


async def _spend(kind: Kind, web: bool) -> bool:
    redis = get_redis()
    key = _counter(kind, web)
    used = await redis.incr(key)
    if used == 1:
        await redis.expire(key, 172_800)
    if used == _cap(kind, web) + 1:
        logger.warning("google_cap_reached kind=%s web=%s", kind, web)
    return used <= _cap(kind, web)


async def _left(kind: Kind, web: bool) -> bool:
    return int(await get_redis().get(_counter(kind, web)) or 0) < _cap(kind, web)


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=TIMEOUT, transport=httpx.AsyncHTTPTransport(retries=1))


async def _ask(path: str, **params: str) -> dict[str, Any]:
    async with _client() as client:
        r = await client.get(
            f"{BASE}/{path}/json",
            params={**params, "language": "vi", "key": settings.GOOGLE_MAPS_KEY},
        )
    if r.status_code != 200:
        raise GoogleError(f"http_{r.status_code}")
    body: dict[str, Any] = r.json()
    if body.get("status") not in ("OK", "ZERO_RESULTS", "NOT_FOUND") and not (
        path == "place/details" and body.get("status") == "INVALID_REQUEST"
    ):
        raise GoogleError(str(body.get("status"))[:40])
    return body


async def _worth_a_mail(exc: Exception) -> bool:
    if not isinstance(exc, httpx.TransportError):
        return True
    now = time.time()
    try:
        async with get_redis().pipeline() as pipe:
            pipe.lpush(NET_FAILS_KEY, now)
            pipe.ltrim(NET_FAILS_KEY, 0, NET_FAILS - 1)
            pipe.expire(NET_FAILS_KEY, NET_WINDOW_SECONDS)
            pipe.lindex(NET_FAILS_KEY, NET_FAILS - 1)
            oldest = (await pipe.execute())[-1]
    except RedisError:
        return True
    return oldest is not None and now - float(oldest) <= NET_WINDOW_SECONDS


async def _safe(work: Awaitable[T], where: str) -> T | None:
    try:
        return await work
    except Exception as exc:
        reason = str(exc) if isinstance(exc, GoogleError) else type(exc).__name__
        logger.warning("google_failed where=%s reason=%s", where, reason)
        if await _worth_a_mail(exc):
            alerts.report(exc, f"Google Maps, {where}: không trả lời, đang dùng nguồn dự phòng")
        return None


def _short(address: str) -> str:
    parts = [re.sub(r"\s+\d{5,6}$", "", p.strip()) for p in address.split(",")]
    return ", ".join(p for p in parts if p and p != "Việt Nam")


async def suggest(
    q: str, lat: float, lng: float, session: str, web: bool = False
) -> list[Hint] | None:
    async def work() -> list[Hint] | None:
        if not await _left("place", web) or not await _spend("suggest", web):
            return None
        spot = f"{lat:.5f},{lng:.5f}"
        text = ALLEY.sub("", q)
        alley = text != q
        number = text.split()[0].lower() if alley else ""
        body = await _ask(
            "place/autocomplete",
            input=text,
            components="country:vn",
            location=spot,
            origin=spot,
            radius=str(RADIUS_M),
            strictbounds="true",
            sessiontoken=session,
        )
        found: list[Hint] = []
        for p in body.get("predictions", []):
            label = p.get("structured_formatting", {})
            name, types = label.get("main_text", ""), set(p.get("types", []))
            level: Level = "exact"
            if "establishment" not in types and types & AREAS:
                level = "street"
            elif alley and name.lower().split(" ")[0] == number:
                name, level = f"K{name}", "near"
            elif alley and "establishment" not in types:
                continue
            address = _short(label.get("secondary_text", ""))
            found.append(Hint(name, address, p["place_id"], level, p.get("distance_meters")))
        first = {h.name: i for i, h in reversed(list(enumerate(found)))}
        return sorted(found, key=lambda h: (first[h.name], h.distance_m or 10**9))

    return await _safe(work(), "tìm địa chỉ")


async def place(place_id: str, session: str, name: str, web: bool = False) -> Place | None:
    async def work() -> Place | None:
        if not await _spend("place", web):
            return None
        body = await _ask(
            "place/details",
            place_id=place_id,
            sessiontoken=session,
            fields="name,type,address_component,geometry/location",
        )
        found = body.get("result")
        if not found:
            return None
        at, types = found["geometry"]["location"], set(found.get("types", []))
        level: Level = "exact"
        title = name
        if "establishment" in types:
            title = found.get("name") or name
        elif types & AREAS:
            level = "street"
        else:
            numbers = [
                c["long_name"].lower()
                for c in found.get("address_components", [])
                if "street_number" in c["types"]
            ]
            if name.lower().split(" ")[0] not in numbers:
                level = "near"
        return Place(title, at["lat"], at["lng"], level)

    return await _safe(work(), "lấy vị trí")


async def reverse(lat: float, lng: float) -> Address | None:
    async def work() -> Address | None:
        if not await _spend("reverse", False):
            return None
        body = await _ask("geocode", latlng=f"{lat:.6f},{lng:.6f}")
        best: tuple[float, Address] | None = None
        for r in body.get("results", []):
            head, _, rest = r["formatted_address"].partition(",")
            if "+" in head or not any(
                "street_number" in c["types"] for c in r["address_components"]
            ):
                continue
            at = r["geometry"]["location"]
            far = float(haversine_m(lat, lng, at["lat"], at["lng"]))
            if far <= REVERSE_M and (best is None or far < best[0]):
                level: Level = (
                    "exact"
                    if far <= REVERSE_EXACT_M and r["geometry"].get("location_type") == "ROOFTOP"
                    else "near"
                )
                best = (far, Address(head.strip(), _short(rest), at["lat"], at["lng"], level))
        return best[1] if best else None

    return await _safe(work(), "đọc địa chỉ")


async def _fetch_photo(place_id: str, number: int) -> Photo | None:
    body = await _ask("place/details", place_id=place_id, fields="photos")
    photos = body.get("result", {}).get("photos", [])
    if not photos:
        return None
    chosen = photos[min(number, len(photos)) - 1]
    async with _client() as client:
        r = await client.get(
            f"{BASE}/place/photo",
            params={
                "maxwidth": str(PHOTO_WIDTH),
                "photo_reference": chosen["photo_reference"],
                "key": settings.GOOGLE_MAPS_KEY,
            },
            follow_redirects=False,
        )
    url = r.headers.get("location", "")
    if r.status_code != 302 or not url.startswith("https://"):
        raise GoogleError(f"photo_http_{r.status_code}")
    credit = unescape(re.sub(r"<[^>]+>", "", " ".join(chosen.get("html_attributions", []))))
    return Photo(url, credit.strip() or "Google")


async def photo(place_id: str, number: int) -> Photo | None:
    async def work() -> Photo | None:
        redis = get_redis()
        failed = f"google:photo:none:{place_id}"
        if await redis.exists(failed) or not await _spend("photo", False):
            return None
        found = None
        try:
            found = await _fetch_photo(place_id, number)
        finally:
            if found is None:
                await redis.set(failed, "1", ex=PHOTO_RETRY_SECONDS)
        return found

    return await _safe(work(), "lấy ảnh quán")


def decode(line: str) -> list[tuple[float, float]]:
    points: list[tuple[float, float]] = []
    at, i = [0, 0], 0
    while i < len(line):
        for axis in (0, 1):
            shift = value = 0
            while True:
                b = ord(line[i]) - 63
                i += 1
                value |= (b & 31) << shift
                shift += 5
                if b < 32:
                    break
            at[axis] += ~(value >> 1) if value & 1 else value >> 1
        points.append((at[0] / 1e5, at[1] / 1e5))
    return points


def thin(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    kept = points[:: max(1, -(-len(points) // ROUTE_MAX_POINTS))]
    return kept if kept[-1] == points[-1] else [*kept, points[-1]]


def _way_key(a: tuple[float, float], b: tuple[float, float]) -> str:
    return f"google:way:{a[0]:.5f},{a[1]:.5f}:{b[0]:.5f},{b[1]:.5f}"


async def _keep(a: tuple[float, float], b: tuple[float, float], way: Way) -> None:
    body = json.dumps([str(way.distance_km), way.duration_minutes, way.polyline])
    await get_redis().set(_way_key(a, b), body, ex=ROUTE_KEEP_SECONDS)


async def keep_fallback(a: tuple[float, float], b: tuple[float, float], way: Way) -> None:
    await _safe(_keep(a, b, way), "giữ đường dự phòng")


async def route(
    a: tuple[float, float], b: tuple[float, float], kind: Literal["quote", "route"]
) -> Way | None:
    async def work() -> Way | None:
        start, end = (f"{p[0]:.5f},{p[1]:.5f}" for p in (a, b))
        if kept := await get_redis().get(_way_key(a, b)):
            km, minutes, line = json.loads(cast(str, kept))
            return Way(Decimal(km), minutes, line)
        if not await _spend(kind, kind == "quote" and guest.get()):
            return None
        body = await _ask("directions", origin=start, destination=end, mode="driving")
        if not body.get("routes"):
            return None
        best = body["routes"][0]
        leg = best["legs"][0]
        points = [p for s in leg["steps"] for p in decode(s["polyline"]["points"])] or [a, b]
        line = ";".join(f"{lat:.5f},{lng:.5f}" for lat, lng in thin(points))
        way = Way(
            (Decimal(leg["distance"]["value"]) / 1000).quantize(Decimal("0.01")),
            max(1, int(leg["duration"]["value"] / 60 + 0.5)),
            line,
        )
        await _keep(a, b, way)
        return way

    return await _safe(work(), "tính đường")
