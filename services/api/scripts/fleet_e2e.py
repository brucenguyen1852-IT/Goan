import asyncio
import json
import os
import random
import secrets
import socket
import statistics
import subprocess
import sys
import threading
import time
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

import httpx
import pyotp
from redis.asyncio import Redis
from sqlalchemy import delete, select, update
from websockets.sync.client import connect

from app import models_registry  # noqa: F401
from app.config import settings
from app.core.constants import (
    DriverApprovalStatus,
    OnlineStatus,
    TripActorType,
    TripEventType,
    TripStatus,
    UserRole,
)
from app.core.exceptions import UnavailableError
from app.core.security import create_access_token
from app.database import SessionFactory, engine
from app.domains.audit.models import AuditLog
from app.domains.fraud.models import FraudReviewQueue
from app.domains.fraud.private_deals import WATCH_KEY
from app.domains.iam import service as iam
from app.domains.ops import live
from app.domains.trips import repository as trips_repo
from app.domains.trips.models import Trip, TripEvent, TripGpsLog
from app.domains.users import erasure
from app.domains.users.models import DriverProfile, User
from app.redis_client import get_redis
from app.websocket.ops_fleet import OpsFleetBroadcaster
from scripts import _handover as handover

BASE = os.environ.get("GOAN_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
SPOT = (13.0 + random.random() * 2, 108.05 + random.random() * 2)
KM = 1 / 111.2
REFUSED = "Không chuyển phiên được, đăng nhập lại"
results: list[bool] = []
phones: list[str] = []
seen_payloads: list[str] = []


def check(name: str, passed: object, note: object = "") -> None:
    results.append(bool(passed))
    print(f"[{'OK  ' if passed else 'SAI '}] {name}  {'' if passed else note}")


def at(north_km: float, east_km: float = 0) -> dict:
    return {"lat": round(SPOT[0] + north_km * KM, 6), "lng": round(SPOT[1] + east_km * KM, 6)}


def near(a: float | None, b: float) -> bool:
    return a is not None and abs(a - b) < 1e-5


def key() -> dict:
    return {"Idempotency-Key": uuid.uuid4().hex}


class Feed:
    def __init__(self, base: str, path: str) -> None:
        self.ws = connect(f"ws{base[4:]}{path}", open_timeout=10)
        self.got: list[tuple[float, dict]] = []
        self.console = path.startswith("/ws/ops/")
        self.closed = threading.Event()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        try:
            for raw in self.ws:
                if self.console:
                    seen_payloads.append(str(raw))
                self.got.append((time.monotonic(), json.loads(raw)))
        except Exception:
            pass
        self.closed.set()

    def wait(
        self, wanted: Callable[[dict], bool], seconds: float = 6, since: float = 0
    ) -> tuple[float, dict] | None:
        end = time.monotonic() + seconds
        while True:
            for when, message in list(self.got):
                if when >= since and wanted(message):
                    return when, message
            if time.monotonic() >= end:
                return None
            time.sleep(0.01)

    def moved(self, driver_id: uuid.UUID, spot: dict, seconds: float = 4, since: float = 0):
        return self.wait(
            lambda m: (
                m["type"] == "ops.driver_moved"
                and m["data"]["driver_id"] == str(driver_id)
                and near(m["data"]["lat"], spot["lat"])
                and near(m["data"]["lng"], spot["lng"])
            ),
            seconds,
            since,
        )

    def close(self) -> None:
        self.ws.close()


async def person(role: UserRole, name: str) -> tuple[uuid.UUID, httpx.Client, str]:
    async with SessionFactory() as db:
        phones.append("09" + f"{random.randrange(10**8):08d}")
        user = User(phone=phones[-1], full_name=name, role=role, phone_verified=True)
        db.add(user)
        await db.flush()
        if role is UserRole.DRIVER:
            user.national_id_verified = True
            db.add(
                DriverProfile(
                    user_id=user.id,
                    license_number=f"B2-{uuid.uuid4().hex[:8]}",
                    approval_status=DriverApprovalStatus.APPROVED,
                    ekyc_selfie_reference_url="fleet-e2e",
                )
            )
        await db.commit()
        token = create_access_token(str(user.id), role.value)
        client = httpx.Client(
            base_url=BASE + "/api/v1", timeout=30, headers={"Authorization": f"Bearer {token}"}
        )
        return user.id, client, token


class Staff:
    def __init__(self, staff_id: uuid.UUID, email: str, password: str, secret: str) -> None:
        self.id, self.email, self.password, self.secret = staff_id, email, password, secret

    @classmethod
    async def make(cls, role: str) -> "Staff":
        email, password = f"fleet-{secrets.token_hex(5)}@goan.vn", secrets.token_urlsafe(16)
        async with SessionFactory() as db:
            staff, _ = await iam.create_staff(
                db, email=email, full_name="Nhân sự thử", password=password, role_codes=[role]
            )
            return cls(staff.id, email, password, staff.totp_secret)

    def login(self) -> "Session":
        r = httpx.post(
            f"{BASE}/api/v1/ops/auth/login",
            json={
                "email": self.email,
                "password": self.password,
                "totp_code": pyotp.TOTP(self.secret).now(),
            },
            timeout=30,
        )
        r.raise_for_status()
        return Session(BASE, r.json())


class Session:
    def __init__(self, base: str, tokens: dict) -> None:
        self.tokens = tokens
        self.http = httpx.Client(
            base_url=f"{base}/api/v1/ops",
            timeout=30,
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )

    def get(self, path: str) -> httpx.Response:
        r = self.http.get(path)
        seen_payloads.append(r.text)
        return r

    def fleet(self) -> dict:
        r = self.get("/fleet")
        r.raise_for_status()
        return r.json()

    def driver(self, driver_id: uuid.UUID) -> dict | None:
        return next((d for d in self.fleet()["drivers"] if d["driver_id"] == str(driver_id)), None)

    def socket(self, base: str) -> Feed:
        return Feed(base, f"/ws/ops/fleet?token={self.tokens['access_token']}")

    def refresh(self) -> httpx.Response:
        r = self.http.post("/auth/refresh", json={"refresh_token": self.tokens["refresh_token"]})
        if r.status_code == 200:
            self.tokens = r.json()
            self.http.headers["Authorization"] = f"Bearer {self.tokens['access_token']}"
        return r

    def code(self, host: str) -> str:
        r = self.handoff(host)
        r.raise_for_status()
        return r.json()["handoff_code"]

    def handoff(self, host: str, refresh_token: str | None = None) -> httpx.Response:
        held = refresh_token or self.tokens["refresh_token"]
        return self.http.post("/auth/handoff", json={"host": host, "refresh_token": held})


def redeem(base: str, code: str, host: str) -> httpx.Response:
    return httpx.post(
        f"{base}/api/v1/ops/auth/redeem",
        json={"handoff_code": code},
        headers={"Host": host},
        timeout=30,
    )


def refused(r: httpx.Response) -> bool:
    return r.status_code == 401 and r.json()["error"]["message"] == REFUSED


def book(rider: httpx.Client, start: dict, end: dict, **more: object) -> str:
    r = rider.post(
        "/trips",
        json={
            "pickup": start,
            "pickup_address": "Đón",
            "dropoff": end,
            "dropoff_address": "Trả",
            **more,
        },
        headers=key(),
    )
    r.raise_for_status()
    return r.json()["trip"]["id"]


def offered(driver: httpx.Client, trip_id: str, seconds: float = 12) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        r = driver.get("/matching/offers", params={"chain": "true"})
        if any(o["trip_id"] == trip_id for o in r.json()):
            return True
        time.sleep(0.4)
    return False


def accept(driver: httpx.Client, trip_id: str) -> None:
    if not offered(driver, trip_id):
        raise RuntimeError("Tài xế không được mời chuyến")
    driver.post(f"/matching/trips/{trip_id}/accept").raise_for_status()


def step(driver: httpx.Client, trip_id: str, name: str, spot: dict) -> None:
    driver.post(f"/trips/{trip_id}/{name}", json=spot).raise_for_status()


def begin(
    driver: httpx.Client,
    rider: httpx.Client,
    trip_id: str,
    spot: dict,
    waiting: Callable[[], object] = lambda: None,
) -> None:
    step(driver, trip_id, "gps-ping", spot)
    step(driver, trip_id, "arrived", spot)
    waiting()
    code = driver.get(f"/trips/{trip_id}/meet-code").json()["qr_token"]
    rider.post(f"/trips/{trip_id}/verify-qr", json={"qr_token": code}).raise_for_status()
    handover.submit(driver, trip_id, "pickup").raise_for_status()


async def jump(driver_id: uuid.UUID, driver: httpx.Client, spot: dict) -> None:
    await get_redis().delete(f"driver:lastfix:{driver_id}")
    driver.post("/drivers/me/location", json=spot).raise_for_status()


async def trip_row(trip_id: str) -> Trip:
    async with SessionFactory() as db:
        return (await db.execute(select(Trip).where(Trip.id == uuid.UUID(trip_id)))).scalar_one()


async def ping_age(trip_id: str, spot: dict) -> float:
    async with SessionFactory() as db:
        logs = await trips_repo.list_gps_logs(db, uuid.UUID(trip_id))
    when = next(p.recorded_at for p in logs if near(p.lat, spot["lat"]))
    return (datetime.now(timezone.utc) - when).total_seconds()


async def pubsub_ids() -> set[str]:
    redis = get_redis()
    db = str(redis.connection_pool.connection_kwargs.get("db", 0))
    rows = await redis.client_list(_type="pubsub")
    return {r["id"] for r in rows if r["db"] == db and int(r["sub"]) > 0}


def age(snapshot: dict, driver_id: uuid.UUID) -> float:
    row = next(d for d in snapshot["drivers"] if d["driver_id"] == str(driver_id))
    taken, signal = (datetime.fromisoformat(v) for v in (snapshot["taken_at"], row["signal_at"]))
    return (taken - signal).total_seconds()


async def positions(other: str, desk: Session) -> None:
    driver_id, driver, _ = await person(UserRole.DRIVER, "Lê Văn Rảnh")
    driver.post("/drivers/me/online", json=at(0)).raise_for_status()

    before = await pubsub_ids()
    feed = desk.socket(other)
    first = feed.wait(lambda m: m["type"] == "ops.fleet_update")
    data = first[1]["data"] if first else {}
    row = next((d for d in data.get("drivers", []) if d["driver_id"] == str(driver_id)), {})
    check(
        "Mở socket là có ảnh chụp ngay",
        data.get("signal_lost_after") == settings.OPS_FLEET_SIGNAL_LOST_SECONDS
        and row.get("signal_at")
        and row.get("trip") is None,
        data,
    )
    rest = desk.fleet()
    check(
        "REST và socket cùng một khuôn",
        rest.keys() == data.keys()
        and rest["drivers"][0].keys() == data["drivers"][0].keys()
        and "waiting" in rest,
        (rest.keys(), data.keys()),
    )
    watching = await pubsub_ids()
    check("Có người xem thì mới nghe kênh Redis", len(watching - before) == 1, watching - before)

    delays = []
    for i in range(1, 11):
        spot = at(i * 0.01)
        sent = time.monotonic()
        driver.post("/drivers/me/location", json=spot).raise_for_status()
        if hit := feed.moved(driver_id, spot, since=sent):
            delays.append((hit[0] - sent) * 1000)
    worst = max(delays, default=0)
    print(
        f"       Trễ từ lúc máy gửi tới lúc Console nhận (khác tiến trình): "
        f"giữa {statistics.median(delays or [0]):.0f} ms, lớn nhất {worst:.0f} ms"
    )
    check("Vị trí sang tiến trình khác dưới 1 giây", len(delays) == 10 and worst < 1000, delays)
    last = feed.moved(driver_id, at(0.1))
    check(
        "Tin vị trí có đúng bốn trường",
        last and set(last[1]["data"]) == {"driver_id", "lat", "lng", "at"},
        last,
    )

    sent = time.monotonic()
    driver.post("/drivers/me/location", json=at(30)).raise_for_status()
    row = desk.driver(driver_id) or {}
    check(
        "Vị trí nhảy bất thường không được phát",
        feed.moved(driver_id, at(30), 1.5, sent) is None and near(row.get("lat"), at(0.1)["lat"]),
        row,
    )

    lost = (await pubsub_ids()) - before
    for client_id in lost:
        await get_redis().client_kill_filter(_id=client_id)
    time.sleep(2.5)
    sent = time.monotonic()
    driver.post("/drivers/me/location", json=at(0.11)).raise_for_status()
    check(
        "Đứt kết nối Redis thì tự nghe lại",
        lost and feed.moved(driver_id, at(0.11), since=sent),
        lost,
    )

    quiet = desk.fleet()
    mark = time.monotonic()
    time.sleep(11)
    later = desk.fleet()
    check(
        "Tài xế im thì signal_at cũ dần",
        age(later, driver_id) >= age(quiet, driver_id) + 10,
        (age(quiet, driver_id), age(later, driver_id)),
    )
    beats = [w for w, m in feed.got if w > mark and m["type"] == "ops.fleet_update"]
    gaps = [b - a for a, b in zip(beats, beats[1:], strict=False)]
    check(
        "Ảnh chụp định kỳ theo OPS_FLEET_PUSH_SECONDS",
        gaps and all(abs(g - settings.OPS_FLEET_PUSH_SECONDS) < 1.5 for g in gaps),
        gaps,
    )

    for i in range(settings.OPS_FLEET_TRAIL_POINTS + 5):
        driver.post("/drivers/me/location", json=at(0.11 + i * 0.001)).raise_for_status()
    track = desk.get(f"/fleet/{driver_id}/track").json()
    check(
        "Vệt giữ tối đa đúng số điểm, tài xế rảnh không có đường đi",
        len(track["trail"]) == settings.OPS_FLEET_TRAIL_POINTS
        and track["trail"] == sorted(track["trail"], key=lambda p: p["at"])
        and track["route"] == []
        and track["target"] is None,
        (len(track["trail"]), track["target"]),
    )
    ttl = await get_redis().ttl(f"driver:{driver_id}:trail")
    check("Vệt tự hết hạn sau 1 giờ", 0 < ttl <= settings.OPS_FLEET_TRAIL_SECONDS, ttl)

    feed.close()
    time.sleep(0.5)
    left = await pubsub_ids()
    check("Hết người xem thì thôi nghe kênh", left == before, (before, left))
    driver.post("/drivers/me/offline").raise_for_status()
    gone = desk.get(f"/fleet/{driver_id}/track").json()
    check("Tắt ca thì bỏ vệt", gone["trail"] == [] and desk.driver(driver_id) is None, gone)
    check(
        "Tài xế không có hồ sơ trả 404",
        desk.get(f"/fleet/{uuid.uuid4()}/track").status_code == 404,
    )


async def chained(other: str, desk: Session, blind: Session) -> None:
    east = 60
    driver_id, driver, _ = await person(UserRole.DRIVER, "Trần Văn Nối")
    _, rider, _ = await person(UserRole.RIDER, "Nguyễn Thị Khách")
    driver.post("/drivers/me/online", json=at(0, east)).raise_for_status()
    first = book(rider, at(0.2, east), at(5, east))
    accept(driver, first)

    track = desk.get(f"/fleet/{driver_id}/track").json()
    check(
        "Đang đi đón: đích là điểm đón, đường thẳng, có km và phút",
        track["target"] == "pickup"
        and len(track["route"]) == 2
        and near(track["route"][-1][0], at(0.2, east)["lat"])
        and float(track["remaining_km"]) > 0
        and track["eta_minutes"] >= 1,
        track,
    )
    row = desk.driver(driver_id) or {}
    trip = row.get("trip") or {}
    check(
        "Ảnh chụp có chuyến đang chạy, tên khách che",
        trip.get("id") == first
        and trip.get("rider_name_masked") == "Nguyễn *** Khách"
        and trip.get("status") == "driver_arriving"
        and trip.get("matched_at"),
        row,
    )

    begin(driver, rider, first, at(0.2, east))
    road = ";".join(f"{at(i / 2, east)['lat']},{at(i / 2, east)['lng']}" for i in range(11))
    async with SessionFactory() as db:
        await db.execute(
            update(Trip).where(Trip.id == uuid.UUID(first)).values(route_polyline=road)
        )
        await db.commit()
    feed = desk.socket(other)
    feed.wait(lambda m: m["type"] == "ops.fleet_update")
    sent = time.monotonic()
    step(driver, first, "gps-ping", at(0.4, east))
    check("Ping GPS trong chuyến cũng được phát", feed.moved(driver_id, at(0.4, east), since=sent))
    step(driver, first, "gps-ping", at(0.6, east))

    driver.post("/drivers/me/location", json=at(0.62, east)).raise_for_status()
    old = (datetime.now(timezone.utc) - timedelta(seconds=20)).isoformat()
    sent = time.monotonic()
    step(driver, first, "gps-ping", {**at(0.61, east), "recorded_at": old})
    row = desk.driver(driver_id) or {}
    check(
        "Điểm cũ hơn không kéo chấm lùi lại",
        feed.moved(driver_id, at(0.61, east), 1.5, sent) is None
        and near(row.get("lat"), at(0.62, east)["lat"]),
        row,
    )

    async with SessionFactory() as db:
        long_ago = datetime.now(timezone.utc) - timedelta(minutes=30)
        await db.execute(
            update(Trip).where(Trip.id == uuid.UUID(first)).values(matched_at=long_ago)
        )
        await db.commit()
    stalled = (datetime.now(timezone.utc) - timedelta(seconds=25)).isoformat()
    step(driver, first, "gps-ping", {**at(0.605, east), "recorded_at": stalled, "sent_at": stalled})
    check(
        "Mạng nghẽn 25 giây không đẩy điểm cũ thành điểm mới",
        abs(await ping_age(first, at(0.605, east)) - 25) < 3,
        await ping_age(first, at(0.605, east)),
    )
    seen_at = datetime.fromisoformat((desk.driver(driver_id) or {})["position_at"])
    behind = datetime.now(timezone.utc) - timedelta(minutes=5)
    sent = time.monotonic()
    late = {"recorded_at": behind.isoformat(), "sent_at": behind.isoformat()}
    step(driver, first, "gps-ping", {**at(0.64, east), **late})
    check(
        "Đồng hồ máy chậm 5 phút vẫn thấy xe chạy",
        feed.moved(driver_id, at(0.64, east), since=sent),
        desk.driver(driver_id),
    )
    again = (datetime.now(timezone.utc) - timedelta(minutes=5, seconds=25)).isoformat()
    step(driver, first, "gps-ping", {**at(0.63, east), "recorded_at": again, "sent_at": again})
    check(
        "Đồng hồ chậm 5 phút rồi mạng nghẽn vẫn giữ đúng thứ tự điểm",
        abs(await ping_age(first, at(0.63, east)) - 25) < 3,
        await ping_age(first, at(0.63, east)),
    )
    ages, spots = [], iter(range(643, 656, 2))
    for slow in ((40, 40.4, 40.2), (59.5, 60.4, 59.7)):
        await get_redis().delete(f"gps:shift:{driver_id}")
        for n, seconds in enumerate(slow):
            here = at(next(spots) / 1000, east)
            stamp = (datetime.now(timezone.utc) - timedelta(seconds=seconds)).isoformat()
            step(driver, first, "gps-ping", {**here, "recorded_at": stamp, "sent_at": stamp})
            if n:
                ages.append(round(await ping_age(first, here), 1))
    check("Đồng hồ máy chậm quanh một phút vẫn tính đúng giờ", max(ages) < 3, ages)
    ahead = (datetime.now(timezone.utc) + timedelta(seconds=25)).isoformat()
    step(driver, first, "gps-ping", {**at(0.66, east), "recorded_at": ahead})
    row = desk.driver(driver_id) or {}
    check(
        "Đồng hồ máy nhanh không làm vị trí đứng lại",
        seen_at
        < datetime.fromisoformat(row["position_at"])
        <= datetime.now(timezone.utc) + timedelta(seconds=1),
        row,
    )
    sent = time.monotonic()
    driver.post("/drivers/me/location", json=at(0.62, east)).raise_for_status()
    row = desk.driver(driver_id) or {}
    check(
        "Nhịp giữ kết nối gửi lại điểm cũ không kéo xe lùi",
        feed.moved(driver_id, at(0.62, east), 1.5, sent) is None
        and near(row.get("lat"), at(0.66, east)["lat"]),
        row,
    )
    await get_redis().hset("drivers:last_seen", str(driver_id), str(int(time.time()) - 900))  # type: ignore[misc]
    step(driver, first, "gps-ping", {**at(0.67, east), "recorded_at": old})
    heard = int(await get_redis().hget("drivers:last_seen", str(driver_id)))  # type: ignore[misc]
    check("Ping GPS cũng tính là còn tín hiệu", time.time() - heard < 60, heard)

    await jump(driver_id, driver, at(1.2, east))
    track = desk.get(f"/fleet/{driver_id}/track").json()
    check(
        "Đang chở khách: cắt đường đã lưu lấy phần còn phía trước",
        track["target"] == "dropoff"
        and near(track["route"][0][0], at(1.2, east)["lat"])
        and near(track["route"][1][0], at(1.5, east)["lat"])
        and near(track["route"][-1][0], at(5, east)["lat"])
        and 3.6 < float(track["remaining_km"]) < 4.0
        and track["eta_minutes"] == 9,
        track,
    )

    _, second_rider, _ = await person(UserRole.RIDER, "Phạm Thị Chờ")
    await jump(driver_id, driver, at(4, east))
    driver.get("/matching/offers", params={"chain": "true"})
    queued = book(second_rider, at(6, east), at(9, east))
    accept(driver, queued)
    check("Chuyến nối tiếp đã giữ chỗ", (await trip_row(queued)).queued)
    snapshot = desk.fleet()
    row = next(d for d in snapshot["drivers"] if d["driver_id"] == str(driver_id))
    check(
        "Chuyến giữ chỗ không thành chuyến hiện tại, không nằm trong hàng chờ",
        row["trip"]["id"] == first
        and row["current_trip_id"] == first
        and queued not in [w["id"] for w in snapshot["waiting"]],
        row,
    )
    track = desk.get(f"/fleet/{driver_id}/track").json()
    check("Vệt đường vẫn là của chuyến đang chạy", track["target"] == "dropoff", track)
    seen = second_rider.get(f"/trips/{queued}/driver-location").json()
    check(
        "Khách của chuyến giữ chỗ vẫn không thấy toạ độ tài xế",
        seen["lat"] is None and seen["lng"] is None,
        seen,
    )

    r = desk.http.post(f"/trips/{queued}/desk-release", json={"reason": "Đổi người cho khách chờ"})
    seen_payloads.append(r.text)
    held = await trip_row(queued)
    row = desk.driver(driver_id) or {}
    check(
        "Gỡ được chuyến giữ chỗ, tài xế vẫn đang chở chuyến kia",
        r.status_code == 200
        and held.driver_id is None
        and held.after_trip_id is None
        and row.get("online_status") == "on_trip"
        and row.get("current_trip_id") == first,
        (r.text[:200], row),
    )
    r = desk.http.post(f"/trips/{first}/desk-release", json={"reason": "Thử gỡ khi đang chạy"})
    check("Đang chở khách thì không đổi tài xế được", r.status_code == 409, r.text)

    check(
        "Không có ops:fleet:read thì REST và track bị từ chối",
        blind.get("/fleet").status_code == 403
        and blind.get(f"/fleet/{driver_id}/track").status_code == 403,
    )
    try:
        stranger = blind.socket(other)
        entered = stranger.wait(lambda m: True, 2) is not None
        stranger.close()
    except Exception:
        entered = False
    check("Không có ops:fleet:read thì socket bị từ chối", not entered)
    check(
        "Không có trip:trip:assign thì không đổi tài xế được",
        blind.http.post(
            f"/trips/{first}/desk-release", json={"reason": "Không đủ quyền"}
        ).status_code
        == 403,
    )
    feed.close()
    rider.post(f"/trips/{first}/cancel", json={"reason": "dọn"}, headers=key())
    second_rider.post(f"/trips/{queued}/cancel", json={"reason": "dọn"}, headers=key())
    driver.post("/drivers/me/offline")


async def reassign(other: str, desk: Session, staff_id: uuid.UUID) -> None:
    east = 120
    first_id, first, first_token = await person(UserRole.DRIVER, "Hồ Văn Trước")
    _, second, _ = await person(UserRole.DRIVER, "Hồ Văn Sau")
    _, rider, rider_token = await person(UserRole.RIDER, "Đỗ Thị Đổi")
    for d in (first, second):
        d.post("/drivers/me/online", json=at(0, east)).raise_for_status()
    trip_id = book(rider, at(0.1, east), at(5, east))
    accept(first, trip_id)
    listens = [Feed(other, f"/ws?token={t}") for t in (first_token, rider_token)]
    time.sleep(0.5)

    sent = time.monotonic()
    reason = "Tài xế đứng yên quá lâu"
    r = desk.http.post(f"/trips/{trip_id}/desk-release", json={"reason": reason})
    body = r.json()
    check(
        "Đổi tài xế: chuyến quay lại tìm người",
        r.status_code == 200 and body["status"] == "matching" and body["driver_id"] is None,
        r.text,
    )
    told = [
        f.wait(
            lambda m: m["type"] == "trip_status_changed" and m.get("driver_released"), since=sent
        )
        for f in listens
    ]
    check("Tài xế cũ và khách đều được báo", all(told), told)
    check("Tài xế khác được mời lại", offered(second, trip_id))
    check("Tài xế vừa gỡ không được mời lại", not offered(first, trip_id, 4))
    async with SessionFactory() as db:
        count = await trips_repo.count_driver_cancellations(
            db, first_id, datetime.now(timezone.utc) - timedelta(hours=24)
        )
        flags = list(
            await db.scalars(select(FraudReviewQueue).where(FraudReviewQueue.driver_id == first_id))
        )
        event = await db.scalar(
            select(TripEvent).where(
                TripEvent.trip_id == uuid.UUID(trip_id),
                TripEvent.event_type == TripEventType.MATCHING_RETRIED,
            )
        )
        row = await db.scalar(
            select(AuditLog).where(AuditLog.path.like(f"%{trip_id}/desk-release"))
        )
    watch = await get_redis().exists(WATCH_KEY.format(driver_id=first_id))
    trip = await trip_row(trip_id)
    check(
        "Không tính là tài xế huỷ: không đếm, không phí, không tín hiệu gian lận",
        count == 0 and not flags and not watch and trip.cancellation_fee == 0,
        (count, flags, watch, trip.cancellation_fee),
    )
    check(
        "Dòng thời gian và audit ghi đúng nhân sự và lý do",
        event.actor_type is TripActorType.ADMIN
        and event.actor_id == staff_id
        and row
        and row.actor_staff_id == staff_id
        and row.reason == reason,
        (event.actor_type, row and row.reason),
    )
    snapshot = desk.fleet()
    waiting = next((w for w in snapshot["waiting"] if w["id"] == trip_id), None)
    free = next(d for d in snapshot["drivers"] if d["driver_id"] == str(first_id))
    check(
        "Chuyến hiện ở hàng chờ, tài xế cũ về rảnh",
        waiting
        and waiting["rider_name_masked"] == "Đỗ *** Đổi"
        and free["online_status"] == "online"
        and free["trip"] is None,
        (waiting, free),
    )
    r = desk.http.post(f"/trips/{trip_id}/desk-release", json={"reason": reason})
    check("Chuyến chưa có tài xế thì trả 409", r.status_code == 409, r.text)
    accept(second, trip_id)
    step(second, trip_id, "arrived", at(0.1, east))
    r = desk.http.post(f"/trips/{trip_id}/desk-release", json={"reason": reason})
    check("Tài xế đã tới điểm đón thì trả 409", r.status_code == 409, r.text)
    rider.post(f"/trips/{trip_id}/cancel", json={"reason": "dọn"}, headers=key())
    for f in listens:
        f.close()
    for d in (first, second):
        d.post("/drivers/me/offline")


async def queue_and_errand(desk: Session) -> None:
    _, waiting_rider, _ = await person(UserRole.RIDER, "Vũ Văn Đợi")
    _, later_rider, _ = await person(UserRole.RIDER, "Vũ Văn Hẹn")
    waiting = book(waiting_rider, at(0, 180), at(3, 180))
    soon = (datetime.now(timezone.utc) + timedelta(hours=3)).isoformat()
    later = book(later_rider, at(0, 180), at(3, 180), scheduled_at=soon)
    ids = [w["id"] for w in desk.fleet()["waiting"]]
    check(
        "Chuyến đang tìm nằm trong hàng chờ, chuyến hẹn chưa tới giờ thì không",
        (waiting in ids) and later not in ids,
        ids,
    )
    for c, t in ((waiting_rider, waiting), (later_rider, later)):
        c.post(f"/trips/{t}/cancel", json={"reason": "dọn"}, headers=key())

    east = 240
    driver_id, driver, _ = await person(UserRole.DRIVER, "Ngô Văn Việc")
    _, rider, _ = await person(UserRole.RIDER, "Ngô Thị Xe")
    driver.post("/drivers/me/online", json=at(0, east)).raise_for_status()
    trip_id = book(
        rider,
        at(0, east),
        at(0, east),
        errand={"type": "wash", "stop": at(3, east), "stop_address": "Tiệm rửa"},
    )
    accept(driver, trip_id)

    def on_trip() -> dict:
        return (desk.driver(driver_id) or {}).get("trip") or {}

    parked = [on_trip()["parked"]]
    begin(driver, rider, trip_id, at(0, east), lambda: parked.append(on_trip()["parked"]))
    parked.append(on_trip()["parked"])
    track = desk.get(f"/fleet/{driver_id}/track").json()
    stop = on_trip()
    check(
        "Đưa xe đi việc: đích là nơi làm việc",
        track["target"] == "stop"
        and near(track["route"][-1][0], at(3, east)["lat"])
        and stop.get("stop_address") == "Tiệm rửa",
        track,
    )
    async with SessionFactory() as db:
        await db.execute(delete(TripGpsLog).where(TripGpsLog.trip_id == uuid.UUID(trip_id)))
        await db.commit()
    step(driver, trip_id, "gps-ping", at(3, east))
    step(driver, trip_id, "errand/arrived", at(3, east))
    parked.append(on_trip()["parked"])
    step(driver, trip_id, "errand/done", at(3, east))
    parked.append(on_trip()["parked"])
    check(
        "Xe đỗ chờ khách hoặc chờ xong việc thì có cờ parked, còn lại thì không",
        parked == [False, True, False, True, False],
        parked,
    )
    rider.post(f"/trips/{trip_id}/cancel", json={"reason": "dọn"}, headers=key())
    driver.post("/drivers/me/offline")


async def revived(desk: Session) -> None:
    east = 300
    driver_id, driver, _ = await person(UserRole.DRIVER, "Mai Văn Kẹt")
    _, rider, _ = await person(UserRole.RIDER, "Mai Thị Huỷ")
    driver.post("/drivers/me/online", json=at(0, east)).raise_for_status()
    trip_id = book(rider, at(0.1, east), at(5, east))
    accept(driver, trip_id)
    async with SessionFactory() as db:
        trip = await db.scalar(
            select(Trip).where(Trip.id == uuid.UUID(trip_id)).with_for_update(of=Trip)
        )
        release = asyncio.create_task(
            asyncio.to_thread(
                desk.http.post,
                f"/trips/{trip_id}/desk-release",
                json={"reason": "Đổi đúng lúc huỷ"},
            )
        )
        await asyncio.sleep(1)
        trip.status = TripStatus.CANCELLED_BY_RIDER
        await db.commit()
    r = await release
    status = (await trip_row(trip_id)).status
    check(
        "Khách huỷ đúng lúc tổng đài đổi tài xế thì chuyến không sống lại",
        r.status_code == 409 and status is TripStatus.CANCELLED_BY_RIDER,
        (r.status_code, status),
    )
    async with SessionFactory() as db:
        await db.execute(
            update(DriverProfile)
            .where(DriverProfile.user_id == driver_id)
            .values(online_status=OnlineStatus.ONLINE)
        )
        await db.commit()
    driver.post("/drivers/me/offline").raise_for_status()


async def traces(driver_id: uuid.UUID) -> list[str]:
    redis, me, found = get_redis(), str(driver_id), []
    async for name in redis.scan_iter("driver*"):
        kind = await redis.type(name)
        if (
            me in name
            or (kind == "hash" and await redis.hexists(name, me))
            or (kind == "zset" and await redis.zscore(name, me) is not None)
        ):
            found.append(name)
    return sorted(found)


async def gone_from_redis() -> None:
    left = {}
    for how in ("erase", "lock"):
        driver_id, driver, _ = await person(UserRole.DRIVER, "Tạ Văn Rời")
        driver.post("/drivers/me/online", json=at(0, 360)).raise_for_status()
        driver.post("/drivers/me/location", json=at(0.01, 360)).raise_for_status()
        before = await traces(driver_id)
        if how == "erase":
            async with SessionFactory() as db:
                await erasure.erase(db, await db.get(User, driver_id))
        else:
            boss = (await Staff.make("hr")).login()
            boss.http.post(
                f"/drivers/{driver_id}/lock", json={"reason": "Thử khoá tài khoản"}
            ).raise_for_status()
        left[how] = (len(before), await traces(driver_id))
    check(
        "Xoá tài khoản thì Redis không còn dấu vị trí nào",
        left["erase"][0] >= 5 and left["erase"][1] == [],
        left["erase"],
    )
    check(
        "Khoá tài xế thì rời bản đồ và danh sách ghép chuyến",
        not {"drivers:fix", "driver_locations"} & set(left["lock"][1]),
        left["lock"],
    )


async def stuck_viewers() -> None:
    class Fake:
        def __init__(self, mode: str) -> None:
            self.mode, self.got = mode, []

        async def send_json(self, message: dict) -> None:
            if self.mode == "slow":
                await asyncio.sleep(3600)
            if self.mode == "dead":
                raise RuntimeError("đứt")
            self.got.append(message)

        async def close(self, code: int = 1000) -> None:
            pass

    hub = OpsFleetBroadcaster()
    slow, dead, good = Fake("slow"), Fake("dead"), Fake("good")
    for fake in (slow, dead, good):
        await hub.subscribe(fake, "e2e")  # type: ignore[arg-type]
    driver_id = uuid.uuid4()
    await live.push_fix(get_redis(), driver_id, 16.0, 108.0, datetime.now(timezone.utc))
    await asyncio.sleep(0.5)
    check(
        "Người xem treo hoặc đứt không giữ chân người khác",
        any(m["data"].get("driver_id") == str(driver_id) for m in good.got),
        good.got[-1:],
    )
    await hub.shutdown()
    await live.forget(get_redis(), driver_id)

    nowhere = Redis(port=1, socket_connect_timeout=1)
    try:
        await live.push_fix(nowhere, driver_id, 16.0, 108.0, datetime.now(timezone.utc))
        survived = True
    except Exception:
        survived = False
    check("Redis hỏng thì push_fix không ném lỗi", survived)
    person_ = await Staff.make("call_center")
    held = person_.login().tokens["refresh_token"]
    async with SessionFactory() as db:
        staff = await iam.get_by_id(db, person_.id)
        try:
            await iam.create_handoff(
                nowhere, staff, refresh_token=held, host=iam.console_hosts()[0]
            )
            clear = False
        except UnavailableError:
            clear = True
    check("Redis hỏng thì xin chuyển phòng báo lỗi rõ", clear)
    await nowhere.aclose()


async def handoffs(other: str, desk: Session, stale: tuple[str, float]) -> None:
    r = desk.get("/auth/rooms")
    hosts = r.json()["hosts"]
    a, b = hosts[0], hosts[1]
    r = desk.handoff("gia-mao.goan.test")
    check("Địa chỉ ngoài danh sách bị từ chối", r.status_code == 403, r.text)
    spent = desk.tokens["refresh_token"]
    desk.refresh().raise_for_status()
    stranger = (await Staff.make("call_center")).login()
    tries = [spent, desk.tokens["access_token"], stranger.tokens["refresh_token"]]
    codes = [desk.handoff(a, t).status_code for t in tries]
    check(
        "Xin mã phải có refresh token còn dùng được của chính mình", codes == [401, 401, 401], codes
    )
    r = desk.handoff(a)
    body = r.json()
    check(
        "Mã chuyển phòng sống 30 giây",
        r.status_code == 200 and body["expires_in"] == 30 and len(body["handoff_code"]) >= 43,
        r.text,
    )
    code = body["handoff_code"]
    r = redeem(other, code, a)
    check("Đổi mã ở tiến trình khác ra phiên mới", r.status_code == 200, r.text)
    moved = Session(other, r.json())
    check("Phiên mới đúng người", moved.get("/auth/me").status_code == 200)
    limit = r.headers.get("x-ratelimit-limit")
    check("Đổi mã bị giới hạn số lần như đăng nhập", limit == "60", limit)
    check("Dùng lại mã bị từ chối", refused(redeem(BASE, code, a)))

    code = desk.code(a)
    check("Sai tên miền bị từ chối", refused(redeem(other, code, b)))
    check("Mã đã thử sai không dùng lại được", refused(redeem(other, code, a)))
    check("Mã bịa bị từ chối", refused(redeem(other, secrets.token_urlsafe(32), a)))

    ok = [s.refresh().status_code for s in (desk, moved, desk, moved, moved, desk)]
    check("Hai phòng tự làm mới độc lập không báo dùng lại token", ok == [200] * 6, ok)

    async with SessionFactory() as db:
        rows = list(
            await db.scalars(
                select(AuditLog)
                .where(AuditLog.path == "/api/v1/ops/auth/redeem", AuditLog.status_code == 200)
                .order_by(AuditLog.created_at.desc())
                .limit(1)
            )
        )
    check(
        "Audit ghi tên người và che mã",
        rows and rows[0].actor_staff_id and rows[0].payload == {"handoff_code": "***"},
        rows and (rows[0].actor_staff_id, rows[0].payload),
    )

    gone = await Staff.make("call_center")
    session = gone.login()
    code = session.code(a)
    async with SessionFactory() as db:
        await iam.deactivate(db, await iam.get_by_id(db, gone.id), "Thử vô hiệu hoá")
    check("Người đã bị vô hiệu hoá không đổi được mã", refused(redeem(other, code, a)))

    changed = await Staff.make("call_center")
    session = changed.login()
    code = session.code(a)
    session.http.post(
        "/auth/password",
        json={"current_password": changed.password, "new_password": secrets.token_urlsafe(16)},
    ).raise_for_status()
    check("Đổi mật khẩu thì mã cũ hết dùng", refused(redeem(other, code, a)))

    time.sleep(max(stale[1] + 31 - time.monotonic(), 0))
    check("Mã quá 30 giây bị từ chối", refused(redeem(other, stale[0], a)))

    watch = desk.socket(other)
    watch.wait(lambda m: m["type"] == "ops.fleet_update")
    pending = desk.code(a)
    r = moved.http.post("/auth/logout", json={"refresh_token": moved.tokens["refresh_token"]})
    r.raise_for_status()
    check(
        "Đăng xuất một phòng là phòng kia hết phiên",
        desk.get("/auth/me").status_code == 401 and desk.refresh().status_code == 401,
    )
    check("Mã đang chờ của phiên đã đăng xuất bị từ chối", refused(redeem(other, pending, a)))
    check("Socket của phiên đã đăng xuất bị đóng", watch.closed.wait(25))


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def run(other: str) -> None:
    for base in (BASE, other):
        for _ in range(60):
            try:
                if httpx.get(f"{base}/ready", timeout=2).status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.5)
    lead = await Staff.make("call_center")
    desk = lead.login()
    blind = (await Staff.make("accountant")).login()
    hosts = desk.get("/auth/rooms").json()["hosts"]
    if len(hosts) < 2:
        raise SystemExit("Server phải chạy với CONSOLE_HOSTS=a.goan.test,b.goan.test")
    stale = (desk.code(hosts[0]), time.monotonic())

    await positions(other, desk)
    await chained(other, desk, blind)
    await reassign(other, desk, lead.id)
    await queue_and_errand(desk)
    await revived(desk)
    await gone_from_redis()
    await stuck_viewers()
    await handoffs(other, desk, stale)

    text = "\n".join(seen_payloads)
    leaked = [p for p in phones if p[1:] in text]
    check(
        "Không payload nào có số điện thoại",
        phones and len(seen_payloads) > 20 and not leaked and '"phone' not in text,
        leaked,
    )


async def main() -> int:
    other = os.environ.get("GOAN_BASE_URL_2", "").rstrip("/")
    child = None
    if not other:
        port = free_port()
        other = f"http://127.0.0.1:{port}"
        child = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    try:
        await run(other)
    finally:
        if child is not None:
            child.terminate()
            child.wait(10)
        await engine.dispose()
    print(f"\nKẾT QUẢ: {sum(results)}/{len(results)} đạt")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
