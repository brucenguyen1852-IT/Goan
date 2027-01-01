import asyncio
import base64
import contextlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa

from scripts.fleet_e2e import free_port

GAP, REFRESH = 1.5, 5
PLATE, CAR, STREET, CALLER, KEYS = (
    "43A-999.99",
    "Xe Bí Mật",
    "Ngõ Kín",
    "Bác Tài Ẩn Danh",
    "Dưới chậu cây",
)
PRIVATE = re.compile(
    "|".join(map(re.escape, [PLATE, CAR, STREET, CALLER, KEYS])) + r"|(?<!\d)0\d{8,9}"
)
got: list[tuple[float, str, dict]] = []
answering = threading.Event()
answering.set()
hung: list[float] = []


class Phone(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        answer: dict = {"access_token": "x", "expires_in": 3600}
        status = 200
        if self.path.startswith("/3/device/"):
            status = {"gone": 410, "loi": 500}.get(self.path.rsplit("/", 1)[1], 200)
        elif self.path.endswith("messages:send"):
            if not answering.is_set():
                hung.append(time.time())
                answering.wait(90)
            message = json.loads(raw)["message"]
            got.append((time.time(), message["token"], message))
            answer = {"name": "ok"}
        elif self.path == "/expo":
            messages = json.loads(raw)
            got.extend((time.time(), m["to"], m) for m in messages)
            answer = {"data": [{"status": "ok"} for _ in messages]}
        body = json.dumps(answer).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        with contextlib.suppress(OSError):
            self.end_headers()
            self.wfile.write(body)

    def log_message(self, *_: object) -> None:
        return


def serve(port: int, phones: str) -> None:
    import uvicorn

    from app.domains.trips import live_card
    from app.integrations.push import ExpoPushProvider, FcmPushProvider
    from app.main import app

    save = live_card._save

    async def slow_save(*args, **more) -> None:
        await asyncio.sleep(0.06)
        await save(*args, **more)

    live_card._save = slow_save
    live_card.RETRY_SECONDS = 4
    FcmPushProvider.HOST, ExpoPushProvider.URL = phones, f"{phones}/expo"
    uvicorn.run(app, port=port, log_level="warning", access_log=False)


def pem(key) -> str:
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()


def start(phones: str) -> tuple[list[str], list[subprocess.Popen]]:
    account = {
        "project_id": "thu",
        "client_email": "thu@example.com",
        "token_uri": f"{phones}/token",
        "private_key": pem(rsa.generate_private_key(public_exponent=65537, key_size=2048)),
    }
    env = os.environ | {
        "FCM_SERVICE_ACCOUNT_B64": base64.b64encode(json.dumps(account).encode()).decode(),
        "LIVE_CARD_GAP_SECONDS": str(int(GAP)),
        "LIVE_CARD_REFRESH_SECONDS": str(REFRESH),
        "LIVE_CARD_SEND_SLOTS": "8",
        "MATCHING_SWEEP_SECONDS": "1",
        "MAPS_PROVIDER": "haversine",
        "GOOGLE_MAPS_API_KEY": "",
        "ERRAND_START_HOUR": "0",
        "ERRAND_END_HOUR": "24",
        "OVERNIGHT_START_HOUR": "0",
        "DRIVER_CONTRACT_REQUIRED": "false",
        "DEBUG": "false",
    }
    bases, children = [], []
    for _ in range(2):
        port = free_port()
        bases.append(f"http://127.0.0.1:{port}")
        children.append(
            subprocess.Popen(
                [sys.executable, "-m", "scripts.live_card_e2e", "serve", str(port), phones], env=env
            )
        )
    return bases, children


def words(message: dict) -> tuple[str, str]:
    shown = message.get("data") if message.get("data", {}).get("op") else None
    shown = shown or message.get("notification") or message
    return shown.get("title", ""), shown.get("text") or shown.get("body", "")


def seen(token: str, since: int = 0) -> list[dict]:
    return [m for _, t, m in got[since:] if t == token]


def cards(token: str, since: int = 0) -> list[dict]:
    return [m["data"] for m in seen(token, since) if m["data"].get("type") == "trip_live"]


def line(data: dict) -> str:
    loud = " (reo)" if data.get("alert") == "1" else ""
    return data.get("title", "hết") + loud


async def run(bases: list[str], phones: str) -> bool:
    os.environ["GOAN_BASE_URL"] = bases[0]
    import httpx
    from sqlalchemy import select, update

    from app.config import Settings, settings
    from app.core.constants import TERMINAL_TRIP_STATUSES, TimeBand, TripStatus, UserRole
    from app.core.security import create_access_token, create_refresh_token
    from app.database import SessionFactory, engine
    from app.domains.notifications import service as notifications
    from app.domains.notifications.models import PushToken
    from app.domains.places.models import SavedPlace
    from app.domains.trips import live_card
    from app.domains.trips.models import Trip
    from app.domains.users.models import DriverProfile, User
    from app.integrations import apns
    from app.integrations.push import PushResult
    from app.redis_client import (
        TRIP_ACTIVITY_KEY,
        TRIP_CARD_KEY,
        TRIP_CARD_LOCK_KEY,
        TRIP_CARDS_DUE_KEY,
        get_redis,
    )
    from scripts import chain_e2e as kit

    check, at = kit.check, kit.at

    def book(rider, start: float, end: float, **more) -> str:
        r = rider.post(
            "/trips",
            json={
                "pickup": at(start),
                "pickup_address": f"12 {STREET}",
                "dropoff": at(end),
                "dropoff_address": f"34 {STREET}",
                "vehicle": {"model": CAR, "plate": PLATE, "gearbox": "auto"},
                **more,
            },
            headers=kit.key(),
        )
        r.raise_for_status()
        return r.json()["trip"]["id"]

    async def rider_with(**tokens: str | None):
        rider_id, rider = await kit.person(UserRole.RIDER, CALLER)
        for token, card in tokens.items():
            body = {"token": name(token), "platform": "ios" if "expo" in token else "android"}
            r = rider.post("/notifications/devices", json=body | ({"card": card} if card else {}))
            r.raise_for_status()
        return rider_id, rider

    mark = uuid.uuid4().hex[:8]

    def name(token: str) -> str:
        return f"ExponentPushToken[{token}{mark}]" if "expo" in token else f"{token}-{mark}"

    async def driver_at(north: float):
        driver_id, driver = await kit.person(UserRole.DRIVER, CALLER)
        driver.post("/drivers/me/online", json=at(north)).raise_for_status()
        return driver_id, driver

    def accept(driver, trip_id: str) -> None:
        if not kit.wait_offer(driver, trip_id):
            raise RuntimeError("Không được mời")
        driver.post(f"/matching/trips/{trip_id}/accept").raise_for_status()

    def ping(driver, trip_id: str, north: float, **more):
        r = driver.post(f"/trips/{trip_id}/gps-ping", json=at(north) | more)
        r.raise_for_status()

    def drive(driver, trip_id: str, begin: float, end: float) -> None:
        steps = max(1, int(abs(end - begin) / 0.28) + 1)
        for i in range(1, steps + 1):
            ping(driver, trip_id, begin + (end - begin) * i / steps)
        settle(GAP + 0.1)
        ping(driver, trip_id, end)
        settle(0.25)

    def settle(seconds: float = 1.5) -> None:
        time.sleep(seconds)

    print("\n== Một chuyến trọn vòng, khách có bốn loại máy")
    rider_id, rider = await rider_with(
        full="live", swap="replace", expo="replace", old=None, oldexpo=None
    )
    async with SessionFactory() as db:
        home = at(9)
        db.add(SavedPlace(user_id=rider_id, kind="home", label="Nhà", address=STREET, **home))
        await db.commit()
    full, swap, expo, old, old_expo = map(name, ["full", "swap", "expo", "old", "oldexpo"])
    driver_id, driver = await driver_at(0)
    trip_id = book(rider, 4, 9)
    settle()
    early = [m for _, t, m in got if mark in t]
    check("Đang tìm tài xế thì chưa có thẻ", not early, early)
    accept(driver, trip_id)
    settle()
    check(
        "Nhận chuyến: đúng một thẻ, có tiếng",
        [line(c) for c in cards(full)] == ["Tài xế còn 12 phút (reo)"],
        cards(full),
    )
    first = cards(full)[0]
    check(
        "Trạng thái thẻ trong Redis có hạn",
        0 < await get_redis().ttl(TRIP_CARD_KEY.format(trip_id=trip_id)) <= 12 * 3600,
    )
    theirs = PushToken(user_id=driver_id, token="x", platform="android", card="live")
    check(
        "Máy của tài xế không bao giờ nhận thẻ của khách",
        await live_card.announce(trip_id, [theirs]) is None,
    )
    lands = datetime.fromtimestamp(int(first["eta"]) / 1000, ZoneInfo("Asia/Ho_Chi_Minh"))
    check(
        "Giờ tới và số phút khớp nhau",
        first["text"] == f"Tới điểm đón lúc {lands:%H:%M}"
        and abs(int(first["eta"]) / 1000 - time.time() - 12 * 60) < 10
        and first["progress"] == "0",
        first,
    )
    check(
        "Thẻ là tin dữ liệu, không kèm thông báo hệ thống",
        set(seen(full)[0]) == {"token", "data", "android"}
        and seen(full)[0]["android"]["priority"] == "high",
        seen(full)[0],
    )
    spot = rider.get(f"/trips/{trip_id}/driver-location").json()
    check("App hỏi vị trí thì nhận cùng số phút", spot.get("eta_minutes") == 12, spot)
    check("và cùng giờ tới với thẻ", str(spot.get("eta_at")) == cards(full, 0)[-1]["eta"], spot)

    base = len(got)
    drive(driver, trip_id, 0, 4 - 10 / 3)
    check(
        "Còn 11 rồi 10 phút",
        [line(c) for c in cards(full, base)] == ["Tài xế còn 11 phút", "Tài xế còn 10 phút"],
        cards(full, base),
    )
    check("Tiến độ 16%", cards(full, base)[-1]["progress"] in ("16", "17"), cards(full, base))
    base = len(got)
    for i in range(8):
        ping(driver, trip_id, 4 - 3.5 + (0.06 if i % 2 else -0.06))
        settle(0.45)
    check(
        "GPS nhảy qua lại đúng ranh giới 10 và 11 phút thì số phút đứng yên",
        not cards(full, base),
        cards(full, base),
    )
    settle(REFRESH - 3.6)
    ping(driver, trip_id, 4 - 10 / 3)
    settle(0.25)
    check(
        "Kẹt xe: nhắc lại đúng số cũ để thẻ không bị coi là cũ, máy kiểu thay thế thì không nhận",
        [line(c) for c in cards(full, base)] == ["Tài xế còn 10 phút"] and not seen(swap, base),
        (cards(full, base), seen(swap, base)),
    )
    base = len(got)
    drive(driver, trip_id, 4 - 10 / 3, 4 - 7 / 3)
    drive(driver, trip_id, 4 - 7 / 3, 4 - 5 / 3)
    drive(driver, trip_id, 4 - 5 / 3, 4 - 2 / 3)
    counted = [int(c["minutes"]) for c in cards(full, base)]
    check(
        "Bảy, năm, hai phút",
        {7, 5, 2} <= set(counted) and counted == sorted(set(counted), reverse=True),
        [line(c) for c in cards(full, base)],
    )
    for token in (swap, expo):
        check(
            f"Máy kiểu thay thế ({'iPhone Expo Go' if token == expo else 'APK cũ'}) chỉ nhận mốc 10, 5, 2",
            [words(m)[0] for m in seen(token)]
            == [
                "Tài xế còn 12 phút",
                "Tài xế còn 10 phút",
                "Tài xế còn 5 phút",
                "Tài xế còn 2 phút",
            ],
            [words(m) for m in seen(token)],
        )
    quiet, loud = seen(swap)[1], seen(swap)[0]
    tag = f"trip-{trip_id}"
    check(
        "FCM: cùng nhãn thay thế, mốc im lặng",
        quiet["android"]["notification"] == {"channel_id": "trip-live", "tag": tag}
        and loud["android"]["notification"]
        == {"channel_id": "trip", "sound": "default", "tag": tag}
        and quiet["data"]["tag"] == tag,
        (quiet, loud),
    )
    quiet = seen(expo)[1]
    check(
        "Expo: cùng collapseId, mốc im lặng",
        quiet["collapseId"] == quiet["tag"] == seen(expo)[0]["collapseId"] == tag
        and not quiet.get("sound")
        and quiet["interruptionLevel"] == "passive",
        quiet,
    )

    base = len(got)
    driver.post(f"/trips/{trip_id}/arrived", json=at(4)).raise_for_status()
    settle()
    check(
        "Tới điểm đón: một thẻ có tiếng, không có số phút",
        [(c["title"], c["text"], c["alert"], c.get("minutes")) for c in cards(full, base)]
        == [("Tài xế đã tới điểm đón", "Miễn phí chờ 10 phút đầu", "1", None)]
        and len(seen(full, base)) == 1,
        seen(full, base),
    )
    base = len(got)
    async with SessionFactory() as db:
        await db.execute(
            update(Trip)
            .where(Trip.id == uuid.UUID(trip_id))
            .values(driver_arrived_at=datetime.now(timezone.utc) - timedelta(minutes=12, seconds=5))
        )
        await db.commit()
    await get_redis().zadd(TRIP_CARDS_DUE_KEY, {trip_id: 0})
    settle(2.5)
    check(
        "Quá giờ miễn phí: 2 phút, 2.000đ mỗi phút, im lặng, kèm giờ tính",
        [(c["text"][10:], c["alert"]) for c in cards(full, base)]
        == [("phí chờ 4.000đ, 2.000đ mỗi phút", "0")]
        and re.match(r"Tới \d\d:\d\d ", cards(full, base)[0]["text"]),
        cards(full, base),
    )
    due = await get_redis().zscore(TRIP_CARDS_DUE_KEY, trip_id)
    check(
        "Lần sau là phút chờ thứ 16, không phải mỗi phút",
        due and 225 < due - time.time() < 236,
        due,
    )

    for north in (3.5, 3.75, 4.0):
        ping(driver, trip_id, north)
    base = len(got)
    kit.begin(driver, rider, trip_id, 4)
    settle()
    check(
        "Lên đường: im lặng, 16 phút",
        [line(c) for c in cards(full, base)] == ["Đang về nhà, còn 16 phút"],
        cards(full, base),
    )
    drive(driver, trip_id, 4, 9 - 5 * 5 / 16)
    check(
        "Còn 5 phút về tới nhà", line(cards(full)[-1]) == "Đang về nhà, còn 5 phút", cards(full)[-1]
    )
    ping(driver, trip_id, 7.5)
    base = len(got)
    due = driver.post(f"/trips/{trip_id}/payment-due", json=at(7.5) | {"far_reason": "Thử"})
    due.raise_for_status()
    amount = f"{int(due.json()['amount_due']):,}đ".replace(",", ".")
    settle()
    check(
        "Tới nơi: đúng số tiền, một thẻ có tiếng",
        [(c["title"], c["text"], c["alert"]) for c in cards(full, base)]
        == [
            ("Đã về tới nơi", f"Bạn trả tài xế {amount}, tiền mặt hoặc chuyển khoản đều được", "1")
        ],
        cards(full, base),
    )
    driver.delete(f"/trips/{trip_id}/payment-due").raise_for_status()
    settle()
    left = round(16 * 1.5 / 5)
    check(
        "Chạy tiếp: tính từ chỗ tài xế đang đứng",
        line(cards(full)[-1]) == f"Đang về nhà, còn {left} phút",
        cards(full)[-1],
    )
    drive(driver, trip_id, 7.5, 9)
    base = len(got)
    kit.finish(driver, trip_id, 9).raise_for_status()
    settle()
    check("Xong chuyến: cất thẻ", cards(full, base)[-1]["op"] == "end", cards(full, base))
    check(
        "Lời cảm ơn vẫn là thông báo thường",
        [words(m)[0] for m in seen(full, base) if m.get("notification")]
        == ["Cảm ơn bạn đã đi cùng GoAn"],
        seen(full, base),
    )
    check("Dọn sạch Redis", not await get_redis().exists(TRIP_CARD_KEY.format(trip_id=trip_id)))
    plain = [words(m)[0] for m in seen(old)]
    check(
        "App cũ: y như trước, không thêm tin nào",
        plain
        == [
            "Đã có tài xế nhận chuyến",
            "Tài xế đã tới điểm đón",
            "Biên bản nhận xe",
            "Đã về tới nơi",
            "Đã về tới nơi",
            "Cảm ơn bạn đã đi cùng GoAn",
        ]
        and [words(m)[0] for m in seen(old_expo)] == plain,
        (plain, [words(m)[0] for m in seen(old_expo)]),
    )
    check(
        "App cũ: nội dung gửi không đổi một trường nào",
        all(
            m["android"]
            == {"priority": "high", "notification": {"channel_id": "trip", "sound": "default"}}
            and set(m["data"]) == {"type", "trip_id"}
            for m in seen(old)
        )
        and all(
            set(m) == {"to", "title", "body", "data", "sound", "priority", "channelId"}
            for m in seen(old_expo)
        ),
        (seen(old)[0], seen(old_expo)[0]),
    )
    revs = [int(c["rev"]) for c in cards(full)]
    check("Số thứ tự luôn tăng", revs == sorted(set(revs)), revs)

    print("\n== Nối chuyến: không lộ vị trí tài xế")
    driver.post("/drivers/me/offline").raise_for_status()
    _, plain_rider = await rider_with()
    _, driver = await driver_at(0)
    running = book(plain_rider, 0, 5)
    accept(driver, running)
    kit.begin(driver, plain_rider, running, 0)
    for step in range(1, 17):
        ping(driver, running, step / 4)
    kit.offers(driver)
    _, waiting = await rider_with(chained="live")
    chained = name("chained")
    queued = book(waiting, 6, 9)
    accept(driver, queued)
    settle()
    for north in (4.2, 4.4, 4.6, 4.8, 5.0):
        ping(driver, running, north)
        settle(0.6)
    held = cards(chained)
    check(
        "Đang giữ chỗ: một thẻ trung tính, không số phút, không tiến độ",
        len(held) == 1
        and held[0]["title"] == "Tài xế đang hoàn tất chuyến trước"
        and not {"minutes", "eta", "progress", "lead"} & set(held[0]),
        held,
    )
    state = json.loads(await get_redis().hget(TRIP_CARD_KEY.format(trip_id=queued), "card"))
    check(
        "Trạng thái trên máy chủ cũng không giữ vị trí",
        not {"goal", "minutes", "eta"} & set(state),
        state,
    )
    kit.finish(driver, running, 5).raise_for_status()
    settle(2.5)
    check(
        "Xong chuyến trước: bắt đầu đếm phút, có tiếng",
        line(cards(chained)[-1]) == "Tài xế còn 3 phút (reo)" and len(cards(chained)) == 2,
        cards(chained),
    )

    print("\n== Huỷ và đổi tài xế")
    base = len(got)
    driver.post(f"/trips/{queued}/cancel", json={"reason": "Xe hỏng"}).raise_for_status()
    settle()
    check(
        "Tài xế bỏ: cất thẻ và báo đang tìm người khác",
        sorted(words(m)[0] for m in seen(chained, base)) == ["", "Đang tìm tài xế khác cho bạn"]
        and cards(chained, base)[0]["op"] == "end",
        seen(chained, base),
    )
    driver.post("/drivers/me/offline")
    _, second = await driver_at(4)
    accept(second, queued)
    settle()
    check(
        "Tài xế mới: thẻ mới theo người mới",
        line(cards(chained)[-1]) == "Tài xế còn 6 phút (reo)",
        cards(chained)[-1],
    )
    base = len(got)
    waiting.post(
        f"/trips/{queued}/cancel", json={"reason": "Đổi ý"}, headers=kit.key()
    ).raise_for_status()
    settle()
    check(
        "Khách huỷ: chỉ có tin cất thẻ",
        [c["op"] for c in cards(chained, base)] == ["end"] and len(seen(chained, base)) == 1,
        seen(chained, base),
    )

    print("\n== Hai tiến trình cùng nhận vị trí, đồng hồ máy tài xế lệch")
    _, pair = await rider_with(double="live")
    both = name("double")
    second.post("/drivers/me/location", json=at(4))
    trip_id = book(pair, 7, 10)
    accept(second, trip_id)
    settle()
    token = second.headers["Authorization"]
    twins = [
        httpx.Client(base_url=b + "/api/v1", headers={"Authorization": token}, timeout=30)
        for b in bases
    ]
    base = len(got)
    north = 4.0
    with ThreadPoolExecutor(8) as pool:
        for _ in range(22):
            north += 0.1
            stamp = datetime.now(timezone.utc) - timedelta(hours=2)
            body = at(north) | {"recorded_at": stamp.isoformat(), "sent_at": stamp.isoformat()}
            list(
                pool.map(lambda c, b=body: c.post(f"/trips/{trip_id}/gps-ping", json=b), twins * 2)
            )
            settle(0.15)
    settle(0.5)
    stamps = [int(c["rev"]) / 1000 for c in cards(both, base)]
    minutes = [int(c["minutes"]) for c in cards(both, base)]
    gaps = [b - a for a, b in zip(stamps, stamps[1:], strict=False)]
    check(
        "Không tin nào trùng, số phút chỉ giảm",
        len(minutes) >= 2 and minutes == sorted(set(minutes), reverse=True),
        minutes,
    )
    check("Cách nhau đủ quãng nghỉ", all(g >= int(GAP) for g in gaps), gaps)
    last = cards(both, base)[-1]
    check(
        "Đồng hồ lệch 2 giờ không làm sai giờ tới",
        0 < int(last["eta"]) / 1000 - time.time() < (int(last["minutes"]) + 1) * 60,
        last,
    )
    base = len(got)
    settle(GAP)
    sent = datetime.now(timezone.utc) - timedelta(hours=2)
    stale = sent - timedelta(seconds=45)
    ping(
        second,
        trip_id,
        5.0,
        recorded_at=stale.isoformat(),
        sent_at=sent.isoformat(),
    )
    settle(0.4)
    check("Điểm GPS cũ gửi bù không kéo thẻ lùi lại", not cards(both, base), cards(both, base))

    print("\n== Dịch vụ chưa biết, đi việc, Live Activity")
    for north in (6.45, 6.7, 6.95):
        ping(second, trip_id, north)
    kit.begin(second, pair, trip_id, 7)
    settle()
    async with SessionFactory() as db:
        await db.execute(update(Trip).where(Trip.id == uuid.UUID(trip_id)).values(service="la"))
        await db.commit()
    base = len(got)
    second.post(
        f"/trips/{trip_id}/payment-due", json=at(7) | {"far_reason": "Thử"}
    ).raise_for_status()
    settle()
    second.delete(f"/trips/{trip_id}/payment-due").raise_for_status()
    settle()
    odd = cards(both, base)[-1]
    check(
        "Dịch vụ lạ: câu trung tính, không bịa số phút",
        odd["title"] == "Chuyến đang chạy" and "minutes" not in odd,
        odd,
    )
    other_id, other = await rider_with()
    check(
        "Người khác không mở được thẻ của chuyến",
        other.post(f"/trips/{trip_id}/live-activity", json={}).status_code == 403,
    )
    check(
        "Tài xế không mở được",
        second.post(f"/trips/{trip_id}/live-activity", json={}).status_code == 403,
    )
    check(
        "Khoá sai dạng bị từ chối",
        pair.post(f"/trips/{trip_id}/live-activity", json={"token": "../x"}).status_code == 422,
    )
    opened = pair.post(f"/trips/{trip_id}/live-activity", json={"token": "ab" * 32})
    check(
        "Chủ chuyến nhận đúng nội dung đang hiện",
        opened.json()["title"] == "Chuyến đang chạy",
        opened.text,
    )
    check(
        "Khoá Live Activity nằm ở Redis, có hạn",
        0 < await get_redis().ttl(f"trip:{trip_id}:activity") <= 12 * 3600,
    )
    async with SessionFactory() as db:
        await db.execute(update(Trip).where(Trip.id == uuid.UUID(trip_id)).values(service="ride"))
        await db.commit()
    kit.finish(second, trip_id, 7)
    settle()
    if await get_redis().exists(f"trip:{trip_id}:activity"):
        second.post(f"/trips/{trip_id}/payment-due", json=at(7) | {"far_reason": "Thử"})
        second.post(
            f"/trips/{trip_id}/complete", json=at(7) | {"far_reason": "Thử"}, headers=kit.key()
        ).raise_for_status()
        settle()
    check("Xong chuyến thì xoá khoá", not await get_redis().exists(f"trip:{trip_id}:activity"))
    check(
        "Chuyến đã xong thì không còn gì để hiện",
        pair.post(f"/trips/{trip_id}/live-activity", json={}).json() is None,
    )

    _, worker = await rider_with(errand="live")
    second.post("/drivers/me/location", json=at(7))
    r = worker.post(
        "/trips",
        json={
            "pickup": at(7),
            "dropoff": at(7),
            "pickup_address": STREET,
            "errand": {"type": "charging", "stop": at(9), "stop_address": STREET},
        },
        headers=kit.key(),
    )
    r.raise_for_status()
    errand = r.json()["trip"]["id"]
    accept(second, errand)
    kit.begin(second, worker, errand, 7)
    settle()
    drive(second, errand, 7, 9)
    second.post(f"/trips/{errand}/errand/arrived", json=at(9)).raise_for_status()
    settle()
    second.post(f"/trips/{errand}/errand/done", json=at(9)).raise_for_status()
    settle()
    shown = cards(name("errand"))
    lines = [
        line(c)
        for c, after in zip(shown, [*shown[1:], {}], strict=True)
        if after.get("stage") != c["stage"]
    ]
    check(
        "Đi việc: từng chặng đúng lời",
        lines[-3:]
        == [
            "Đang đưa xe đi sạc điện, còn 1 phút",
            "Xe đang ở nơi sạc điện (reo)",
            "Đang đưa xe về, còn 6 phút (reo)",
        ],
        lines,
    )
    drive(second, errand, 9, 7)
    kit.finish(second, errand, 7).raise_for_status()

    print("\n== Thuê theo giờ")
    _, host = await rider_with(hire="live", hireswap="replace")
    hire, hire_swap = name("hire"), name("hireswap")
    second.post("/drivers/me/location", json=at(7))
    r = host.post(
        "/trips",
        json={
            "pickup": at(7),
            "dropoff": at(7),
            "pickup_address": STREET,
            "hourly": {"minutes": 120, "note": STREET},
        },
        headers=kit.key(),
    )
    r.raise_for_status()
    hired = r.json()["trip"]["id"]
    accept(second, hired)
    kit.begin(second, host, hired, 7)
    settle()

    async def gone(minutes: float) -> None:
        began = datetime.now(timezone.utc) - timedelta(minutes=minutes)
        async with SessionFactory() as db:
            await db.execute(
                update(Trip).where(Trip.id == uuid.UUID(hired)).values(started_at=began)
            )
            await db.commit()

    async def tick_now() -> None:
        await get_redis().zadd(TRIP_CARDS_DUE_KEY, {hired: 1})
        settle(2.5)

    start_card = cards(hire)[-1]
    check(
        "Mới nhận xe: còn 2 giờ và giờ hết gói, không số phút tới nơi",
        start_card["title"] == "Còn khoảng 2 giờ"
        and re.fullmatch(r"Hết gói 2 giờ lúc \d\d:\d\d", start_card["text"])
        and "minutes" not in start_card,
        start_card,
    )
    base = len(got)
    for north in (7.2, 7.4, 7.2, 7):
        ping(second, hired, north)
    settle(0.5)
    spot = host.get(f"/trips/{hired}/driver-location").json()
    check(
        "Xe chạy loanh quanh thì thẻ không đổi, app không có số phút",
        not seen(hire, base) and not spot.get("eta_minutes"),
        (seen(hire, base), spot),
    )
    await gone(50)
    await tick_now()
    later = cards(hire, base)
    check(
        "Đi được 50 phút: còn khoảng 1 giờ 15 phút, im lặng, chỉ máy có thẻ",
        [(c["title"], c["progress"], c["alert"]) for c in later]
        == [("Còn khoảng 1 giờ 15 phút", "41", "0")]
        and not seen(hire_swap, base),
        later,
    )
    base = len(got)
    await gone(106)
    for _ in range(80):
        settle(0.5)
        if any(c["alert"] == "1" for c in cards(hire, base)):
            break
    warned = [c for c in cards(hire, base) if c["alert"] == "1"]
    check(
        "Còn dưới 15 phút: báo một lần có tiếng, kèm giá thêm giờ",
        len(warned) == 1
        and warned[0]["title"] == "Còn khoảng 15 phút"
        and re.fullmatch(r"Từ \d\d:\d\d tính thêm [\d.]+đ mỗi phút", warned[0]["text"])
        and len(seen(hire_swap, base)) == 1,
        (warned, seen(hire_swap, base)),
    )
    base = len(got)
    await gone(125.2)
    await tick_now()
    clock = host.get(f"/trips/{hired}").json()["hire"]
    over = cards(hire, base)[-1]
    fee = f"{int(float(clock['overtime_fee'])):,}đ".replace(",", ".")
    check(
        "Quá giờ: phí khớp app",
        over["title"] == "Đã quá giờ thuê"
        and over["text"][10:].startswith(f"phí thêm giờ {fee}, ")
        and clock["overtime_minutes"] == 6,
        (over, clock),
    )
    for _ in range(80):
        if any(c["alert"] == "1" for c in cards(hire, base)):
            break
        settle(0.5)
    due = await get_redis().zscore(TRIP_CARDS_DUE_KEY, hired)
    check("Quá giờ: năm phút mới cập nhật một lần", due and 200 < due - time.time() < 312, due)
    base = len(got)
    kit.finish(second, hired, 7).raise_for_status()
    settle()
    closing = cards(hire, base)
    check(
        "Hết giờ thuê rồi cất thẻ",
        closing[0]["title"] == "Hết giờ thuê" and closing[-1]["op"] == "end",
        closing,
    )

    print("\n== Sạc qua đêm")
    _, sleeper = await rider_with(night="live", nightswap="replace")
    night = name("night")
    second.post("/drivers/me/location", json=at(7))
    r = sleeper.post(
        "/trips",
        json={
            "pickup": at(7),
            "dropoff": at(7),
            "pickup_address": STREET,
            "errand": {
                "type": "charging",
                "stop": at(9),
                "stop_address": STREET,
                "overnight": True,
                "key_spot": KEYS,
            },
        },
        headers=kit.key(),
    )
    r.raise_for_status()
    errand = r.json()["trip"]["id"]
    accept(second, errand)
    ping(second, errand, 7)
    second.post(f"/trips/{errand}/arrived", json=at(7)).raise_for_status()
    settle()
    check(
        "Tới nhận xe: nhắc xác nhận mã trước khi giao xe",
        cards(night)[-1]["text"] == "Xác nhận đúng mã rồi mới giao xe",
        cards(night)[-1],
    )
    code = second.get(f"/trips/{errand}/meet-code").json()["qr_token"]
    sleeper.post(f"/trips/{errand}/verify-qr", json={"qr_token": code}).raise_for_status()
    settle()
    due = f"{int(float(sleeper.get(f'/trips/{errand}').json()['amount_due'])):,}đ".replace(",", ".")
    check(
        "Quét đúng mã: nhắc trả tiền trước, có tiếng, không nói phí chờ",
        cards(night)[-1]["text"] == f"Trả tài xế {due} rồi giao xe"
        and any(c["alert"] == "1" and c["title"] == "Tài xế đã tới điểm đón" for c in cards(night)),
        cards(night),
    )
    second.post(f"/trips/{errand}/prepaid", headers=kit.key()).raise_for_status()
    settle()
    check(
        "Trả xong: thôi nhắc tiền",
        cards(night)[-1]["text"] == "Giao xe và chìa khoá là xong phần bạn",
        cards(night)[-1],
    )
    base = len(got)
    kit.handover.submit(second, errand, "pickup").raise_for_status()
    settle()
    drive(second, errand, 7, 9)
    second.post(f"/trips/{errand}/errand/arrived", json=at(9)).raise_for_status()
    settle()
    second.post(f"/trips/{errand}/errand/done", json=at(9)).raise_for_status()
    settle()
    asleep = cards(night, base)
    check(
        "Khách ngủ: thẻ vẫn đổi từng chặng nhưng không reo lần nào",
        [
            c["stage"]
            for c, before in zip(asleep, [{}, *asleep], strict=False)
            if c["stage"] != before.get("stage")
        ]
        == ["errand_out", "errand_wait", "errand_back"]
        and all(c["alert"] == "0" for c in asleep)
        and next(c for c in asleep if c["stage"] == "errand_wait")["text"]
        == "Sạc xong xe về chỗ đỗ",
        [(c["stage"], line(c), c["text"]) for c in asleep],
    )
    drive(second, errand, 9, 7)
    for _ in range(2):
        kit.handover.submit(second, errand, "dropoff")
    base = len(got)
    done = second.post(f"/trips/{errand}/complete", json=at(7), headers=kit.key())
    settle()
    last = [m for m in seen(night, base) if m["data"].get("type") != "trip_live"]
    check(
        "Xe về chỗ đỗ: cất thẻ, báo một tin không tiếng",
        done.status_code == 200
        and [c["op"] for c in cards(night, base)] == ["end"]
        and [m["android"]["notification"].get("channel_id") for m in last] == ["quiet"]
        and "sound" not in last[0]["android"]["notification"],
        (done.text[:200], seen(night, base)),
    )
    second.post("/drivers/me/offline")

    print("\n== Đăng xuất")

    def session(user_id, role: UserRole, label: str, card: str | None):
        family = uuid.uuid4().hex
        token = create_access_token(str(user_id), role.value, family=family)
        client = httpx.Client(
            base_url=bases[0] + "/api/v1", headers={"Authorization": f"Bearer {token}"}, timeout=30
        )
        body = {"token": name(label), "platform": "android"} | ({"card": card} if card else {})
        client.post("/notifications/devices", json=body).raise_for_status()
        return client, create_refresh_token(str(user_id), role.value, family=family)

    def log_out(refresh: str) -> int:
        return httpx.post(
            bases[0] + "/api/v1/public/auth/logout", json={"refresh_token": refresh}, timeout=30
        ).status_code

    async def alive(label: str) -> bool:
        async with SessionFactory() as db:
            return bool(
                await db.scalar(select(PushToken.is_active).where(PushToken.token == name(label)))
            )

    owner_id, _ = await kit.person(UserRole.RIDER, CALLER)
    here, here_out = session(owner_id, UserRole.RIDER, "may1", "live")
    there, there_out = session(owner_id, UserRole.RIDER, "may2", "live")
    third_id, third = await driver_at(0)
    trip_id = book(here, 4, 9)
    accept(third, trip_id)
    settle()
    key = TRIP_ACTIVITY_KEY.format(trip_id=trip_id)
    there.post(f"/trips/{trip_id}/live-activity", json={"token": "cd" * 32}).raise_for_status()
    check("Đăng xuất máy một", log_out(here_out) == 204)
    check(
        "Máy một thôi nhận tin, máy hai và khoá của máy hai còn nguyên",
        not await alive("may1")
        and await alive("may2")
        and (await get_redis().get(key) or "").endswith("cd" * 32),
    )
    base = len(got)
    drive(third, trip_id, 0, 1.5)
    check(
        "Thẻ chỉ còn chạy ở máy hai",
        cards(name("may2"), base) and not seen(name("may1"), base),
        (seen(name("may1"), base), seen(name("may2"), base)),
    )
    log_out(there_out)
    check("Máy hai đăng xuất: khoá của chuyến cũng mất", not await get_redis().exists(key))
    here, _ = session(owner_id, UserRole.RIDER, "may1", "live")
    base = len(got)
    drive(third, trip_id, 1.5, 2.2)
    check(
        "Đăng nhập lại thì thẻ chạy tiếp ở máy một, máy hai im",
        cards(name("may1"), base) and not seen(name("may2"), base),
        (seen(name("may1"), base), seen(name("may2"), base)),
    )
    _, third_out = session(third_id, UserRole.DRIVER, "xe1", None)
    session(third_id, UserRole.DRIVER, "xe2", None)
    log_out(third_out)
    check("App tài xế cũng vậy", not await alive("xe1") and await alive("xe2"))
    here.post(f"/trips/{trip_id}/cancel", json={"reason": "Đổi ý"}, headers=kit.key())
    settle()

    print("\n== FCM treo, 30 chuyến cùng chạy")
    rides = []
    async with SessionFactory() as db:
        for i in range(30):
            pair = [
                User(phone=kit.phone(), full_name=CALLER, role=role, phone_verified=True)
                for role in (UserRole.DRIVER, UserRole.RIDER)
            ]
            db.add_all(pair)
            await db.flush()
            begin, mid, end = (at(20 + i + d) for d in (0, 4, 9))
            db.add(
                DriverProfile(
                    user_id=pair[0].id,
                    license_number=uuid.uuid4().hex[:12],
                    current_lat=begin["lat"],
                    current_lng=begin["lng"],
                )
            )
            db.add(
                PushToken(
                    user_id=pair[1].id, token=name(f"treo{i}"), platform="android", card="live"
                )
            )
            trip = Trip(
                rider_id=pair[1].id,
                driver_id=pair[0].id,
                status=TripStatus.DRIVER_ARRIVING,
                pickup_lat=mid["lat"],
                pickup_lng=mid["lng"],
                dropoff_lat=end["lat"],
                dropoff_lng=end["lng"],
                time_band=next(iter(TimeBand)),
                distance_km=5,
                duration_minutes=15,
                estimated_fare=100_000,
            )
            db.add(trip)
            await db.flush()
            rides.append([str(trip.id), *(create_access_token(str(u.id), u.role) for u in pair)])
        await db.commit()
    took: list[float] = []
    codes: set[int] = set()

    async def hit(client, path: str, token: str, body: dict) -> httpx.Response:
        began = time.perf_counter()
        r = await client.post(path, json=body, headers={"Authorization": f"Bearer {token}"})
        took.append(time.perf_counter() - began)
        codes.add(r.status_code)
        return r

    answering.clear()
    await get_redis().zadd(TRIP_CARDS_DUE_KEY, {ride[0]: 1 for ride in rides})
    async with httpx.AsyncClient(base_url=bases[0] + "/api/v1", timeout=60) as client:
        for lap in range(8):
            await asyncio.gather(
                *(
                    hit(client, f"/trips/{t}/gps-ping", driving, at(20 + i + lap * 0.28))
                    for i, (t, driving, _) in enumerate(rides)
                )
            )
            await asyncio.sleep(1)
        check(
            "GPS không chờ FCM: mọi lượt dưới 1,5 giây, không lỗi",
            codes == {204} and max(took) < 1.5,
            (codes, max(took)),
        )
        most = max(sum(t <= x < t + 4.5 for x in hung) for t in hung)
        check("Lượt gửi treo cùng lúc không quá 8 mỗi tiến trình", 8 <= most <= 16, most)
        took.clear()
        opened = await asyncio.gather(
            *(hit(client, f"/trips/{t}/live-activity", owner, {}) for t, _, owner in rides[:6])
        )
        arrived = await asyncio.gather(
            *(
                hit(client, f"/trips/{t}/arrived", driving, at(24 + i))
                for i, (t, driving, _) in enumerate(rides[:6])
            )
        )
        check(
            "Mở thẻ và báo tới nơi cũng không chờ",
            all(r.status_code == 200 for r in [*opened, *arrived])
            and all(r.json()["op"] == "show" for r in opened)
            and max(took) < 1.5,
            ([r.text[:90] for r in [*opened, *arrived]], max(took)),
        )
    answering.set()
    base = len(got)
    for _ in range(60):
        settle(0.5)
        missing = [i for i in range(30) if not cards(name(f"treo{i}"), base)]
        if not missing:
            break
    check("FCM sống lại thì lượt nhắc kế tiếp gửi đủ cho 30 máy", not missing, missing)
    latest = [cards(name(f"treo{i}"))[-1]["stage"] for i in range(6)]
    check("Bản gửi lại là bản mới nhất", set(latest) == {"arrived"}, latest)
    held = rides[10]
    async with (
        get_redis().lock(TRIP_CARD_LOCK_KEY.format(trip_id=held[0]), timeout=30),
        httpx.AsyncClient(base_url=bases[0] + "/api/v1", timeout=30) as client,
    ):
        r = await hit(client, f"/trips/{held[0]}/live-activity", held[2], {})
    check("Khoá thẻ đang bận: vẫn trả thẻ hiện có", r.status_code == 200 and r.json(), r.text)
    async with SessionFactory() as db:
        await db.execute(
            update(Trip)
            .where(Trip.id.in_([uuid.UUID(ride[0]) for ride in rides]))
            .values(status=next(iter(TERMINAL_TRIP_STATUSES)))
        )
        await db.commit()

    print("\n== Riêng tư và mặc định")
    shown = [
        " ".join((*words(m), m["data"].get("stale_title", ""), m["data"].get("stale_text", "")))
        for _, token, m in got
        if mark in token and token not in (old, old_expo)
    ]
    leaks = [x for x in shown if PRIVATE.search(x)]
    check("Máy có thẻ: không tên, địa chỉ, biển số, số điện thoại", shown and not leaks, leaks)
    fields = {k for _, _, m in got for k in m["data"] if m["data"].get("type") == "trip_live"}
    check("Không có toạ độ trong tin", not {"lat", "lng", "goal", "driver"} & fields, fields)
    defaults = Settings.model_fields
    check(
        "Mặc định: 45 giây giữa hai lần đổi phút, 2 phút nhắc lại, 5 phút là cũ",
        [defaults[f"LIVE_CARD_{k}_SECONDS"].default for k in ("GAP", "REFRESH", "STALE", "KEEP")]
        == [45, 120, 300, 2700],
    )
    check("Chưa có tài khoản Apple thì không gọi APNs", not apns.enabled())
    settings.APNS_KEY_B64 = base64.b64encode(
        pem(ec.generate_private_key(ec.SECP256R1())).encode()
    ).decode()
    settings.APNS_KEY_ID = settings.APNS_TEAM_ID = "THU1234567"
    body = apns._body(1_800_000_000_123, first)
    check(
        "APNs: gói cập nhật đúng khuôn, khoá ký được",
        apns.enabled()
        and apns._bearer().count(".") == 2
        and body["aps"]["event"] == "update"
        and body["aps"]["timestamp"] == 1_800_000_000
        and body["aps"]["stale-date"] == 1_800_000_300
        and body["aps"]["content-state"]["card"]["minutes"] == "12"
        and apns._body(1_800_000_000_123, None)["aps"]["event"] == "end",
        body,
    )
    settings.APNS_HOST = phones
    told = [await apns.update(t, 1, first) for t in ("ok", "gone", "loi")]
    check("APNs: chỉ 200 là đã hiện, 410 là khoá chết", told == ["shown", "gone", "failed"], told)
    sends: list[list[str]] = []

    async def recorder(rows, **_) -> PushResult:
        sends.append([row.token for row in rows])
        return PushResult(delivered=len(rows))

    real, notifications.send_to = notifications.send_to, recorder
    devices = [
        PushToken(user_id=rider_id, token=t, platform=p, card=c)
        for t, p, c in (("android", "android", "live"), ("iphone", "ios", "replace"))
    ]
    card = {"rev": 1, "stage": "arrived", "title": "a", "text": "b"}

    async def through(token: str) -> set[str]:
        sends.clear()
        parcel = live_card.Parcel(str(uuid.uuid4()), card, devices, activity=f"x:{token}")
        await live_card._deliver(parcel)
        return {t for group in sends for t in group}

    check("APNs nhận rồi thì iPhone không nhận thêm thông báo", await through("ok") == {"android"})
    everyone = {"android", "iphone"}
    check("APNs từ chối thì vẫn báo đủ máy", await through("loi") == everyone)
    settings.APNS_HOST = "http://127.0.0.1:9"
    check("APNs không nối được thì vẫn báo đủ máy", await through("ok") == everyone)
    settings.APNS_KEY_B64 = "hong"
    apns._signed = (0.0, "")
    check("Khoá Apple hỏng thì vẫn báo đủ máy", await through("ok") == everyone)
    notifications.send_to = real
    print("\nTrình tự thẻ của chuyến trọn vòng:")
    for card in cards(full):
        print(
            f"  {card['op']:4} {card.get('progress', '-'):>3}  {line(card)} | {card.get('text', '')}"
        )
    await engine.dispose()
    _ = live_card, driver_id, other_id
    print(f"\nKẾT QUẢ: {sum(kit.results)}/{len(kit.results)} đạt")
    return all(kit.results)


def main() -> int:
    if sys.argv[1:2] == ["serve"]:
        serve(int(sys.argv[2]), sys.argv[3])
        return 0
    phones = ThreadingHTTPServer(("127.0.0.1", 0), Phone)
    threading.Thread(target=phones.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{phones.server_port}"
    bases, children = start(url)
    try:
        import httpx

        for base in bases:
            for _ in range(100):
                try:
                    httpx.get(f"{base}/healthz", timeout=1)
                    break
                except httpx.HTTPError:
                    time.sleep(0.2)
        return 0 if asyncio.run(run(bases, url)) else 1
    finally:
        for child in children:
            child.terminate()
            child.wait(15)
        phones.shutdown()


if __name__ == "__main__":
    assert Path("app").is_dir()
    sys.exit(main())
