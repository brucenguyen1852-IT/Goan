import asyncio
import os
import random
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import httpx
from sqlalchemy import func, select, update

from app import models_registry  # noqa: F401
from app.config import settings
from app.core.constants import DriverApprovalStatus, TripStatus, UserRole, UserStatus
from app.core.security import create_access_token
from app.database import SessionFactory, engine
from app.domains.notifications import service as notifications
from app.domains.notifications.models import PushToken
from app.domains.partners import driver_points
from app.domains.safety import service as safety_service
from app.domains.safety.models import SafetyAlert
from app.domains.trips.models import Trip
from app.domains.users import reminders
from app.domains.users.models import DriverProfile, User
from app.integrations import email as mailer
from app.integrations import sms
from app.redis_client import get_redis
from scripts import _handover as handover

BASE = os.environ.get("GOAN_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
SPOT = (13.0 + random.random() * 2, 108.05 + random.random() * 2)
KM = 1 / 111.2
results: list[bool] = []


def check(name: str, passed: bool, note: object = "") -> None:
    results.append(bool(passed))
    print(f"[{'OK  ' if passed else 'SAI '}] {name}  {'' if passed else note}")


def at(north_km: float) -> dict:
    return {"lat": SPOT[0] + north_km * KM, "lng": SPOT[1]}


def phone() -> str:
    return "09" + "".join(random.choice("0123456789") for _ in range(8))


async def person(role: UserRole, name: str) -> tuple[uuid.UUID, httpx.Client]:
    async with SessionFactory() as db:
        user = User(phone=phone(), full_name=name, role=role, phone_verified=True)
        db.add(user)
        await db.flush()
        if role is UserRole.DRIVER:
            user.national_id_verified = True
            db.add(
                DriverProfile(
                    user_id=user.id,
                    license_number=f"B2-{uuid.uuid4().hex[:8]}",
                    approval_status=DriverApprovalStatus.APPROVED,
                    ekyc_selfie_reference_url="chain-e2e",
                )
            )
        await db.commit()
        token = create_access_token(str(user.id), role.value)
        client = httpx.Client(
            base_url=BASE + "/api/v1", timeout=30, headers={"Authorization": f"Bearer {token}"}
        )
        return user.id, client


async def profile_of(driver_id: uuid.UUID) -> DriverProfile:
    async with SessionFactory() as db:
        return (
            await db.execute(select(DriverProfile).where(DriverProfile.user_id == driver_id))
        ).scalar_one()


async def trip_row(trip_id: str) -> Trip:
    async with SessionFactory() as db:
        return (await db.execute(select(Trip).where(Trip.id == uuid.UUID(trip_id)))).scalar_one()


async def shift(trip_id: str, minutes: int) -> None:
    async with SessionFactory() as db:
        trip = (await db.execute(select(Trip).where(Trip.id == uuid.UUID(trip_id)))).scalar_one()
        await db.execute(
            update(Trip)
            .where(Trip.id == trip.id)
            .values(matched_at=trip.matched_at - timedelta(minutes=minutes))
        )
        await db.commit()


def key() -> dict:
    return {"Idempotency-Key": uuid.uuid4().hex}


def book(rider: httpx.Client, start: float, end: float) -> str:
    r = rider.post(
        "/trips",
        json={
            "pickup": at(start),
            "pickup_address": "Đón",
            "dropoff": at(end),
            "dropoff_address": "Trả",
        },
        headers=key(),
    )
    r.raise_for_status()
    return r.json()["trip"]["id"]


def offers(driver: httpx.Client, chain: bool = True, hourly: bool = True) -> dict[str, dict]:
    able = {"chain": chain, "hourly": hourly}
    r = driver.get("/matching/offers", params={name: "true" for name, on in able.items() if on})
    return {o["trip_id"]: o for o in r.json()}


def wait_offer(driver: httpx.Client, trip_id: str, chain: bool = True, seconds: float = 8):
    end = time.time() + seconds
    while time.time() < end:
        found = offers(driver, chain).get(trip_id)
        if found:
            return found
        time.sleep(0.4)
    return None


def wait_until(probe, seconds: float = 9) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        if probe():
            return True
        time.sleep(0.4)
    return False


def begin(driver: httpx.Client, rider: httpx.Client, trip_id: str, north: float) -> None:
    driver.post(f"/trips/{trip_id}/gps-ping", json=at(north)).raise_for_status()
    driver.post(f"/trips/{trip_id}/arrived", json=at(north)).raise_for_status()
    code = driver.get(f"/trips/{trip_id}/meet-code").json()["qr_token"]
    rider.post(f"/trips/{trip_id}/verify-qr", json={"qr_token": code}).raise_for_status()
    handover.submit(driver, trip_id, "pickup").raise_for_status()


def finish(driver: httpx.Client, trip_id: str, north: float) -> httpx.Response:
    driver.post(f"/trips/{trip_id}/payment-due", json=at(north))
    return driver.post(f"/trips/{trip_id}/complete", json=at(north), headers=key())


class Shift:
    def __init__(self, driver_id, driver, rider, trip_id):
        self.driver_id, self.driver, self.rider, self.trip_id = driver_id, driver, rider, trip_id

    @classmethod
    async def start(cls, near: float = 4.0):
        driver_id, driver = await person(UserRole.DRIVER, "Tài Xế Nối")
        _, rider = await person(UserRole.RIDER, "Khách Trước")
        driver.post("/drivers/me/online", json=at(0)).raise_for_status()
        trip_id = book(rider, 0, 5)
        if not wait_offer(driver, trip_id):
            raise RuntimeError("Tài xế rảnh không được mời")
        driver.post(f"/matching/trips/{trip_id}/accept").raise_for_status()
        begin(driver, rider, trip_id, 0)
        driver.post("/drivers/me/location", json=at(near)).raise_for_status()
        return cls(driver_id, driver, rider, trip_id)

    async def queue(self) -> tuple[httpx.Client, str]:
        offers(self.driver)
        _, rider = await person(UserRole.RIDER, "Khách Sau")
        trip_id = book(rider, 6, 9)
        if not wait_offer(self.driver, trip_id):
            raise RuntimeError("Không mời được chuyến nối tiếp")
        self.driver.post(f"/matching/trips/{trip_id}/accept").raise_for_status()
        return rider, trip_id

    async def close(self) -> None:
        self.driver.post("/drivers/me/offline")


async def who_is_invited() -> None:
    old = await Shift.start()
    _, rider = await person(UserRole.RIDER, "Khách Sau")
    trip_id = book(rider, 6, 9)
    check(
        "App cũ không báo sẵn sàng thì không bị mời giữa chuyến",
        wait_offer(old.driver, trip_id, chain=False, seconds=12) is None,
    )
    offer = wait_offer(old.driver, trip_id)
    check("App mới sắp trả khách thì được mời nối chuyến", bool(offer and offer["after_current"]))
    rider.post(f"/trips/{trip_id}/cancel", json={"reason": "thử"}, headers=key())
    finish(old.driver, old.trip_id, 5)
    await old.close()

    far = await Shift.start(near=0.5)
    offers(far.driver)
    trip_id = book(rider, 6, 9)
    check(
        "Còn hơn 3 km mới tới nơi trả thì chưa mời",
        wait_offer(far.driver, trip_id, seconds=5) is None,
    )
    rider.post(f"/trips/{trip_id}/cancel", json={"reason": "thử"}, headers=key())
    far.driver.post("/drivers/me/location", json=at(4))
    trip_id = book(rider, 9.5, 12)
    check(
        "Điểm đón cách nơi trả hơn 3 km thì không mời",
        wait_offer(far.driver, trip_id, seconds=5) is None,
    )
    rider.post(f"/trips/{trip_id}/cancel", json={"reason": "thử"}, headers=key())
    finish(far.driver, far.trip_id, 5)
    await far.close()

    _, driver = await person(UserRole.DRIVER, "Tài Xế Rảnh")
    first, second = [(await person(UserRole.RIDER, "Khách"))[1] for _ in range(2)]
    driver.post("/drivers/me/online", json=at(0)).raise_for_status()
    now_id, later_id = book(first, 0, 4.9), book(second, 4.9, 9)
    both = wait_offer(driver, now_id) and wait_offer(driver, later_id)
    driver.post(f"/matching/trips/{now_id}/accept").raise_for_status()
    begin(driver, first, now_id, 0)
    driver.post("/drivers/me/location", json=at(0)).raise_for_status()
    shown = later_id in offers(driver)
    code = driver.post(f"/matching/trips/{later_id}/accept").status_code
    check(
        "Lời mời từ lúc còn rảnh không lách được giới hạn khoảng cách",
        both and not shown and code == 403,
        (shown, code),
    )
    second.post(f"/trips/{later_id}/cancel", json={"reason": "thử"}, headers=key())
    finish(driver, now_id, 4.9)
    driver.post("/drivers/me/offline")


async def happy_path() -> None:
    run = await Shift.start()
    rider, trip_id = await run.queue()
    seen = rider.get(f"/trips/{trip_id}").json()
    check("Khách sau thấy chuyến đang chờ nối", seen["queued"] and seen["driver_id"], seen)
    check("Phụ thu đón xa bằng 0", seen.get("pickup_surcharge") in (None, "0"), seen)
    spot = rider.get(f"/trips/{trip_id}/driver-location").json()
    check(
        "Khách sau không thấy vị trí khi tài xế chở người khác, chỉ thấy số phút",
        spot["lat"] is None and spot["lng"] is None and 1 <= (spot["eta_minutes"] or 0) <= 30,
        spot,
    )
    url = rider.post(f"/trips/{trip_id}/share-link").json()["url"]
    public = httpx.Client(base_url=BASE).get(f"/api/v1/public/track/{url.rsplit('/', 1)[1]}")
    check(
        "Trang theo dõi công khai cũng không lộ vị trí",
        public.status_code == 200 and public.json()["position"] is None,
        public.text[:200],
    )
    check(
        "Khách trước không biết gì về chuyến sau",
        not run.rider.get(f"/trips/{run.trip_id}").json()["queued"],
    )
    check(
        "Chuyến đang chạy vẫn là chuyến trước",
        run.driver.get("/trips/driving").json()["id"] == run.trip_id,
    )
    check("Có chuyến tiếp theo", run.driver.get("/trips/queued").json()["id"] == trip_id)
    before = (await profile_of(run.driver_id)).fraud_strikes
    blocked = {
        "arrived": run.driver.post(f"/trips/{trip_id}/arrived", json=at(6)),
        "gps-ping": run.driver.post(f"/trips/{trip_id}/gps-ping", json=at(6)),
        "meet-code": run.driver.get(f"/trips/{trip_id}/meet-code"),
        "payment-due": run.driver.post(f"/trips/{trip_id}/payment-due", json=at(9)),
        "complete": run.driver.post(f"/trips/{trip_id}/complete", json=at(9), headers=key()),
        "handover": handover.submit(run.driver, trip_id, "pickup"),
    }
    check(
        "Chưa xong chuyến trước thì mọi bước của chuyến sau đều bị chặn",
        all(r.status_code == 409 for r in blocked.values()),
        {k: r.status_code for k, r in blocked.items()},
    )
    check(
        "Bấm nhầm không bị ghi vi phạm",
        (await profile_of(run.driver_id)).fraud_strikes == before,
    )
    third_rider = (await person(UserRole.RIDER, "Khách Thứ Ba"))[1]
    third = book(third_rider, 6, 9)
    check(
        "Đã giữ một chuyến thì không mời thêm chuyến nữa",
        wait_offer(run.driver, third, seconds=5) is None,
    )
    third_rider.post(f"/trips/{third}/cancel", json={"reason": "thử"}, headers=key())
    sos = run.driver.post(f"/trips/{trip_id}/sos", json=at(4))
    async with SessionFactory() as db:
        alert = await db.get(SafetyAlert, uuid.UUID(sos.json()["alert_id"]))
    check(
        "SOS khi đang xem chuyến sau vẫn ghi cho chuyến đang chạy",
        str(alert.trip_id) == run.trip_id,
    )
    await shift(trip_id, 10)
    held = (await trip_row(trip_id)).matched_at
    done = finish(run.driver, run.trip_id, 5)
    check("Chuyến trước kết thúc bình thường", done.status_code == 200, done.text[:200])
    moved = (await trip_row(trip_id)).matched_at - held
    check("Giờ nhận chuyến tính lại từ lúc bắt đầu tới đón", moved > timedelta(minutes=9), moved)
    seen = rider.get(f"/trips/{trip_id}").json()
    check("Chuyến sau bắt đầu ngay", not seen["queued"] and seen["status"] == "driver_arriving")
    check(
        "Tài xế vẫn là đang có chuyến",
        (await profile_of(run.driver_id)).online_status.value == "on_trip",
    )
    check(
        "Giờ khách sau thấy vị trí tài xế",
        rider.get(f"/trips/{trip_id}/driver-location").json()["lat"] is not None,
    )
    check("Hết chuyến chờ", run.driver.get("/trips/queued").json() is None)
    begin(run.driver, rider, trip_id, 6)
    done = finish(run.driver, trip_id, 9)
    check("Chuyến sau chạy trọn vòng", done.status_code == 200, done.text[:200])
    check(
        "Xong cả hai thì tài xế rảnh trở lại",
        (await profile_of(run.driver_id)).online_status.value == "online",
    )
    await run.close()


async def giving_up() -> None:
    run = await Shift.start()
    rider, trip_id = await run.queue()
    r = run.driver.post(f"/trips/{trip_id}/cancel", json={"reason": "bận"}, headers=key())
    row = await trip_row(trip_id)
    check(
        "Tài xế trả lại chuyến sau: tìm người khác, chuyến trước không ảnh hưởng",
        r.status_code == 200
        and row.status is TripStatus.MATCHING
        and row.after_trip_id is None
        and (await profile_of(run.driver_id)).online_status.value == "on_trip",
        r.text[:200],
    )
    rider.post(f"/trips/{trip_id}/cancel", json={"reason": "thử"}, headers=key())

    rider, trip_id = await run.queue()
    r = rider.post(f"/trips/{trip_id}/cancel", json={"reason": "đổi ý"}, headers=key())
    check(
        "Khách sau huỷ: không mất phí, tài xế vẫn chạy chuyến trước",
        r.status_code == 200
        and r.json()["cancellation_fee"] == "0"
        and (await profile_of(run.driver_id)).online_status.value == "on_trip",
        r.text[:200],
    )

    rider, trip_id = await run.queue()
    await shift(trip_id, settings.CHAIN_MAX_WAIT_MINUTES + 1)
    check(
        "Chờ quá lâu thì máy chủ tự tìm tài xế khác",
        wait_until(lambda: rider.get(f"/trips/{trip_id}").json()["status"] == "matching"),
    )
    async with SessionFactory() as db:
        from app.domains.trips.repository import count_driver_cancellations

        row = await trip_row(run.trip_id)
        count = await count_driver_cancellations(
            db, run.driver_id, row.matched_at - timedelta(days=1)
        )
    check("Máy chủ tự trả lại thì không tính là tài xế huỷ", count == 1, count)
    rider.post(f"/trips/{trip_id}/cancel", json={"reason": "thử"}, headers=key())
    finish(run.driver, run.trip_id, 5)
    check(
        "Không còn chuyến sau thì xong chuyến trước là rảnh",
        (await profile_of(run.driver_id)).online_status.value == "online",
    )
    await run.close()

    locked = await Shift.start()
    rider, trip_id = await locked.queue()
    async with SessionFactory() as db:
        await db.execute(
            update(DriverProfile)
            .where(DriverProfile.user_id == locked.driver_id)
            .values(fraud_strikes=settings.FRAUD_STRIKE_LOCK_THRESHOLD)
        )
        await db.commit()
    finish(locked.driver, locked.trip_id, 5)
    check(
        "Tài xế bị khoá thì chuyến sau chuyển cho người khác",
        wait_until(lambda: rider.get(f"/trips/{trip_id}").json()["status"] == "matching"),
    )
    rider.post(f"/trips/{trip_id}/cancel", json={"reason": "thử"}, headers=key())
    await locked.close()

    banned = await Shift.start()
    rider, trip_id = await banned.queue()
    async with SessionFactory() as db:
        await db.execute(
            update(User).where(User.id == banned.driver_id).values(status=UserStatus.BANNED)
        )
        await db.commit()
    check(
        "Khoá tài xế giữa chuyến thì khách sau được tìm người khác ngay",
        wait_until(lambda: rider.get(f"/trips/{trip_id}").json()["status"] == "matching"),
    )
    rider.post(f"/trips/{trip_id}/cancel", json={"reason": "thử"}, headers=key())


async def races() -> None:
    bad = []
    for i in range(6):
        run = await Shift.start()
        run.driver.post(f"/trips/{run.trip_id}/payment-due", json=at(5))
        offers(run.driver)
        _, rider = await person(UserRole.RIDER, "Khách Sau")
        trip_id = book(rider, 6, 9)
        if not wait_offer(run.driver, trip_id):
            bad.append((i, "không mời"))
            continue
        with ThreadPoolExecutor(2) as pool:
            a = pool.submit(
                run.driver.post,
                f"/trips/{run.trip_id}/complete",
                json=at(5),
                headers=key(),
            )
            await asyncio.sleep(i * 0.012)
            b = pool.submit(run.driver.post, f"/matching/trips/{trip_id}/accept")
            codes = (a.result().status_code, b.result().status_code)
        ok = codes == (200, 200) and wait_until(
            lambda rider=rider, trip_id=trip_id: not rider.get(f"/trips/{trip_id}").json()["queued"]
        )
        state = (await profile_of(run.driver_id)).online_status.value
        if not ok or state != "on_trip":
            bad.append((i, codes, state))
        rider.post(f"/trips/{trip_id}/cancel", json={"reason": "thử"}, headers=key())
        if (await profile_of(run.driver_id)).online_status.value != "online":
            bad.append((i, "không rảnh lại"))
        await run.close()
    check("Vừa kết thúc vừa nhận chuyến sau, 6 lượt đều khớp trạng thái", not bad, bad)

    run = await Shift.start()
    offers(run.driver)
    pair = []
    for _ in range(2):
        rider = (await person(UserRole.RIDER, "Khách Sau"))[1]
        pair.append((rider, book(rider, 6, 9)))
    for _, trip_id in pair:
        wait_offer(run.driver, trip_id)
    with ThreadPoolExecutor(2) as pool:
        codes = sorted(
            r.status_code
            for r in pool.map(
                lambda p: run.driver.post(f"/matching/trips/{p[1]}/accept"),
                pair,
            )
        )
    async with SessionFactory() as db:
        held = await db.scalar(
            select(func.count(Trip.id)).where(
                Trip.driver_id == run.driver_id, Trip.after_trip_id.is_not(None)
            )
        )
    check("Bấm nhận hai chuyến cùng lúc thì chỉ được một", held == 1 and codes[0] == 200, codes)
    for rider, trip_id in pair:
        rider.post(f"/trips/{trip_id}/cancel", json={"reason": "thử"}, headers=key())
    finish(run.driver, run.trip_id, 5)
    await run.close()


async def inspections() -> None:
    user_id, rider = await person(UserRole.RIDER, "Khách Có Xe")
    today = reminders.vietnam_today()
    sent: list[tuple] = []
    delivered = 1

    async def fake_push(db, user, *, title, body, data=None):
        sent.append(("push", str(user), title, data))
        return delivered

    async def fake_note(to, subject, body):
        sent.append(("email", to, subject, body))

    real = notifications.send_push, mailer.send_note, mailer.configured
    notifications.send_push, mailer.send_note, mailer.configured = (
        fake_push,
        fake_note,
        lambda: True,
    )

    async def due_in(days: int, *, email: str | None = None) -> list[tuple]:
        async with SessionFactory() as db:
            user = await db.get(User, user_id)
            user.inspection_due = today + timedelta(days=days)
            user.login_email = email
            await db.commit()
        sent.clear()
        async with SessionFactory() as db:
            await reminders.remind_inspections(db)
        return [s for s in sent if str(user_id) in s or email in s]

    try:
        r = rider.put(
            "/users/me", json={"inspection_due": (today + timedelta(days=60)).isoformat()}
        )
        check("Khách lưu được hạn đăng kiểm", r.status_code == 200 and r.json()["inspection_due"])
        check("Còn 60 ngày thì chưa nhắc", not await due_in(60))
        check("Còn 30 ngày thì nhắc", len(await due_in(30)) == 1)
        check("Cùng mốc không nhắc lại", not await due_in(29))
        check("Còn 7 ngày nhắc lần nữa", len(await due_in(7)) == 1)
        delivered = 0
        mail = f"x{uuid.uuid4().hex[:8]}@gmail.com"
        got = await due_in(1, email=mail)
        check(
            "Không có thông báo thì gửi email đã xác minh", any(s[0] == "email" for s in got), got
        )
        check("Email nói rõ cách tắt nhắc", reminders.STOP_LINE in got[-1][3], got)
        rider.put("/users/me", json={"full_name": "Khách Có Xe"})
        check("Sửa tên không làm mất hạn", rider.get("/users/me").json()["inspection_due"])
        r = rider.put("/users/me", json={"inspection_due": "2999-01-01"})
        check("Ngày vô lý bị từ chối", r.status_code == 400, r.status_code)
        r = rider.put("/users/me", json={"inspection_due": None})
        check("Xoá được hạn đăng kiểm", r.json()["inspection_due"] is None)
    finally:
        notifications.send_push, mailer.send_note, mailer.configured = real


async def passenger_pin() -> None:
    texts: list[tuple] = []

    async def fake_text(to, text):
        texts.append((to, text))
        return True

    pushed: list[str] = []
    real_push = notifications.send_push

    async def spy_push(db, user, *, title, body, data=None):
        pushed.append(body)
        return await real_push(db, user, title=title, body=body, data=data)

    notifications.send_push = spy_push
    real_text, sms.send_text = sms.send_text, fake_text
    try:
        for with_app in (True, False):
            guest_id, _ = await person(UserRole.RIDER, "Người Đi")
            async with SessionFactory() as db:
                guest = await db.get(User, guest_id)
                if with_app:
                    db.add(
                        PushToken(
                            user_id=guest_id, token=f"t-{uuid.uuid4().hex}", platform="android"
                        )
                    )
                    await db.commit()
                booker_id, booker = await person(UserRole.RIDER, "An nhantien.vn/qua")
                r = booker.post(
                    "/trips",
                    json={
                        "pickup": at(0),
                        "pickup_address": "Đón",
                        "dropoff": at(5),
                        "dropoff_address": "Trả",
                        "passenger_name": "Người Đi",
                        "passenger_phone": guest.phone,
                    },
                    headers=key(),
                )
                r.raise_for_status()
                trip = await trip_row(r.json()["trip"]["id"])
                texts.clear()
                await get_redis().delete(f"sms:to:{guest.phone}")
                await safety_service.notify_passenger_booked(
                    db, await db.get(Trip, trip.id), await db.get(User, booker_id)
                )
                booker.post(f"/trips/{trip.id}/cancel", json={"reason": "thử"}, headers=key())
            check(
                "Người đi có app thì báo mã qua app, không tốn SMS"
                if with_app
                else "Người đi không có app thì vẫn nhắn SMS",
                bool(texts) is not with_app,
                texts,
            )
        check(
            "Tên người đặt không chèn được địa chỉ web vào thông báo",
            bool(pushed) and all("nhantien" not in body for body in pushed),
            pushed,
        )
    finally:
        sms.send_text, notifications.send_push = real_text, real_push


async def bonus() -> None:
    owner_id, _ = await person(UserRole.DRIVER, "Chủ Mã")
    async with SessionFactory() as db:
        from app.core.constants import PartnerType
        from app.domains.partners.models import Partner

        point = Partner(
            type=PartnerType.RESTAURANT,
            name="Quán thử",
            address="Đà Nẵng",
            lat=SPOT[0],
            lng=SPOT[1],
            created_by_driver_id=owner_id,
        )
        db.add(point)
        await db.flush()
        cases = (
            ("Chuyến 150.000đ thưởng 4.500đ", 0, "4500"),
            ("Khuyến mãi ăn gần hết phần GoAn thì chỉ thưởng phần còn lại", 20000, "1000"),
            ("Khuyến mãi ăn hết phần GoAn thì không thưởng", 30000, "0"),
        )
        rider_id, _ = await person(UserRole.RIDER, "Khách")
        for name, discount, want in cases:
            trip = Trip(
                rider_id=rider_id,
                pickup_lat=SPOT[0],
                pickup_lng=SPOT[1],
                restaurant_partner_id=point.id,
                status=TripStatus.COMPLETED,
                final_fare=150000,
                platform_commission=22500,
                insurance_fee=1500,
                discount_amount=discount,
                distance_km=6,
            )
            db.add(trip)
            await db.flush()
            from decimal import Decimal

            got = await driver_points.pay_owner_bonus(db, trip, partner_commission=Decimal("0"))
            check(name, str(got) == want, got)
        await db.rollback()


async def crossed_bonus() -> None:
    from app.core.constants import PartnerType
    from app.domains.partners.models import Partner
    from app.domains.payments import service as payments_service

    codes = []
    for _ in range(5):
        pair = [await Shift.start(), await Shift.start()]
        async with SessionFactory() as db:
            for owner, other in (pair, pair[::-1]):
                point = Partner(
                    type=PartnerType.RESTAURANT,
                    name="Quán chéo",
                    address="Đà Nẵng",
                    lat=SPOT[0],
                    lng=SPOT[1],
                    created_by_driver_id=owner.driver_id,
                )
                db.add(point)
                await db.flush()
                await db.execute(
                    update(Trip)
                    .where(Trip.id == uuid.UUID(other.trip_id))
                    .values(restaurant_partner_id=point.id)
                )
                await payments_service.get_or_create_wallet(db, owner.driver_id)
            await db.commit()
        for run in pair:
            run.driver.post(f"/trips/{run.trip_id}/payment-due", json=at(5)).raise_for_status()
        with ThreadPoolExecutor(2) as pool:
            jobs = [
                pool.submit(
                    run.driver.post, f"/trips/{run.trip_id}/complete", json=at(5), headers=key()
                )
                for run in pair
            ]
            codes += [job.result().status_code for job in jobs]
        for run in pair:
            await run.close()
    check("Hai tài xế xong cùng lúc, mỗi người đứng mã của người kia", set(codes) == {200}, codes)


async def main() -> int:
    parts = {
        "moi": who_is_invited,
        "tron": happy_path,
        "bo": giving_up,
        "dua": races,
        "dangkiem": inspections,
        "ma": passenger_pin,
        "thuong": bonus,
        "cheo": crossed_bonus,
    }
    for name in sys.argv[1:] or parts:
        print(f"\n== {name}")
        await parts[name]()
    await engine.dispose()
    print(f"\nTỔNG {sum(results)}/{len(results)}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
