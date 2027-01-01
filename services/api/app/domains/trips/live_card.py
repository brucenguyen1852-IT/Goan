import json
import logging
import math
import uuid
from collections.abc import Awaitable
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from functools import partial
from typing import Any, cast

from redis.exceptions import LockError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import TripStatus
from app.core.geo import haversine_m
from app.core.money import vnd
from app.core.timeutil import ensure_utc
from app.database import SessionFactory
from app.domains.notifications import service as notifications
from app.domains.notifications.constants import CardSupport
from app.domains.notifications.models import PushToken
from app.domains.places.models import SavedPlace
from app.domains.pricing.service import LOCAL_TZ
from app.domains.trips import errands, hourly
from app.domains.trips.models import Trip
from app.domains.users.models import DriverProfile
from app.integrations import apns
from app.integrations.maps import get_drawing_provider
from app.integrations.push import PushStyle
from app.redis_client import (
    TRIP_ACTIVITY_KEY,
    TRIP_CARD_KEY,
    TRIP_CARD_LOCK_KEY,
    TRIP_CARDS_DUE_KEY,
    get_redis,
)

logger = logging.getLogger("goan.card")

SETTLE_SECONDS = 1.0
OFF_ROUTE_M = 120
STATE_SECONDS = 12 * 3600
KEEP_ALIVE_SECONDS = 1800
CALM_TEXT = "Mở app để xem tài xế đang ở đâu"
NO_TOKEN = "-"
_waiting: set[str] = set()


def tag_of(trip_id: uuid.UUID | str) -> str:
    return f"trip-{trip_id}"


def _money(amount: Decimal) -> str:
    return f"{int(amount):,}đ".replace(",", ".")


def _now() -> float:
    return datetime.now(timezone.utc).timestamp()


def _wait_scene(stage: str, title: str, free: str, began: datetime, tariff: dict, now: float):
    waited = int((now - ensure_utc(began).timestamp()) // 60)
    billed = max(0, min(waited - tariff["free"], tariff["max"]))
    scene: dict[str, Any] = {"stage": stage, "title": title, "text": free, "progress": 100}
    if billed:
        fee = vnd(Decimal(tariff["fee"]) * billed)
        scene["text"] = f"Đã chờ {tariff['free'] + billed} phút, phí chờ {_money(fee)}"
        scene["calm"] = [title, "Đang tính phí chờ, mở app để xem"]
    if billed < tariff["max"]:
        minute = tariff["free"] + billed + 1
        scene["due"] = (ensure_utc(began) + timedelta(minutes=minute)).timestamp()
    scene["billed"] = billed
    return scene


def _span(minutes: int) -> str:
    hours, rest = divmod(minutes, 60)
    return " ".join(part for part, n in ((f"{hours} giờ", hours), (f"{rest} phút", rest)) if n)


def _hire_scene(trip: Trip, tariff: dict, began: datetime, now: float) -> dict[str, Any]:
    minutes = int(tariff["minutes"])
    ends = ensure_utc(began) + timedelta(minutes=minutes)
    left = ends.timestamp() - now
    fee = _money(Decimal(tariff["overtime_per_minute"]))
    if left <= 0:
        used = minutes + int(-left // 60) + 1
        over = hourly.overtime_minutes(trip, used)
        scene: dict[str, Any] = {
            "stage": "overtime",
            "title": f"Quá giờ {_span(over)}",
            "text": f"Phí thêm giờ {_money(hourly.overtime_fee(trip, used))}, {fee} mỗi phút",
            "calm": ["Đã quá giờ thuê", "Đang tính phí thêm giờ, mở app để xem"],
            "progress": 100,
            "billed": over,
        }
        if over < int(tariff["overtime_max_minutes"]):
            scene["due"] = (ends + timedelta(minutes=over)).timestamp()
        return scene
    until = ends.astimezone(LOCAL_TZ).strftime("%H:%M")
    whole = f"Hết gói {_span(minutes)} lúc {until}"
    ending = math.ceil(left / 60) <= settings.HOURLY_NOTICE_MINUTES
    step = 5 if ending else 15
    shown = math.ceil(left / 60 / step) * step
    due = (ends - timedelta(minutes=shown - step)).timestamp()
    return {
        "stage": "hire",
        "title": f"Còn khoảng {_span(shown)}",
        "text": f"Từ {until} tính thêm {fee} mỗi phút" if ending else whole,
        "calm": ["Đang thuê tài xế", whole],
        "progress": min(99, int(100 - left / 60 / minutes * 100)),
        "stale": int(due - now) + settings.LIVE_CARD_STALE_SECONDS,
        "due": due,
    }


async def _goes_home(db: AsyncSession, trip: Trip) -> bool:
    if trip.passenger_phone or trip.dropoff_lat is None or trip.dropoff_lng is None:
        return False
    homes = await db.scalars(
        select(SavedPlace).where(SavedPlace.user_id == trip.rider_id, SavedPlace.kind == "home")
    )
    return any(
        haversine_m(h.lat, h.lng, trip.dropoff_lat, trip.dropoff_lng)
        <= settings.LIVE_CARD_HOME_RADIUS_M
        for h in homes
    )


def _road(stage: str, moving: str, calm: str, text: str, goal: tuple) -> dict[str, Any]:
    return {
        "stage": stage,
        "title": moving,
        "text": text,
        "calm": [calm, CALM_TEXT],
        "goal": None if None in goal else list(goal),
    }


async def _scene(db: AsyncSession, trip: Trip, now: float) -> dict[str, Any] | None:
    if trip.driver_id is None:
        return None
    known = trip.service in ("ride", errands.ERRAND, hourly.HOURLY)
    if trip.queued:
        return {
            "stage": "queued",
            "title": "Tài xế đang hoàn tất chuyến trước",
            "text": "Xong là tới đón bạn ngay",
        }
    if trip.status in (TripStatus.MATCHED, TripStatus.DRIVER_ARRIVING):
        if trip.driver_arrived_at is None:
            return _road(
                "pickup",
                "Tài xế còn {m} phút",
                "Tài xế đang đến",
                "Tới điểm đón lúc {t}",
                (trip.pickup_lat, trip.pickup_lng),
            )
        title = "Tài xế đã tới điểm đón"
        if not known:
            return {
                "stage": "arrived",
                "title": title,
                "text": "Mở app để bắt đầu chuyến",
                "progress": 100,
            }
        if trip.errand_overnight:
            return {
                "stage": "arrived",
                "title": title,
                "text": f"Trả tài xế {_money(trip.amount_due)} rồi giao xe"
                if trip.amount_due
                else "Giao xe và chìa khoá là xong phần bạn",
                "progress": 100,
            }
        return _wait_scene(
            "arrived",
            title,
            f"Miễn phí chờ {settings.WAIT_FREE_MINUTES} phút đầu",
            trip.driver_arrived_at,
            {
                "free": settings.WAIT_FREE_MINUTES,
                "fee": settings.WAIT_FEE_PER_MINUTE,
                "max": settings.WAIT_MAX_BILLABLE_MINUTES,
            },
            now,
        )
    if trip.status not in (TripStatus.QR_VERIFIED, TripStatus.IN_PROGRESS):
        return None
    errand = trip.service == errands.ERRAND
    if trip.amount_due is not None:
        cash = settings.PAYMENT_MODE == "cash_to_driver"
        return {
            "stage": "settling",
            "progress": 100,
            "title": "Xe đã về với bạn"
            if errand
            else "Hết giờ thuê"
            if trip.hourly_tariff
            else "Đã về tới nơi"
            if known
            else "Tới nơi",
            "text": "Mở app để xem chi tiết"
            if not cash
            else f"Bạn trả tài xế {_money(trip.amount_due)}, tiền mặt hoặc chuyển khoản đều được"
            if trip.amount_due > 0
            else "Ưu đãi đã trả hết chuyến này",
            "amount": str(int(trip.amount_due)) if cash else None,
        }
    if trip.hourly_tariff and trip.started_at:
        return _hire_scene(trip, trip.hourly_tariff, trip.started_at, now)
    if not known or trip.service == hourly.HOURLY:
        return {
            "stage": "riding",
            "title": "Chuyến đang chạy",
            "text": "Mở app để xem chi tiết",
        }
    if errand and trip.errand_left_at is None:
        work = errands.ERRAND_NAMES.get(trip.errand_type or "", "làm việc")
        if trip.errand_arrived_at is None:
            return _road(
                "errand_out",
                f"Đang đưa xe đi {work}, còn {{m}} phút",
                f"Đang đưa xe đi {work}",
                "Tới nơi lúc {t}",
                (trip.stop_lat, trip.stop_lng),
            )
        tariff = trip.errand_tariff or errands.current_tariff()
        return _wait_scene(
            "errand_wait",
            f"Xe đang ở nơi {work}",
            "Sạc xong xe về chỗ đỗ"
            if trip.errand_overnight
            else f"Giá đã gồm {tariff['free_minutes']} phút chờ",
            trip.errand_arrived_at,
            {
                "free": int(tariff["free_minutes"]),
                "fee": tariff["fee_per_minute"],
                "max": int(tariff["max_minutes"]),
            },
            now,
        )
    calm = (
        "Đang đưa xe về"
        if errand
        else "Đang về nhà"
        if await _goes_home(db, trip)
        else "Đang trên đường"
    )
    return _road(
        "errand_back" if errand else "riding",
        f"{calm}, còn {{m}} phút",
        calm,
        "Tới nơi lúc {t}",
        (trip.dropoff_lat, trip.dropoff_lng),
    )


def _points(line: str | None) -> list[list[float]]:
    return [[float(x) for x in p.split(",")] for p in (line or "").split(";") if p]


def _measure(points: list[list[float]], lat: float, lng: float) -> tuple[float, float]:
    kx, ky = 111320 * math.cos(math.radians(lat)), 110540.0
    flat = [((p[1] - lng) * kx, (p[0] - lat) * ky) for p in points]
    best, left = math.inf, 0.0
    tail = 0.0
    for (ax, ay), (bx, by) in reversed(list(zip(flat, flat[1:], strict=False))):
        size = math.hypot(bx - ax, by - ay)
        share = -(ax * (bx - ax) + ay * (by - ay)) / size**2 if size else 0.0
        share = min(1.0, max(0.0, share))
        off = math.hypot(ax + share * (bx - ax), ay + share * (by - ay))
        if off <= best:
            best, left = off, tail + size * (1 - share)
        tail += size
    return best, left


async def _route(card: dict, lat: float, lng: float) -> dict[str, Any]:
    way = await get_drawing_provider().get_route(lat, lng, *card["goal"])
    points = _points(way.polyline)
    whole = _measure(points, *points[0])[1]
    return {"points": points, "min": way.duration_minutes, "whole": whole}


def _advance(card: dict, leg: dict, lat: float, lng: float, now: float) -> bool:
    left = _measure(leg["points"], lat, lng)[1]
    raw = leg["min"] * (left / leg["whole"] if leg["whole"] else 0)
    shown, age = card.get("minutes"), now - card["at"]
    minutes = max(1, int(raw + 0.5))
    if shown is not None:
        late = age >= settings.LIVE_CARD_REFRESH_SECONDS
        if age < settings.LIVE_CARD_GAP_SECONDS:
            return False
        if not late and (minutes == shown or shown - 0.6 < raw < shown + 1.5):
            return False
        if shown - 0.6 < raw < shown + 0.6:
            minutes = shown
    card["minutes"] = minutes
    card["start"] = max(card.get("start") or 0, left)
    done = int(100 * (1 - left / card["start"])) if card["start"] else 0
    card["progress"] = min(97, max(card.get("progress") or 0, done))
    card["eta"] = now + max(raw, 0.5) * 60
    return True


def _words(card: dict) -> list[str]:
    if "goal" not in card:
        return [card["title"], card["text"]]
    if card.get("minutes") is None:
        return card["calm"]
    at = datetime.fromtimestamp(card["eta"], LOCAL_TZ).strftime("%H:%M")
    return [card["title"].format(m=card["minutes"]), card["text"].format(t=at)]


def _message(trip_id: str, card: dict, alert: bool) -> dict[str, str]:
    title, text = _words(card)
    data = {
        "type": "trip_live",
        "op": "show",
        "trip_id": trip_id,
        "stage": card["stage"],
        "title": title,
        "text": text,
        "rev": str(card["rev"]),
        "keep_s": str(settings.LIVE_CARD_KEEP_SECONDS),
        "alert": "1" if alert else "0",
    }
    if card.get("minutes") is not None:
        data |= {
            "lead": card["title"].split("{m}")[0].strip(),
            "minutes": str(card["minutes"]),
            "eta": str(int(card["eta"] * 1000)),
        }
    if card.get("progress") is not None:
        data["progress"] = str(card["progress"])
    if card.get("amount"):
        data["amount"] = card["amount"]
    if card.get("minutes") is not None or card.get("billed") or card.get("stale"):
        data |= {
            "stale_s": str(card.get("stale") or settings.LIVE_CARD_STALE_SECONDS),
            "stale_title": card["calm"][0],
            "stale_text": card["calm"][1],
        }
    return data


@asynccontextmanager
async def _locked(trip_id: str, wait: float):
    async with get_redis().lock(
        TRIP_CARD_LOCK_KEY.format(trip_id=trip_id),
        timeout=30,
        blocking=wait > 0,
        blocking_timeout=wait or None,
    ):
        yield


async def _load(trip_id: str) -> tuple[dict | None, dict | None]:
    raw = await cast(
        Awaitable[list[str | None]],
        get_redis().hmget(TRIP_CARD_KEY.format(trip_id=trip_id), ["card", "leg"]),
    )
    card, leg = (json.loads(x) if x else None for x in raw)
    return card, leg


async def _save(trip_id: str, card: dict, leg: dict | None) -> None:
    key = TRIP_CARD_KEY.format(trip_id=trip_id)
    async with get_redis().pipeline(transaction=True) as pipe:
        pipe.hset(key, mapping={"card": json.dumps(card), "leg": json.dumps(leg)})
        pipe.expire(key, STATE_SECONDS)
        if card.get("due"):
            pipe.zadd(TRIP_CARDS_DUE_KEY, {trip_id: card["due"]})
        else:
            pipe.zrem(TRIP_CARDS_DUE_KEY, trip_id)
        await pipe.execute()


async def _rows(db: AsyncSession, rider_id: uuid.UUID) -> list[PushToken]:
    return [r for r in await notifications.active_tokens(db, rider_id) if r.card]


async def _deliver(
    db: AsyncSession, trip_id: str, card: dict, rows: list[PushToken], *, alert: bool, fresh: bool
) -> int:
    data = _message(trip_id, card, alert)
    on_lock_screen = await _to_activity(trip_id, card, data)
    live = [r for r in rows if r.card == CardSupport.LIVE]
    plain = [
        r
        for r in rows
        if r.card == CardSupport.REPLACE and (alert or not (on_lock_screen and r.platform == "ios"))
    ]
    sent = 0
    if live:
        keep = PushStyle(
            card=True,
            collapse=not fresh and not alert,
            ttl=settings.LIVE_CARD_KEEP_SECONDS if fresh else settings.LIVE_CARD_STALE_SECONDS,
        )
        result = await notifications.send_to(db, live, title="", body="", data=data, style=keep)
        sent += result.delivered
    if plain:
        result = await notifications.send_to(
            db,
            plain,
            title=data["title"],
            body=data["text"],
            data={"type": "trip_status" if alert else "trip_live", "trip_id": trip_id},
            style=PushStyle(
                tag=tag_of(trip_id), silent=not alert, ttl=settings.LIVE_CARD_STALE_SECONDS
            ),
        )
        sent += result.delivered
    return sent


async def _to_activity(trip_id: str, card: dict, data: dict[str, str] | None) -> bool:
    if not apns.enabled():
        return False
    key = TRIP_ACTIVITY_KEY.format(trip_id=trip_id)
    token = await get_redis().get(key)
    if not token or token == NO_TOKEN:
        return False
    shown = await apns.update(token, card["rev"], data)
    if not shown:
        await get_redis().set(key, NO_TOKEN, keepttl=True)
    return shown


async def _end(db: AsyncSession, trip_id: str, card: dict, rider_id: uuid.UUID) -> None:
    redis = get_redis()
    await redis.delete(TRIP_CARD_KEY.format(trip_id=trip_id))
    await redis.zrem(TRIP_CARDS_DUE_KEY, trip_id)
    live = [r for r in await _rows(db, rider_id) if r.card == CardSupport.LIVE]
    card = {**card, "rev": max(int(_now() * 1000), card["rev"] + 1)}
    if live:
        await notifications.send_to(
            db,
            live,
            title="",
            body="",
            data={
                "type": "trip_live",
                "op": "end",
                "trip_id": trip_id,
                "rev": str(card["rev"]),
            },
            style=PushStyle(card=True, ttl=STATE_SECONDS),
        )
    await _to_activity(trip_id, card, None)
    await redis.delete(TRIP_ACTIVITY_KEY.format(trip_id=trip_id))


async def _refresh(
    db: AsyncSession, trip_id: str, *, alert_rows: list[PushToken] | None = None, tick: bool = False
) -> int:
    trip = await db.get(Trip, uuid.UUID(trip_id), populate_existing=True)
    card, leg = await _load(trip_id)
    if trip is None or (alert_rows and alert_rows[0].user_id != trip.rider_id):
        return 0
    now = _now()
    scene = await _scene(db, trip, now)
    if scene is None:
        if card is not None and alert_rows is None:
            await _end(db, trip_id, card, trip.rider_id)
        return 0
    rows = await _rows(db, trip.rider_id) if alert_rows is None else alert_rows
    if not any(r.card for r in rows) and not await get_redis().exists(
        TRIP_ACTIVITY_KEY.format(trip_id=trip_id)
    ):
        await get_redis().delete(TRIP_CARD_KEY.format(trip_id=trip_id))
        return 0
    first = card is None
    moved_on = card is None or (card["stage"], card["driver"]) != (
        scene["stage"],
        str(trip.driver_id),
    )
    told = (
        card is not None
        and not moved_on
        and all(card.get(k) == scene.get(k) for k in ("title", "text"))
    )
    if told and alert_rows is None and not tick:
        return 0
    started_billing = bool(scene.get("billed")) and not (card or {}).get("billed")
    kept = {} if moved_on or card is None else card
    card = {
        **{k: kept[k] for k in ("minutes", "eta", "start", "progress", "routed") if k in kept},
        **scene,
        "driver": str(trip.driver_id),
        "rider": str(trip.rider_id),
        "at": now if moved_on or "goal" not in scene else kept["at"],
        "rev": max(int(now * 1000), ((card or {}).get("rev") or 0) + 1),
    }
    if "goal" not in scene and scene["stage"] != "settling":
        card["due"] = min(scene.get("due") or math.inf, now + KEEP_ALIVE_SECONDS)
    if moved_on:
        leg = await _first_leg(db, trip, card, now)
    await _save(trip_id, card, leg)
    if alert_rows is not None:
        return await _deliver(db, trip_id, card, rows, alert=True, fresh=True)
    if not moved_on and not started_billing:
        rows = [r for r in rows if r.card == CardSupport.LIVE]
    return await _deliver(db, trip_id, card, rows, alert=first, fresh=moved_on)


async def _first_leg(db: AsyncSession, trip: Trip, card: dict, now: float) -> dict | None:
    if not card.get("goal"):
        return None
    spot = (
        await db.execute(
            select(DriverProfile.current_lat, DriverProfile.current_lng).where(
                DriverProfile.user_id == trip.driver_id
            )
        )
    ).first()
    here = (spot[0], spot[1]) if spot and spot[0] is not None and spot[1] is not None else None
    points = _points(trip.route_polyline)
    if card["stage"] == "riding" and len(points) > 1:
        whole = _measure(points, *points[0])[1]
        here = here or (points[0][0], points[0][1])
        if _measure(points, *here)[0] <= OFF_ROUTE_M:
            leg = {"points": points, "min": trip.duration_minutes or 1, "whole": whole}
            card["start"] = whole
            _advance(card, leg, here[0], here[1], now)
            return leg
    if here is None:
        return None
    leg = await _route(card, *here)
    card["routed"] = now
    _advance(card, leg, here[0], here[1], now)
    return leg


async def changed_soon(trip_id: str) -> None:
    if trip_id in _waiting:
        return
    _waiting.add(trip_id)

    async def work() -> None:
        _waiting.discard(trip_id)
        await changed(trip_id)

    await notifications.run_soon(work, f"trip card trip={trip_id}", SETTLE_SECONDS)


async def changed(trip_id: str, tick: bool = False) -> None:
    async with _locked(trip_id, 20), SessionFactory() as db:
        await _refresh(db, trip_id, tick=tick)


async def announce(db: AsyncSession, trip_id: str, rows: list[PushToken]) -> int:
    try:
        async with _locked(trip_id, 5):
            return await _refresh(db, trip_id, alert_rows=rows)
    except Exception:
        logger.warning("trip card announce failed trip=%s", trip_id, exc_info=True)
        return 0


async def peek(trip_id: uuid.UUID) -> dict | None:
    try:
        raw = await cast(
            Awaitable[str | None],
            get_redis().hget(TRIP_CARD_KEY.format(trip_id=trip_id), "card"),
        )
        return json.loads(raw) if raw else None
    except Exception as exc:
        logger.warning("trip card read failed kind=%s", type(exc).__name__)
        return None


def eta_of(card: dict | None) -> dict[str, int]:
    minutes = (card or {}).get("minutes")
    return {"eta_minutes": minutes} if minutes else {}


async def moved_soon(trip_id: uuid.UUID, lat: float, lng: float) -> None:
    async def work() -> None:
        await moved(str(trip_id), lat, lng)

    await notifications.run_soon(work, f"trip card move trip={trip_id}")


async def moved(trip_id: str, lat: float, lng: float) -> None:
    card, leg = await _load(trip_id)
    if card is None or not card.get("goal"):
        return
    now = _now()
    lost = leg is None or _measure(leg["points"], lat, lng)[0] > OFF_ROUTE_M
    lost = lost and now - card.get("routed", 0) >= settings.LIVE_CARD_REROUTE_SECONDS
    if not lost and (leg is None or not _advance(dict(card), leg, lat, lng, now)):
        return
    try:
        async with _locked(trip_id, 0), SessionFactory() as db:
            fresh, leg = await _load(trip_id)
            if fresh is None or (fresh["stage"], fresh["driver"]) != (
                card["stage"],
                card["driver"],
            ):
                return
            card = fresh
            if lost and now - card.get("routed", 0) >= settings.LIVE_CARD_REROUTE_SECONDS:
                leg = await _route(card, lat, lng)
                card["routed"] = now
            before = card.get("minutes")
            sending = leg is not None and _advance(card, leg, lat, lng, now)
            if sending:
                card |= {"at": now, "rev": max(int(now * 1000), card["rev"] + 1)}
            await _save(trip_id, card, leg)
            if not sending:
                return
            rows = await _rows(db, uuid.UUID(card["rider"]))
            after = card["minutes"]
            marked = before is None or any(after <= m < before for m in settings.LIVE_CARD_MARKS)
            if not marked:
                rows = [r for r in rows if r.card == CardSupport.LIVE]
            await _deliver(db, trip_id, card, rows, alert=False, fresh=False)
    except LockError:
        return


async def tick() -> None:
    redis = get_redis()
    for trip_id in await redis.zrangebyscore(TRIP_CARDS_DUE_KEY, 0, _now(), start=0, num=50):
        if await redis.zrem(TRIP_CARDS_DUE_KEY, trip_id):
            await notifications.run_soon(
                partial(changed, trip_id, True), f"trip card tick trip={trip_id}"
            )


async def open_activity(db: AsyncSession, trip: Trip, token: str | None) -> dict[str, str] | None:
    trip_id = str(trip.id)
    key = TRIP_ACTIVITY_KEY.format(trip_id=trip_id)
    await get_redis().set(key, token or NO_TOKEN, ex=STATE_SECONDS, nx=token is None)
    async with _locked(trip_id, 5):
        await _refresh(db, trip_id)
        card, _ = await _load(trip_id)
        if card is None:
            await get_redis().delete(key)
            return None
        return _message(trip_id, card, False)
