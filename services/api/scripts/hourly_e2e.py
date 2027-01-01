import asyncio
import json
import subprocess
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import httpx
from sqlalchemy import delete, func, select, update

from app.config import settings
from app.core.constants import OnlineStatus, PartnerType, TripStatus, UserRole
from app.core.exceptions import ConflictError
from app.database import SessionFactory, engine
from app.domains.chat.models import Message
from app.domains.escrow.models import EscrowTransaction
from app.domains.fraud import service as fraud_service
from app.domains.fraud.models import DriverOnlineSession, FraudReviewQueue
from app.domains.incentives import service as incentives
from app.domains.loyalty import service as loyalty
from app.domains.matching import service as matching
from app.domains.notifications import service as notifications
from app.domains.ops import fleet
from app.domains.ops import router as ops_desk
from app.domains.partners import driver_points
from app.domains.partners.models import Partner
from app.domains.payments.models import WalletTransaction
from app.domains.pricing.models import PeakPeriod
from app.domains.promotions import service as promotions
from app.domains.promotions.models import Promotion
from app.domains.support.models import SupportTicket, TicketEvent
from app.domains.trips import hourly, live_card
from app.domains.trips import service as trips_service
from app.domains.trips.models import Trip, TripGpsLog
from app.redis_client import TRIP_OFFER_KEY, get_redis
from scripts import _handover as handover
from scripts.chain_e2e import (
    BASE,
    at,
    book,
    check,
    key,
    offers,
    person,
    profile_of,
    results,
    trip_row,
    wait_offer,
)

GIO50, GIOKM, GIO10 = (f"{name}{uuid.uuid4().hex[:6].upper()}" for name in ("GIO", "KM", "PT"))
VN = timezone(timedelta(hours=7))
NORMAL = {120: 280000, 240: 450000, 360: 600000, 600: 850000}
NIGHT = {120: 336000, 240: 540000, 360: 720000, 600: 1020000}
PEAK = {120: 378000, 240: 608000, 360: 810000, 600: 1148000}


def on(days: int, hour: int) -> datetime:
    day = datetime.now(VN) + timedelta(days=days)
    return day.replace(hour=hour, minute=0, second=0, microsecond=0).astimezone(timezone.utc)


def refused(name: str, r: httpx.Response, words: str = "") -> None:
    check(name, 400 <= r.status_code < 500 and words in r.text, (r.status_code, r.text[:200]))


def hire(rider: httpx.Client, when: datetime, minutes: int = 240, end: float = 0, **extra):
    return rider.post(
        "/trips",
        json={
            "pickup": at(0),
            "pickup_address": "Nhà",
            "dropoff": at(end),
            "dropoff_address": "Nhà" if end == 0 else "Nơi khác",
            "scheduled_at": when.isoformat(),
            "hourly": {"minutes": minutes, "note": "Đưa ba mẹ đi khám"},
            **extra,
        },
        headers=key(),
    )


def charge(
    rider: httpx.Client, when: datetime, north: float = 3, top: dict | None = None, **errand
):
    return rider.post(
        "/trips",
        json={
            "pickup": at(0),
            "pickup_address": "Nhà",
            "dropoff": at(0),
            "dropoff_address": "Nhà",
            "scheduled_at": when.isoformat() if when else None,
            "errand": {
                "type": "charging",
                "stop": at(north),
                "stop_address": "Trạm sạc",
                "overnight": True,
                "key_spot": "Hộp thư cạnh cổng",
                **errand,
            },
            **(top or {}),
        },
        headers=key(),
    )


async def put(trip_id: str, **values) -> None:
    async with SessionFactory() as db:
        await db.execute(update(Trip).where(Trip.id == uuid.UUID(trip_id)).values(**values))
        await db.commit()


async def call(trip_id: str) -> None:
    await put(trip_id, scheduled_at=datetime.now(timezone.utc))
    async with SessionFactory() as db:
        await trips_service.dispatch_due_scheduled(db, get_redis())


async def drive(driver: httpx.Client, trip_id: str, north: float) -> None:
    ago = timedelta(minutes=30)
    async with SessionFactory() as db:
        trip = await db.get_one(Trip, uuid.UUID(trip_id))
        for name in ("matched_at", "qr_verified_at", "started_at"):
            if getattr(trip, name):
                setattr(trip, name, getattr(trip, name) - ago)
        logs = await db.scalars(select(TripGpsLog).where(TripGpsLog.trip_id == trip.id))
        for point in logs:
            point.recorded_at -= ago
        await db.commit()
    driver.post(f"/trips/{trip_id}/gps-ping", json=at(north)).raise_for_status()


async def run_for(trip_id: str, minutes: int) -> None:
    started = datetime.now(timezone.utc) - timedelta(minutes=minutes, seconds=-25)
    await put(trip_id, started_at=started)


async def pair() -> tuple[uuid.UUID, httpx.Client, uuid.UUID, httpx.Client]:
    driver_id, driver = await person(UserRole.DRIVER, "Tài Xế Giờ")
    rider_id, rider = await person(UserRole.RIDER, "Khách Giờ")
    driver.post("/drivers/me/online", json=at(0)).raise_for_status()
    offers(driver)
    return driver_id, driver, rider_id, rider


HIRE_TS = Path(__file__).resolve().parents[3] / "packages/mobile/src/hire.ts"
BILL = (
    "const {hireBill} = await import(process.argv[1]); const t = JSON.parse(process.argv[2]);"
    "console.log(JSON.stringify(hireBill(t.hire, Math.ceil(t.hire.elapsed_seconds / 60), "
    "Number(t.waiting_fee))));"
)


def shown_total(trip: dict) -> int:
    """Chạy đúng hàm mà hai app dùng để hiện số tạm tính."""
    seen = json.dumps({"hire": trip["hire"], "waiting_fee": trip["waiting_fee"]})
    out = subprocess.run(
        ["node", "--input-type=module", "-e", BILL, HIRE_TS.as_uri(), seen],
        capture_output=True,
        text=True,
        check=True,
    )
    return int(json.loads(out.stdout)["total"])


async def accept(driver: httpx.Client, trip_id: str) -> dict:
    await call(trip_id)
    offer = wait_offer(driver, trip_id)
    if not offer:
        raise RuntimeError("Không mời được tài xế")
    driver.post(f"/matching/trips/{trip_id}/accept").raise_for_status()
    return offer


def arrive(driver: httpx.Client, trip_id: str) -> None:
    driver.post(f"/trips/{trip_id}/gps-ping", json=at(0)).raise_for_status()
    driver.post(f"/trips/{trip_id}/arrived", json=at(0)).raise_for_status()


def meet(driver: httpx.Client, rider: httpx.Client, trip_id: str) -> None:
    code = driver.get(f"/trips/{trip_id}/meet-code").json()["qr_token"]
    rider.post(f"/trips/{trip_id}/verify-qr", json={"qr_token": code}).raise_for_status()


def scan(driver: httpx.Client, rider: httpx.Client, trip_id: str) -> httpx.Response:
    meet(driver, rider, trip_id)
    return handover.submit(driver, trip_id, "pickup")


async def ledger(trip_id: str) -> dict[str, int]:
    async with SessionFactory() as db:
        rows = await db.execute(
            select(WalletTransaction.type, func.sum(WalletTransaction.amount), func.count())
            .where(WalletTransaction.trip_id == uuid.UUID(trip_id))
            .group_by(WalletTransaction.type)
        )
        out = {t.value: int(total) for t, total, _ in rows}
        out["escrow"] = int(
            await db.scalar(
                select(func.coalesce(func.sum(EscrowTransaction.amount), 0)).where(
                    EscrowTransaction.trip_id == uuid.UUID(trip_id)
                )
            )
            or 0
        )
        return out


def twice(call) -> list[httpx.Response]:
    if engine.dialect.name == "sqlite":
        return [call(), call()]
    with ThreadPoolExecutor(2) as pool:
        return [f.result() for f in [pool.submit(call), pool.submit(call)]]


async def prepare() -> None:
    async with SessionFactory() as db:
        db.add(PeakPeriod(label="Thử giờ thuê", start_at=on(5, 9), end_at=on(5, 12), active=True))
        db.add(Promotion(code=GIO50, title="Giảm 50", amount_off=Decimal("50000")))
        db.add(Promotion(code=GIO10, title="Giảm 10%", percent_off=10))
        db.add(
            Promotion(code=GIOKM, title="Từ 5 km", amount_off=Decimal("50000"), min_distance_km=5)
        )
        await db.commit()


async def prices_and_refusals() -> None:
    public = httpx.Client(base_url=BASE + "/api/v1/rider")
    for name, when, table, extra in (
        ("ban ngày", on(1, 10), NORMAL, 1500),
        ("ban đêm", on(1, 23), NIGHT, 1800),
        ("cao điểm", on(5, 10), PEAK, 2025),
    ):
        body = public.get("/pricing/hourly", params={"at": when.isoformat()}).json()
        check(
            f"Bốn gói {name} đúng từng đồng",
            {p["minutes"]: int(p["price"]) for p in body["packages"]} == table
            and int(body["overtime_per_minute"]) == extra,
            body,
        )
    _, rider = await person(UserRole.RIDER, "Khách Từ Chối")
    day = on(1, 10)
    refused("Gói 3 giờ không có", hire(rider, day, 180), "Gói giờ này không có")
    refused("Kết thúc cách 21 km thì gợi ý Lái hộ", hire(rider, day, end=21), "Lái hộ")
    refused("Mã có điều kiện km không dùng được", hire(rider, day, promo_code=GIOKM), "theo km")
    refused("Ghi chú dài quá 300 chữ", hire(rider, day, hourly={"minutes": 240, "note": "a" * 301}))
    both = charge(rider, on(1, 21), top={"hourly": {"minutes": 240}})
    refused("Không đặt hai dịch vụ một lúc", both, "một dịch vụ")
    near = hire(rider, day, end=19)
    check("Kết thúc cách 19 km thì được", near.status_code == 201, near.text[:200])
    shown = rider.post("/promotions/check", json={"code": GIO50, "fare": "450000", "hourly": True})
    check("Thử mã cho gói giờ", int(shown.json()["discount"]) == 50000, shown.text[:200])
    seen = near.json()["trip"]
    check(
        "Chuyến thuê giờ không có quãng đường, đủ gói và giá",
        seen["service"] == "hourly"
        and seen["distance_km"] is None
        and Decimal(seen["estimated_fare"]) == 450000
        and seen["hire"]["minutes"] == 240
        and not seen["hire"]["running"],
        seen,
    )


async def one_hire(
    name: str, when: datetime, extra: int, fare: int, payout: int, promo: int = 0, code: str = GIO50
) -> None:
    driver_id, driver, _, rider = await pair()
    body = hire(rider, when, **({"promo_code": code} if promo else {}))
    body.raise_for_status()
    trip_id = body.json()["trip"]["id"]
    offer = await accept(driver, trip_id)
    check(
        f"{name}: tài xế thấy gói, giờ hẹn, nơi kết thúc trước khi nhận",
        offer["hire_minutes"] == 240 and offer["scheduled_at"] and offer["dropoff"]["address"],
        offer,
    )
    arrive(driver, trip_id)
    scan(driver, rider, trip_id).raise_for_status()
    await run_for(trip_id, 240 + extra)
    page = rider.get(f"/trips/{trip_id}").json()
    live = page["hire"]
    check(
        f"{name}: đồng hồ trên app đúng",
        live["running"] and live["overtime_minutes"] == min(extra, 240),
        live,
    )
    check(f"{name}: số tạm tính trên app là {fare}đ", shown_total(page) == fare, shown_total(page))
    due = twice(lambda: driver.post(f"/trips/{trip_id}/payment-due", json=at(0)))
    amounts = {r.json().get("amount_due") for r in due}
    check(f"{name}: khách trả {fare - promo}đ", amounts == {str(fare - promo)}, amounts)
    off = {r.json().get("due_discount") for r in due}
    check(
        f"{name}: màn trả tiền nói rõ đã giảm {promo}đ", off in ({str(promo)}, {f"{promo}.00"}), off
    )
    once = key()
    done = twice(
        lambda: driver.post(f"/trips/{trip_id}/complete", json=at(0), headers=once)
    ) + twice(lambda: driver.post(f"/trips/{trip_id}/complete", json=at(0), headers=key()))
    check(
        f"{name}: bấm kết thúc nhiều lần vẫn một kết quả",
        all(r.status_code in (200, 409) for r in done) and any(r.status_code == 200 for r in done),
        [r.status_code for r in done],
    )
    row, money = await trip_row(trip_id), await ledger(trip_id)
    check(
        f"{name}: cước {fare}đ, tài xế {payout}đ",
        (int(row.final_fare), int(row.driver_payout)) == (fare, payout),
        (row.final_fare, row.driver_payout),
    )
    check(
        f"{name}: ví ghi đúng một lần",
        money["trip_payout"] + money["escrow"] == payout
        and money["cash_collected"] == fare - promo,
        money,
    )
    check(f"{name}: không có lỗi lệch tuyến", (await profile_of(driver_id)).fraud_strikes == 0)
    driver.post("/drivers/me/offline")


async def hires() -> None:
    day, night, peak = on(1, 10), on(1, 23), on(5, 10)
    await one_hire("Đúng 4 giờ", day, 0, 450000, 360000)
    await one_hire("Quá 1 phút", day, 1, 452000, 361900)
    await one_hire("Quá 37 phút", day, 37, 506000, 415900)
    await one_hire("Quá 300 phút", day, 300, 810000, 720000)
    await one_hire("Đêm, quá 37 phút", night, 37, 607000, 498920)
    await one_hire("Cao điểm, quá 37 phút", peak, 37, 683000, 561385)
    await one_hire("Mã 50.000đ, quá 37 phút", day, 37, 506000, 415900, promo=50000)
    await one_hire("Mã 10%, quá 37 phút", day, 37, 506000, 415900, promo=51000, code=GIO10)


async def clock_and_notices() -> None:
    driver_id, driver, rider_id, rider = await pair()
    trip_id = hire(rider, on(1, 10), end=5).json()["trip"]["id"]
    await accept(driver, trip_id)
    arrive(driver, trip_id)
    scan(driver, rider, trip_id).raise_for_status()
    far = driver.post(f"/trips/{trip_id}/payment-due", json=at(0))
    refused("Kết thúc sai chỗ thì phải nói lý do", far, "far_from_dropoff")

    redis = get_redis()
    await redis.set("trips:hire_sweep", "1", ex=60)
    told: list[tuple[uuid.UUID, str]] = []

    async def catch(db, user_id, *, title, body, data=None):
        told.append((user_id, title))

    real, notifications.push_soon = notifications.push_soon, catch

    async def sweep() -> int:
        async with SessionFactory() as db:
            return await hourly.sweep_notices(db)

    try:
        await run_for(trip_id, 200)
        await asyncio.gather(sweep(), sweep())
        check("Còn 40 phút thì chưa báo", told == [], told)
        await run_for(trip_id, 226)
        await asyncio.gather(*(sweep() for _ in range(4)))
        await sweep()
        check(
            "Còn 15 phút: khách và tài xế mỗi người đúng một thông báo",
            sorted(map(str, (u for u, _ in told))) == sorted(map(str, (rider_id, driver_id)))
            and all("là hết gói 4 giờ" in t for _, t in told),
            told,
        )
        told.clear()
        await run_for(trip_id, 242)
        await asyncio.gather(*(sweep() for _ in range(4)))
        await sweep()
        check(
            "Hết gói: mỗi người đúng một thông báo",
            len(told) == 2 and all(t == "Đã hết gói 4 giờ" for _, t in told),
            told,
        )
    finally:
        notifications.push_soon = real
    await put(trip_id, hire_notice=0)
    await redis.delete("trips:hire_sweep")
    for _ in range(30):
        if (await trip_row(trip_id)).hire_notice == 2:
            break
        await asyncio.sleep(1)
    check("Máy chủ tự quét và báo", (await trip_row(trip_id)).hire_notice == 2)

    await drive(driver, trip_id, 4.5)
    _, other = await person(UserRole.RIDER, "Khách Sau")
    next_id = book(other, 5, 8)
    check(
        "Đang chạy theo giờ thì không mời nối chuyến",
        wait_offer(driver, next_id, seconds=7) is None,
    )
    other.post(f"/trips/{next_id}/cancel", json={"reason": "thử"}, headers=key())
    async with SessionFactory() as db:
        seen = next(
            d
            for d in (await fleet.snapshot(db, redis)).drivers
            if str(d.driver_id) == str(driver_id)
        )
    check("Xe đứng lâu không thành mất tín hiệu", bool(seen.trip and seen.trip.parked), seen)
    url = rider.post(f"/trips/{trip_id}/share-link").json()["url"]
    public = httpx.get(f"{BASE}/api/v1/public/track/{url.rsplit('/', 1)[1]}").json()
    check(
        "Trang theo dõi đọc đúng",
        public["dropoff_label"] == "Nơi kết thúc" and "4 giờ" in public["status_label"],
        public,
    )

    await drive(driver, trip_id, 5)
    await run_for(trip_id, 241)
    first = driver.post(f"/trips/{trip_id}/payment-due", json=at(5)).json()
    await run_for(trip_id, 260)
    held = driver.get(f"/trips/{trip_id}").json()
    check(
        "Đã tới nơi thì đồng hồ dừng",
        first["amount_due"] == held["amount_due"] == "452000" and not held["hire"]["running"],
        (first["amount_due"], held["hire"]),
    )
    back = twice(lambda: driver.request("DELETE", f"/trips/{trip_id}/payment-due"))
    check(
        "Chạy tiếp thì đồng hồ chạy lại",
        all(r.status_code == 200 and r.json()["hire"]["running"] for r in back),
        [r.text[:100] for r in back],
    )
    await run_for(trip_id, 277)
    again = driver.post(f"/trips/{trip_id}/payment-due", json=at(5)).json()
    check("Tính lại sau khi chạy tiếp", again["amount_due"] == "506000", again["amount_due"])
    driver.post(f"/trips/{trip_id}/complete", json=at(5), headers=key()).raise_for_status()
    done = rider.get(f"/trips/{trip_id}").json()
    check(
        "Xem lại chuyến cũ vẫn thấy đúng giờ vượt",
        done["hire"]["overtime_minutes"] == 37 and int(done["hire"]["overtime_fee"]) == 55500,
        done["hire"],
    )
    driver.post("/drivers/me/offline")


async def overnight_refusals() -> None:
    _, rider = await person(UserRole.RIDER, "Khách Đêm")
    night = on(1, 21)
    refused("Trước 20 giờ không nhận", charge(rider, on(1, 19)), "20 giờ tối")
    refused("Sau 2 giờ sáng không nhận", charge(rider, on(1, 2)), "20 giờ tối")
    refused("Thiếu chỗ để chìa khoá", charge(rider, night, key_spot="  a "), "chìa khoá")
    refused("Chỗ để chìa quá dài", charge(rider, night, key_spot="a" * 201))
    refused("Đăng kiểm không đi qua đêm", charge(rider, night, type="inspection"), "sạc điện")
    refused("Không dùng mã giảm", charge(rider, night, top={"promo_code": GIO50}))
    for north, want in ((3, 199000), (6, None)):
        quote = rider.post(
            "/pricing/errand-estimate",
            json={
                "pickup": at(0),
                "stop": at(north),
                "requested_at": night.isoformat(),
                "overnight": True,
            },
        ).json()
        km = Decimal(quote["distance_km"])
        want = want or int(199000 + (km - 10) * 10000 + 500) // 1000 * 1000
        check(
            f"Sạc qua đêm {km} km giá {want}đ, không phí chờ",
            Decimal(quote["breakdown"]["final_fare"]) == want
            and int(quote["wait_fee_per_minute"]) == 0
            and quote["available"],
            quote,
        )
    late = charge(rider, on(2, 1))
    check("1 giờ sáng vẫn nhận", late.status_code == 201, late.text[:200])
    rider.post(f"/trips/{late.json()['trip']['id']}/cancel", json={"reason": "x"}, headers=key())


async def overnight() -> None:
    _, driver, _, rider = await pair()
    account = {"bank_bin": "970436", "account_no": "0123456789", "account_name": "TAI XE GIO"}
    driver.put("/drivers/me/bank-account", json=account)
    trip_id = charge(rider, on(1, 21)).json()["trip"]["id"]
    offer = await accept(driver, trip_id)
    check(
        "Lời mời ghi sạc qua đêm, không lộ chỗ để chìa",
        offer["errand_overnight"] and "Hộp thư" not in str(offer),
        offer,
    )
    seen = driver.get(f"/trips/{trip_id}").json()
    check("Tài xế đã nhận thì thấy chỗ để chìa", seen["key_spot"] == "Hộp thư cạnh cổng")
    check("Chưa gặp thì chưa đòi tiền", seen["amount_due"] is None)
    refused(
        "Chưa tới nơi thì chưa thu trước", driver.post(f"/trips/{trip_id}/prepaid", headers=key())
    )
    arrive(driver, trip_id)
    early = [c.get(f"/trips/{trip_id}").json()["amount_due"] for c in (rider, driver)]
    check("Chưa quét mã thì chưa hiện số tiền", early == [None, None], early)
    refused(
        "Chưa quét mã thì chưa thu được tiền",
        driver.post(f"/trips/{trip_id}/prepaid", headers=key()),
        "đúng mã",
    )
    await put(trip_id, driver_arrived_at=datetime.now(timezone.utc) - timedelta(minutes=50))
    meet(driver, rider, trip_id)
    due = [c.get(f"/trips/{trip_id}").json()["amount_due"] for c in (rider, driver)]
    check("Lúc giao xe hai bên cùng thấy 199000đ", due == ["199000", "199000"], due)
    pay = rider.get(f"/trips/{trip_id}/transfer").json()
    check("Có mã chuyển khoản đúng số tiền", pay["available"] and pay["amount"] == "199000", pay)
    handover.submit(driver, trip_id, "pickup").raise_for_status()
    held = driver.get(f"/trips/{trip_id}").json()["status"]
    check("Đủ ảnh mà chưa trả tiền thì chưa đi", held == "driver_arriving", held)
    check("Khách không tự bấm đã trả", rider.post(f"/trips/{trip_id}/prepaid").status_code == 403)
    paid = twice(lambda: driver.post(f"/trips/{trip_id}/prepaid", headers=key()))
    check(
        "Bấm đã nhận tiền hai lần không lỗi",
        all(r.status_code == 200 and r.json()["amount_due"] is None for r in paid)
        and len({r.json()["prepaid_at"][:26] for r in paid}) == 1,
        [r.text[:150] for r in paid],
    )
    went = driver.get(f"/trips/{trip_id}").json()["status"]
    check("Nhận tiền xong là chuyến tự chạy", went == "in_progress", went)
    await drive(driver, trip_id, 3)
    driver.post(f"/trips/{trip_id}/errand/arrived", json=at(3)).raise_for_status()
    await put(trip_id, errand_arrived_at=datetime.now(timezone.utc) - timedelta(minutes=300))
    driver.post(f"/trips/{trip_id}/errand/done", json=at(3)).raise_for_status()
    await drive(driver, trip_id, 0)
    refused(
        "Đã trả trước thì không hỏi tiền lần nữa",
        driver.post(f"/trips/{trip_id}/payment-due", json=at(0)),
        "trả trước",
    )
    end = lambda: driver.post(f"/trips/{trip_id}/complete", json=at(0), headers=key())  # noqa: E731
    refused("Chưa chụp ảnh trả xe thì chưa xong", end(), "Chụp ảnh")
    few = handover.submit(driver, trip_id, "dropoff", 1)
    refused("Một ảnh là chưa đủ", few, "2 ảnh")
    handover.submit(driver, trip_id, "dropoff", 2).raise_for_status()
    mine = {h["phase"] for h in driver.get(f"/trips/{trip_id}/handover").json()}
    check("Chưa xong chuyến thì tài xế còn xem lại được ảnh vừa chụp", "dropoff" in mine, mine)
    codes = [r.status_code for r in twice(end)]
    row, money = await trip_row(trip_id), await ledger(trip_id)
    check("Xong chuyến, không bước thu tiền", 200 in codes, codes)
    check(
        "Cước đúng 199000đ dù chờ lâu ở cả hai đầu",
        int(row.final_fare) == 199000 and int(row.driver_payout) == 159200,
        (row.final_fare, row.driver_payout),
    )
    check(
        "Ví giống chuyến thường cùng giá",
        money["cash_collected"] == 199000 and money["trip_payout"] + money["escrow"] == 159200,
        money,
    )
    photos = [
        {h["phase"] for h in c.get(f"/trips/{trip_id}/handover").json()} for c in (driver, rider)
    ]
    check(
        "Xong chuyến tài xế hết mở được ảnh chỗ để chìa, khách vẫn mở được",
        photos == [{"pickup"}, {"pickup", "dropoff"}],
        photos,
    )
    check("Tài xế hết thấy chỗ để chìa", driver.get(f"/trips/{trip_id}").json()["key_spot"] is None)
    check("Khách vẫn thấy", rider.get(f"/trips/{trip_id}").json()["key_spot"] is not None)
    check(
        "Xong rồi không hiện mã trả tiền",
        not rider.get(f"/trips/{trip_id}/transfer").json()["available"],
    )
    driver.post("/drivers/me/offline")


async def cancel_after_prepay() -> None:
    for name, running, who in (
        ("Khách huỷ", False, "rider"),
        ("Tài xế huỷ", False, "driver"),
        ("Tài xế huỷ giữa đường", True, "driver"),
    ):
        _, driver, _, rider = await pair()
        trip_id = charge(rider, on(1, 21)).json()["trip"]["id"]
        await accept(driver, trip_id)
        arrive(driver, trip_id)
        (scan if running else meet)(driver, rider, trip_id)
        driver.post(f"/trips/{trip_id}/prepaid", headers=key()).raise_for_status()
        client = rider if who == "rider" else driver
        r = client.post(f"/trips/{trip_id}/cancel", json={"reason": "bận"}, headers=key())
        async with SessionFactory() as db:
            tickets = list(
                await db.scalars(
                    select(SupportTicket).where(SupportTicket.trip_id == uuid.UUID(trip_id))
                )
            )
        check(
            f"{name} sau khi trả trước: có đúng một phiếu theo dõi tiền",
            r.status_code == 200
            and r.json()["status"].startswith("cancelled")
            and len(tickets) == 1
            and tickets[0].subject == "Chuyến đã trả trước 199.000đ bị huỷ"
            and tickets[0].priority.value == "high",
            (r.text[:200], [t.subject for t in tickets]),
        )
        await by_goan(name, tickets[0])
        check(f"{name}: ví không đổi", set(await ledger(trip_id)) == {"escrow"})
        driver.post("/drivers/me/offline")


async def by_goan(name: str, ticket: SupportTicket) -> None:
    async with SessionFactory() as db:
        said = list(
            await db.scalars(
                select(Message).where(Message.conversation_id == ticket.conversation_id)
            )
        )
        made = await db.scalar(
            select(TicketEvent.payload).where(
                TicketEvent.ticket_id == ticket.id, TicketEvent.event_type == "created"
            )
        )
    check(
        f"{name}: phiếu do hệ thống viết, không đứng tên khách, không ghi là đã trừ ví",
        len(said) == 1
        and said[0].kind.value == "system"
        and said[0].sender_user_id is None
        and said[0].sender_staff_id is None
        and (made["follow_up"], made["by_system"]) == (True, False),
        (said, made),
    )


async def cancel_before_prepay() -> None:
    for name, who, met in (
        ("Khách huỷ lúc đang hiện số tiền", "rider", True),
        ("Tài xế huỷ lúc đang hiện số tiền", "driver", True),
        ("Khách huỷ khi tài xế chưa tới", "rider", False),
    ):
        _, driver, _, rider = await pair()
        trip_id = charge(rider, on(1, 21)).json()["trip"]["id"]
        await accept(driver, trip_id)
        if met:
            arrive(driver, trip_id)
            meet(driver, rider, trip_id)
        client = rider if who == "rider" else driver
        r = client.post(f"/trips/{trip_id}/cancel", json={"reason": "bận"}, headers=key())
        async with SessionFactory() as db:
            mine = SupportTicket.trip_id == uuid.UUID(trip_id)
            tickets = list(await db.scalars(select(SupportTicket).where(mine)))
        subjects = [t.subject for t in tickets]
        check(f"{name}: thẻ màn hình khoá cất đi", await card_of(trip_id) == {})
        want = ["Chuyến huỷ lúc đang chờ trả 199.000đ"] if met else []
        check(
            f"{name}: {'có một phiếu hỏi lại hai bên' if met else 'không mở phiếu'}",
            r.status_code == 200 and subjects == want,
            (r.text[:200], subjects),
        )
        if tickets:
            await by_goan(name, tickets[0])
        driver.post("/drivers/me/offline")


async def invited(trip_id: str) -> set[str]:
    return set(await get_redis().smembers(TRIP_OFFER_KEY.format(trip_id=trip_id)))


async def old_apps() -> None:
    redis = get_redis()
    old_id, old = await person(UserRole.DRIVER, "App Cũ")
    new_id, new = await person(UserRole.DRIVER, "App Mới")
    _, rider = await person(UserRole.RIDER, "Khách Giờ")
    for driver, north, hourly_app in ((old, 0, False), (new, 1, True)):
        driver.post("/drivers/me/online", json=at(north)).raise_for_status()
        offers(driver, hourly=hourly_app)
    for name, made in (
        ("Thuê giờ", hire(rider, on(1, 10))),
        ("Sạc qua đêm", charge(rider, on(1, 21))),
    ):
        trip_id = made.json()["trip"]["id"]
        await call(trip_id)
        who = await invited(trip_id)
        check(
            f"{name}: mời ngay người có app mới dù đứng xa hơn, không mời app cũ",
            who == {str(new_id)},
            who,
        )
        await redis.sadd(TRIP_OFFER_KEY.format(trip_id=trip_id), str(old_id))
        check(f"{name}: app cũ không thấy lời mời", trip_id not in offers(old, hourly=False))
        check(f"{name}: app mới thấy", trip_id in offers(new))
        r = old.post(f"/matching/trips/{trip_id}/accept")
        refused(f"{name}: app cũ bấm nhận thì bị từ chối rõ lý do", r, "bản cũ")
        async with SessionFactory() as db:
            near = await ops_desk.trip_nearby_drivers(uuid.UUID(trip_id), db, redis, None)
            marks = {d.driver_id: d.old_app for d in near}
            check(
                f"{name}: tổng đài thấy ai dùng app cũ",
                marks.get(old_id) is True and marks.get(new_id) is False,
                marks,
            )
            trip = await db.get_one(Trip, uuid.UUID(trip_id))
            try:
                await matching.assign_driver_manually(db, redis, trip, old_id, old_id, "thử gán")
                said = "gán được"
            except ConflictError as exc:
                said = exc.message
            await db.rollback()
        check(f"{name}: gán tay cho app cũ bị từ chối rõ lý do", "bản cũ" in said, said)
        offers(new, hourly=False)
        r = new.post(f"/matching/trips/{trip_id}/accept")
        refused(f"{name}: quay về app cũ là hết nhận được", r, "bản cũ")
        offers(new)
        r = new.post(f"/matching/trips/{trip_id}/accept")
        check(f"{name}: app mới nhận được", r.status_code == 200, r.text[:200])
        rider.post(f"/trips/{trip_id}/cancel", json={"reason": "thử"}, headers=key())

    trip_id = hire(rider, on(1, 10)).json()["trip"]["id"]
    pool, settings.MATCHING_CANDIDATE_POOL = settings.MATCHING_CANDIDATE_POOL, 1
    async with SessionFactory() as db:
        trip = await db.get_one(Trip, uuid.UUID(trip_id))
        found = await matching.find_nearby_drivers(
            db, redis, lat=trip.pickup_lat, lng=trip.pickup_lng, for_trip=trip
        )
    settings.MATCHING_CANDIDATE_POOL = pool
    check(
        "Nhiều app cũ đứng gần cũng không che mất app mới",
        new_id in {d.driver_id for d in found},
        found,
    )
    new.post("/drivers/me/offline")
    await put(trip_id, scheduled_at=datetime.now(timezone.utc) + timedelta(minutes=10))
    async with SessionFactory() as db:
        await trips_service.dispatch_due_scheduled(db, redis)
    early = (await trip_row(trip_id)).status
    check("Chưa tới giờ hẹn mà chỉ có app cũ thì chờ", early is TripStatus.REQUESTED, early)
    await call(trip_id)
    check("Chỉ có app cũ thì không tính là đã mời ai", await invited(trip_id) == set())
    new.post("/drivers/me/online", json=at(1)).raise_for_status()
    got = wait_offer(new, trip_id, seconds=12)
    check("App mới vào ca thì được mời ở đợt kế", bool(got))
    rider.post(f"/trips/{trip_id}/cancel", json={"reason": "thử"}, headers=key())
    new.post("/drivers/me/offline")

    day = charge(rider, on(1, 10), overnight=False, key_spot=None).json()["trip"]["id"]
    await call(day)
    for name, trip_id in (("việc ban ngày", day), ("chuyến lái về", "")):
        if not trip_id:
            old.post("/drivers/me/online", json=at(0)).raise_for_status()
            trip_id = book(rider, 0, 5)
        seen = None
        for _ in range(20):
            seen = offers(old, hourly=False).get(trip_id)
            if seen:
                break
            await asyncio.sleep(0.4)
        r = old.post(f"/matching/trips/{trip_id}/accept")
        check(f"App cũ vẫn nhận {name}", bool(seen) and r.status_code == 200, r.text[:200])
        old.post(f"/trips/{trip_id}/cancel", json={"reason": "thử"}, headers=key())
        rider.post(f"/trips/{trip_id}/cancel", json={"reason": "thử"}, headers=key())
    old.post("/drivers/me/offline")

    _, driver, _, first = await pair()
    ride = book(first, 0, 5)
    wait_offer(driver, ride)
    driver.post(f"/matching/trips/{ride}/accept").raise_for_status()
    arrive(driver, ride)
    scan(driver, first, ride).raise_for_status()
    await drive(driver, ride, 4.5)
    trip_id = hire(rider, on(1, 10), pickup=at(5), dropoff=at(5)).json()["trip"]["id"]
    await put(trip_id, status=TripStatus.MATCHING, requested_at=datetime.now(timezone.utc))
    for hourly_app in (False, True):
        offers(driver, hourly=hourly_app)
        async with SessionFactory() as db:
            trip = await db.get_one(Trip, uuid.UUID(trip_id))
            found = await matching.find_chain_drivers(db, redis, trip)
        check(
            f"Nối thuê giờ sau chuyến đang chạy: app {'mới được' if hourly_app else 'cũ không'} mời",
            bool(found) is hourly_app,
            found,
        )
    rider.post(f"/trips/{trip_id}/cancel", json={"reason": "thử"}, headers=key())
    await drive(driver, ride, 5)
    driver.post(f"/trips/{ride}/payment-due", json=at(5))
    driver.post(f"/trips/{ride}/complete", json=at(5), headers=key()).raise_for_status()
    driver.post("/drivers/me/offline")


def money(amount: int) -> str:
    return f"{amount:,}đ".replace(",", ".")


async def card_of(trip_id: str) -> dict:
    async with SessionFactory() as db:
        trip = await db.get_one(Trip, uuid.UUID(trip_id))
        return await live_card._scene(db, trip, datetime.now(timezone.utc).timestamp()) or {}


async def waiting_at_pickup() -> None:
    public = httpx.Client(base_url=BASE + "/api/v1/rider")
    told = public.get("/pricing/hourly").json()
    for waited, fee, total in ((9, 0, 280000), (40, 60000, 340000), (90, 120000, 400000)):
        _, driver, _, rider = await pair()
        trip_id = hire(rider, on(1, 10), 120).json()["trip"]["id"]
        await accept(driver, trip_id)
        arrive(driver, trip_id)
        since = datetime.now(timezone.utc) - timedelta(minutes=waited, seconds=5)
        await put(trip_id, driver_arrived_at=since)
        told_on_card = (await card_of(trip_id))["text"]
        want = f"phí chờ {money(fee)}" if fee else "Miễn phí chờ 10 phút đầu"
        check(
            f"Chờ {waited} phút: thẻ màn hình khoá nói đúng phí", want in told_on_card, told_on_card
        )
        scan(driver, rider, trip_id).raise_for_status()
        seen = rider.get(f"/trips/{trip_id}").json()
        billed = min(max(waited - told["wait_free_minutes"], 0), told["wait_max_minutes"])
        check(
            f"Chờ {waited} phút: phí {fee}đ thành dòng riêng, đúng cách tính đã báo lúc đặt",
            Decimal(seen["waiting_fee"]) == fee == billed * Decimal(told["wait_fee_per_minute"])
            and int(seen["hire"]["price"]) == 280000
            and shown_total(seen) == total,
            (seen["waiting_fee"], told),
        )
        async with SessionFactory() as db:
            row = await db.get_one(Trip, uuid.UUID(trip_id))
            desk = (await ops_desk._trips_out(db, [row]))[0]
        check(f"Chờ {waited} phút: Console cũng có dòng này", desk.waiting_fee == fee, desk)
        due = driver.post(f"/trips/{trip_id}/payment-due", json=at(0)).json()["amount_due"]
        check(f"Chờ {waited} phút, gói 2 giờ: khách trả {total}đ", due == str(total), due)
        shown = (await card_of(trip_id))["text"]
        check(f"Chờ {waited} phút: thẻ màn hình khoá đòi cùng số", money(total) in shown, shown)
        driver.post(f"/trips/{trip_id}/complete", json=at(0), headers=key()).raise_for_status()
        driver.post("/drivers/me/offline")


async def hires_count() -> None:
    owner_id, _ = await person(UserRole.DRIVER, "Người Đưa Mã")
    driver_id, driver, rider_id, rider = await pair()
    token = uuid.uuid4().hex[:12]
    async with SessionFactory() as db:
        db.add(
            Partner(
                type=PartnerType.RESTAURANT,
                name="Quán thử",
                qr_code_token=token,
                created_by_driver_id=owner_id,
            )
        )
        await db.commit()
    made = hire(rider, on(1, 10), restaurant_partner_qr_token=token)
    trip_id = made.json()["trip"]["id"]
    await accept(driver, trip_id)
    arrive(driver, trip_id)
    scan(driver, rider, trip_id).raise_for_status()
    await run_for(trip_id, 30)
    driver.post(f"/trips/{trip_id}/payment-due", json=at(0)).raise_for_status()
    driver.post(f"/trips/{trip_id}/complete", json=at(0), headers=key()).raise_for_status()
    row = await trip_row(trip_id)
    async with SessionFactory() as db:
        bonus = await db.scalar(
            select(func.sum(WalletTransaction.amount)).where(
                WalletTransaction.trip_id == row.id, WalletTransaction.driver_id == owner_id
            )
        )
        rank = await loyalty.rank_of(db, rider_id)
        period = incentives.day_period(datetime.now(timezone.utc))
        counted = await incentives.count_trips(db, driver_id, period)
    check(f"Gói giờ chạy {row.distance_km} km: người đưa mã được 13.500đ", bonus == 13500, bonus)
    check("Gói giờ tính một chuyến vào hạng khách", rank.trips == 1, rank)
    check("Gói giờ tính một chuyến vào thưởng tài xế", counted == 1, counted)
    zero = Decimal("0")
    real = [promotions._is_real_trip(row, zero, m) for m in (1, 30)]
    check(
        "Gói giờ là chuyến thật với mã giới thiệu khi chạy từ 5 phút", real == [False, True], real
    )
    await put(trip_id, duration_minutes=1)
    async with SessionFactory() as db:
        brief = (await loyalty.rank_of(db, rider_id)).trips
        brief += await incentives.count_trips(db, driver_id, period)
        brief += await driver_points.pay_owner_bonus(
            db, await db.get(Trip, row.id), partner_commission=zero
        )
    check("Gói giờ kết thúc ngay không được tính thưởng, hạng", brief == 0, brief)
    driver.post("/drivers/me/offline")


async def online_hours() -> None:
    start = datetime.now(timezone.utc) + timedelta(days=400)
    rider_id, _ = await person(UserRole.RIDER, "Khách Giờ")
    made: list = []
    who: dict[str, uuid.UUID] = {}

    async def shift(name: str, hours: float, hired: float = 0, running: bool = False) -> None:
        who[name], _ = await person(UserRole.DRIVER, name)
        end = start + timedelta(hours=hours)
        made.append(DriverOnlineSession(driver_id=who[name], started_at=start, ended_at=end))
        if name == "rảnh":
            return
        began = end - timedelta(hours=hired or 0.5)
        trip = Trip(
            rider_id=rider_id,
            driver_id=who[name],
            pickup_lat=16.0,
            pickup_lng=108.0,
            service="hourly" if hired else "ride",
            status=TripStatus.IN_PROGRESS if running else TripStatus.COMPLETED,
            started_at=began,
            completed_at=None if running else end,
        )
        made.append(trip)

    for n in range(6):
        await shift(f"thường {n}", 1)
    await shift("gói 10 giờ", 10.5, 10)
    await shift("đang thuê", 9, 8.75, running=True)
    await shift("rảnh", 12)
    await shift("rảnh 6 giờ rồi thuê", 12, 6)
    for n in range(12):
        await shift(f"chỉ thuê {n}", 2.05, 2)
    async with SessionFactory() as db:
        db.add_all(made)
        await db.commit()
        try:
            flagged = {
                f.driver_id
                for f in await fraud_service.scan_off_app_payment_signals(db, since=start)
            }
        finally:
            for item in made:
                await db.delete(item)
            await db.execute(
                delete(FraudReviewQueue).where(FraudReviewQueue.driver_id.in_(who.values()))
            )
            await db.commit()
    names = {name for name, driver_id in who.items() if driver_id in flagged}
    check(
        "Giờ đang thuê không bị coi là online bất thường",
        names == {"rảnh", "rảnh 6 giờ rồi thuê"},
        names,
    )


async def after_a_ride() -> None:
    driver_id, driver, _, rider = await pair()
    ride = book(rider, 0, 5)
    wait_offer(driver, ride)
    driver.post(f"/matching/trips/{ride}/accept").raise_for_status()
    arrive(driver, ride)
    scan(driver, rider, ride).raise_for_status()
    top = {"rebook_trip_id": ride, "pickup": at(5), "dropoff": at(5)}
    early = charge(rider, on(1, 21), top=top)
    refused("Chuyến chưa tới nơi thì chưa gọi lại được tài xế", early)
    await drive(driver, ride, 5)
    driver.post(f"/trips/{ride}/payment-due", json=at(5)).raise_for_status()
    other = (await person(UserRole.RIDER, "Người Lạ"))[1]
    refused("Không dùng chuyến của người khác", charge(other, on(1, 21), top=top))
    hour = datetime.now(VN).hour
    tonight = hour >= 20 or hour < 2
    made = charge(rider, None if tonight else on(1, 21), top=top)
    check("Đang trả tiền chuyến về thì đặt sạc đêm được", made.status_code == 201, made.text[:200])
    row = await trip_row(made.json()["trip"]["id"])
    check("Mời đúng tài xế vừa chạy trước", row.preferred_driver_id == driver_id)
    if tonight:
        check("Tối nay thì tài xế đang chạy được mời ngay", bool(wait_offer(driver, str(row.id))))
    busy = (await profile_of(driver_id)).online_status
    check("Tài xế vẫn đang trong chuyến về", busy is OnlineStatus.ON_TRIP, busy)
    driver.post(f"/trips/{ride}/complete", json=at(5), headers=key()).raise_for_status()
    driver.post("/drivers/me/offline")


async def day_errand_same() -> None:
    _, driver, _, rider = await pair()
    body = charge(rider, on(1, 10), overnight=False, key_spot=None)
    body.raise_for_status()
    trip_id = body.json()["trip"]["id"]
    await accept(driver, trip_id)
    arrive(driver, trip_id)
    check(
        "Sạc ban ngày không thu trước", rider.get(f"/trips/{trip_id}").json()["amount_due"] is None
    )
    refused(
        "Ban ngày không có bước trả trước", driver.post(f"/trips/{trip_id}/prepaid", headers=key())
    )
    scan(driver, rider, trip_id).raise_for_status()
    await drive(driver, trip_id, 3)
    driver.post(f"/trips/{trip_id}/errand/arrived", json=at(3)).raise_for_status()
    waited = datetime.now(timezone.utc) - timedelta(minutes=90, seconds=5)
    await put(trip_id, errand_arrived_at=waited)
    driver.post(f"/trips/{trip_id}/errand/done", json=at(3)).raise_for_status()
    await drive(driver, trip_id, 0)
    due = driver.post(f"/trips/{trip_id}/payment-due", json=at(0)).json()["amount_due"]
    check("Sạc ban ngày chờ 90 phút vẫn là 180000đ", due == "180000", due)
    done = driver.post(f"/trips/{trip_id}/complete", json=at(0), headers=key())
    row = await trip_row(trip_id)
    check(
        "Sạc ban ngày kết thúc như cũ, không đòi ảnh trả xe",
        done.status_code == 200
        and row.status is TripStatus.COMPLETED
        and int(row.driver_payout) == 150000,
        (done.text[:200], row.driver_payout),
    )
    driver.post("/drivers/me/offline")


async def booked_for_other() -> None:
    _, driver, _, rider = await pair()
    guest = f"09{uuid.uuid4().int % 10**8:08d}"
    made = hire(rider, on(1, 10), 120, passenger_phone=guest, passenger_name="Ba")
    trip_id = made.json()["trip"]["id"]
    await accept(driver, trip_id)
    pin = (await trip_row(trip_id)).passenger_pin or ""
    enter = lambda code: driver.post(f"/trips/{trip_id}/verify-pin", json={"pin": code})  # noqa: E731
    refused("Đặt hộ: chưa tới nơi thì chưa nhập mã", enter(pin), "điểm đón")
    arrive(driver, trip_id)
    shot = handover.submit(driver, trip_id, "pickup")
    refused("Đặt hộ: chưa nhập mã thì chưa chụp ảnh xe", shot, "4 số")
    refused("Đặt hộ: mã sai", enter("0000" if pin != "0000" else "1111"), "không đúng")
    refused(
        "Đặt hộ: mã sai rồi thì vẫn chưa chụp được",
        handover.submit(driver, trip_id, "pickup"),
        "4 số",
    )
    since = datetime.now(timezone.utc) - timedelta(minutes=40, seconds=5)
    await put(trip_id, driver_arrived_at=since)
    seen = [r.json() for r in twice(lambda: enter(pin))]
    check(
        "Đặt hộ: nhập đúng mã, bấm hai lần vẫn một kết quả, chuyến chưa chạy",
        all(s["status"] == "driver_arriving" and s["qr_verified_at"] for s in seen)
        and len({s["qr_verified_at"][:26] for s in seen}) == 1,
        seen,
    )
    handover.submit(driver, trip_id, "pickup").raise_for_status()
    row = await trip_row(trip_id)
    check(
        "Đặt hộ: đủ ảnh là chạy, phí chờ dừng lúc nhập mã, giờ thuê tính từ lúc chạy",
        row.status is TripStatus.IN_PROGRESS
        and int(row.waiting_fee) == 60000
        and row.started_at is not None
        and row.qr_verified_at is not None
        and row.started_at > row.qr_verified_at,
        (row.status, row.waiting_fee, row.started_at, row.qr_verified_at),
    )
    driver.post(f"/trips/{trip_id}/payment-due", json=at(0)).raise_for_status()
    driver.post(f"/trips/{trip_id}/complete", json=at(0), headers=key()).raise_for_status()
    driver.post("/drivers/me/offline")


async def moved_before_photos() -> None:
    _, driver, _, rider = await pair()
    ride = book(rider, 0, 8)
    wait_offer(driver, ride)
    driver.post(f"/matching/trips/{ride}/accept").raise_for_status()
    arrive(driver, ride)
    meet(driver, rider, ride)
    driver.post(f"/trips/{ride}/gps-ping", json=at(0)).raise_for_status()
    await drive(driver, ride, 6)
    handover.submit(driver, ride, "pickup").raise_for_status()
    await drive(driver, ride, 8)
    driver.post(f"/trips/{ride}/payment-due", json=at(8)).raise_for_status()
    driver.post(f"/trips/{ride}/complete", json=at(8), headers=key()).raise_for_status()
    km = (await trip_row(ride)).distance_km
    check("Lái đi trước khi gửi ảnh: cước vẫn tính đủ 8 km", km and 7.8 < km < 8.3, km)
    driver.post("/drivers/me/offline")


async def main() -> None:
    parts = {
        "gia": prices_and_refusals,
        "thue": hires,
        "dongho": clock_and_notices,
        "tuchoi": overnight_refusals,
        "dem": overnight,
        "huy": cancel_after_prepay,
        "chuatra": cancel_before_prepay,
        "appcu": old_apps,
        "cho": waiting_at_pickup,
        "tinh": hires_count,
        "online": online_hours,
        "noi": after_a_ride,
        "ngay": day_errand_same,
        "datho": booked_for_other,
        "laitruoc": moved_before_photos,
    }
    await prepare()
    for name in sys.argv[1:] or parts:
        await parts[name]()
    await get_redis().aclose()
    await engine.dispose()
    print(f"\n{sum(results)}/{len(results)} kiểm tra đạt")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    asyncio.run(main())
