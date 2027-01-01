import asyncio
import contextlib
import os
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import gettempdir

import httpx

from app.core.constants import UserRole
from app.core.exceptions import ConflictError
from app.core.money import vnd
from app.database import SessionFactory
from app.domains.company import ledger
from app.domains.loyalty import service as loyalty
from app.domains.loyalty.models import RiderOrder
from app.domains.parties import service as parties
from app.domains.parties.models import Party
from app.domains.parties.schemas import PartyIn
from app.domains.partners.models import Partner
from app.domains.trips.models import TripGpsLog
from app.domains.users import erasure
from app.domains.users.models import User
from scripts.books_e2e import BANK_KEY, money_in, ok, outer, refused, run, serve, setup, sql
from scripts.chain_e2e import at, begin, key, person, wait_offer
from scripts.company_audit import BASE, check, results

HEADS = {"Authorization": f"Apikey {BANK_KEY}"}
FULL = "Ngân sách của tiệc này đã dùng hết"


def ops(client: httpx.Client) -> httpx.Client:
    return httpx.Client(
        base_url=f"{BASE}/api/v1/ops",
        headers={"Authorization": client.headers["Authorization"]},
        timeout=40,
    )


def rider(name: str = "Khách") -> httpx.Client:
    return run(person(UserRole.RIDER, name))[1]


def draft(budget: int = 1_000_000, cap: int = 200_000, **more) -> dict:
    return {
        "event_name": "Tiệc cuối năm",
        "event_at": (ledger.day_start(ledger.today()) + timedelta(hours=1)).isoformat(),
        "budget": budget,
        "cap": cap,
        "contact": "Người đặt thử",
        **more,
    }


def booking(km: float, code: str | None) -> dict:
    return {
        "pickup": at(0),
        "pickup_address": "Đón",
        "dropoff": at(km),
        "dropoff_address": "Trả",
        "promo_code": code,
    }


def book(client: httpx.Client, km: float, code: str | None) -> httpx.Response:
    return client.post("/trips", json=booking(km, code), headers=key())


def cancel(client: httpx.Client, trip_id: str) -> None:
    ok(client.post(f"/trips/{trip_id}/cancel", json={"reason": "thử"}, headers=key()))


class Books:
    def __init__(self, who: dict):
        self.sales, self.cashier = ops(who["sales"]), ops(who["accountant"])
        self.boss, self.calls = ops(who["super_admin"]), ops(who["call_center"])
        self.marketing = ops(who["marketing"])

    def party(self, budget: int = 1_000_000, cap: int = 200_000, **more) -> dict:
        made = ok(self.sales.post("/parties", json=draft(budget, cap, **more), headers=key()))
        money_in(f"T{uuid.uuid4().hex[:10]}", budget, made["id"] and self.note(made["id"]))
        return self.see(made["id"])

    def note(self, party_id: str) -> str:
        return f"GOAN {self.mh(party_id)}"

    def mh(self, party_id: str) -> str:
        found = "SELECT o.code FROM rider_orders o JOIN parties p ON p.order_id = o.id"
        return str(run(sql(f"{found} WHERE p.id = :p", p=uuid.UUID(party_id)))[0][0])

    def see(self, party_id: str) -> dict:
        return ok(self.sales.get(f"/parties/{party_id}"))

    def save(self, party_id: str, body: dict) -> httpx.Response:
        return self.sales.put(f"/parties/{party_id}", json=body | {"seen": self.version(party_id)})

    def version(self, party_id: str) -> str:
        return self.see(party_id)["version"]

    def tonight(self) -> dict:
        return ok(self.boss.get("/company/nights?days=2"))[-1]

    def money(self, party_id: str) -> tuple[int, int, int]:
        p = self.see(party_id)
        return int(p["used"]), int(p["held"]), int(p["left"])

    def gap(self) -> str:
        ok(self.cashier.get("/company/funds"))
        b01 = ok(self.cashier.get(f"/company/books/b01?year={ledger.today().year}"))
        return b01["gap"]


def sums(code: str) -> tuple[int, int]:
    row = run(
        sql(
            "SELECT p.budget, coalesce(sum(r.discount_amount) "
            "FILTER (WHERE r.status IN ('reserved', 'applied')), 0) FROM promotions p "
            "LEFT JOIN promotion_redemptions r ON r.promotion_id = p.id "
            "WHERE p.code = :c GROUP BY p.budget",
            c=code,
        )
    )[0]
    return int(row[0]), int(row[1])


def entries(source: str) -> list[tuple[str, int]]:
    rows = run(
        sql(
            "SELECT category, amount FROM company_entries WHERE description LIKE :d "
            "AND voided_at IS NULL ORDER BY created_at",
            d=f"%{source}%",
        )
    )
    return [(c, int(a)) for c, a in rows]


def account(client: httpx.Client) -> uuid.UUID:
    return uuid.UUID(ok(client.get("/users/me"))["id"])


async def flood(n: int, user_id: uuid.UUID | None, **more) -> None:
    async with SessionFactory() as db:
        for _ in range(n):
            order = RiderOrder(
                id=uuid.uuid4(),
                user_id=user_id,
                kind="party",
                amount=Decimal(1_000_000),
                code="MH" + loyalty.random_code(6),
            )
            db.add(order)
            await db.flush()
            fields = draft() | {"event_at": datetime.now(UTC)} | more
            fields.pop("budget")
            db.add(Party(order_id=order.id, token=uuid.uuid4().hex[:22], **fields))
        await db.commit()


async def crowd(user_id: uuid.UUID, n: int) -> None:
    gate = asyncio.Barrier(n)

    async def one() -> None:
        async with SessionFactory() as db:
            user = await db.get_one(User, user_id)
            await gate.wait()
            with contextlib.suppress(ConflictError):
                await parties.create(db, PartyIn.model_validate(body), user=user)

    body = {k: v for k, v in draft().items() if k != "contact"}
    await asyncio.gather(*(one() for _ in range(n)))


def finding(b: Books) -> None:
    host = rider("Nguyễn Đặng Tìm")
    me = account(host)
    body = {k: v for k, v in draft().items() if k != "contact"}
    run(crowd(me, 8))
    made = ok(host.get("/parties"))
    check("Tám lần tạo gói cùng lúc: chỉ ba gói chưa trả", len(made) == 3, len(made))
    full = host.post("/parties", json=body, headers=key())
    refused("  gói thứ tư bị chặn, lời rõ", full)
    check("  lời nhắn nói số gói", "3 gói chưa trả tiền" in full.text, full.text)
    refused("Người khác không bỏ được gói", rider().post(f"/parties/{made[0]['id']}/drop"), 404)
    ok(host.post(f"/parties/{made[0]['id']}/drop"), 204)
    paid = ok(host.post("/parties", json=body, headers=key()))
    check("Bỏ một gói thì tạo được gói khác", paid["state"] == "waiting")
    money_in(f"TIM{uuid.uuid4().hex[:8]}", 1_000_000, b.note(paid["id"]))
    refused("Đã trả tiền thì không bỏ được", host.post(f"/parties/{paid['id']}/drop"))
    ended = made[1]["id"]
    check("Chưa trả tiền thì còn lại là 0đ", made[1]["left"] == "0", made[1]["left"])
    move = "UPDATE parties SET event_at = now() - interval '40 days' WHERE id = :p"
    run(sql(move, p=uuid.UUID(ended)))
    old = ok(host.get(f"/parties/{ended}"))
    check(
        "Quá hạn chưa trả: ghi rõ, không có số dư", (old["state"], old["left"]) == ("expired", "0")
    )
    more = [host.post("/parties", json=body, headers=key()).is_success for _ in range(3)]
    check("  gói quá hạn không tính vào mức ba gói", more == [True, True, False], more)

    past = datetime.now(UTC) - timedelta(days=50)
    run(flood(30, me, event_at=past))
    run(flood(205, None))
    mine = ok(host.get("/parties"))
    check("App: gói đã trả không bị gói chưa trả đẩy mất", paid["id"] in {p["id"] for p in mine})

    def every(**params) -> tuple[list[str], dict]:
        ids: list[str] = []
        while True:
            page = ok(b.sales.get("/parties", params={"limit": 100, "offset": len(ids), **params}))
            if not page["items"]:
                return ids, page
            ids += [p["id"] for p in page["items"]]

    ids, last = every()
    total = run(sql("SELECT count(*) FROM parties"))[0][0]
    check(
        "Console: lật trang thấy đủ mọi gói", len(set(ids)) == len(ids) == total, (len(ids), total)
    )
    check(
        "  tổng và số theo trạng thái khớp", last["total"] == sum(last["counts"].values()) == total
    )
    live, page = every(group="live")
    check("  mục Đang chạy có gói đã trả", paid["id"] in live and len(live) == page["total"])
    code, phone = b.see(paid["id"])["code"], run(sql("SELECT phone FROM users WHERE id = :u", u=me))
    for what, q in (
        ("mã tiệc", code.lower()),
        ("mã chuyển khoản", b.note(paid["id"])),
        ("tên không dấu", "nguyen dang tim"),
        ("số điện thoại", phone[0][0]),
    ):
        hits, page = every(q=q)
        check(
            f"  tìm theo {what}",
            paid["id"] in hits and page["total"] == len(hits) < 40,
            (q, len(hits), page["total"]),
        )
    check("  gõ nửa số điện thoại không dò ra khách", not every(q=phone[0][0][:7])[0])
    refused("  ô tìm có ký tự rỗng", b.sales.get("/parties", params={"q": "a\x00"}), 422)
    for path in ("/t/b/%00", "/t/b/%00/in", "/t/q/%00", "/t/q/%00/in", "/t/%00", "/t/l/%00"):
        check(f"  {path} là 404", httpx.get(f"{BASE}{path}").status_code == 404)

    soon = b.party(event_at=(datetime.now(UTC) + timedelta(days=9)).isoformat())
    opens = datetime.fromisoformat(soon["starts_at"]).astimezone(
        ledger.ZoneInfo("Asia/Ho_Chi_Minh")
    )
    text = httpx.get(soon["link"].replace(soon["link"].split("/t/")[0], BASE)).text
    check("Trang tiệc sắp tới ghi giờ mã mở", f"{opens:%H:%M} ngày {opens:%d/%m/%Y}" in text)


def rush(b: Books) -> None:
    guests = [rider() for _ in range(30)]
    for cap, counts in ((200_000, [200_000] * 5), (300_000, [300_000] * 3 + [100_000])):
        party = b.party(1_000_000, cap)
        code = party["code"]
        with ThreadPoolExecutor(30) as pool:
            answers = list(pool.map(lambda g, c=code: book(g, 45, c), guests))
        won = [(g, r.json()["trip"]) for g, r in zip(guests, answers, strict=True) if r.is_success]
        lost = [r for r in answers if not r.is_success]
        held = sorted((vnd(t["discount_amount"]) for _, t in won), reverse=True)
        check(f"30 khách đặt cùng lúc, mức {cap}: chỉ giữ đúng ngân sách", held == counts, held)
        check("  tổng đã giữ bằng ngân sách", sums(code) == (1_000_000, 1_000_000), sums(code))
        said = {r.json()["error"]["message"] for r in lost}
        check("  người hụt được báo hết ngân sách", said == {FULL} and len(lost) == 30 - len(won))
        with ThreadPoolExecutor(30) as pool:
            list(pool.map(lambda w: cancel(w[0], w[1]["id"]), won))
        check("  huỷ hết thì ngân sách đầy lại", b.money(party["id"]) == (0, 0, 1_000_000))


async def drive(trip_id: str, end: float) -> None:
    async with SessionFactory() as db:
        start = datetime.now(UTC)
        for step in range(11):
            spot = at(end * step / 10)
            when = start + timedelta(milliseconds=step)
            row = TripGpsLog(trip_id=uuid.UUID(trip_id), recorded_at=when, **spot)
            db.add(row)
        await db.commit()


def ride(b: Books) -> None:
    driver_id, driver = run(person(UserRole.DRIVER, "Tài Xế Tiệc"))
    ok(driver.post("/drivers/me/online", json=at(0)))

    def go(guest: httpx.Client, km: float, end: float, code: str) -> tuple[dict, dict, str]:
        ok(driver.post("/drivers/me/location", json=at(0)))
        trip_id = ok(book(guest, km, code))["trip"]["id"]
        if not wait_offer(driver, trip_id, seconds=15):
            check("Tài xế được mời chuyến của khách tiệc", False)
            raise SystemExit(1)
        ok(driver.post(f"/matching/trips/{trip_id}/accept"))
        begin(driver, guest, trip_id, 0)
        run(drive(trip_id, end))
        why = {"far_reason": "Khách xuống sớm"} if abs(end - km) > 0.1 else {}
        due = ok(driver.post(f"/trips/{trip_id}/payment-due", json=at(end) | why))
        again = ok(driver.request("DELETE", f"/trips/{trip_id}/payment-due"))
        check("  chạy tiếp rồi chốt lại vẫn đúng số", again["amount_due"] is None)
        twice = ok(driver.post(f"/trips/{trip_id}/payment-due", json=at(end) | why))
        check("  hai lần chốt cùng một số", twice["amount_due"] == due["amount_due"])
        done = ok(driver.post(f"/trips/{trip_id}/complete", json=at(end) | why, headers=key()))
        return due, done, trip_id

    party = b.party(1_000_000, 200_000)
    guest = rider("Khách Một")
    before, seen = b.tonight(), ok(b.boss.get("/overview"))
    due, done, trip_id = go(guest, 5, 5, party["code"])
    fare = vnd(done["fare"]["final_fare"])
    check("Cước dưới mức: tiệc trả hết, khách trả 0đ", due["amount_due"] == "0", due["amount_due"])
    check("  ngân sách trừ đúng cước", b.money(party["id"]) == (fare, 0, 1_000_000 - fare))
    after, now = b.tonight(), ok(b.boss.get("/overview"))
    commission = vnd(done["fare"]["platform_commission"])
    check(
        "  trang của Boss: GoAn giữ thêm đúng hoa hồng, không lỗ giả",
        vnd(after["kept"]) - vnd(before["kept"]) == commission > 0,
        (before, after, commission),
    )
    check(
        "  tiền tiệc không tính là GoAn giảm giá", now["discount_today"] == seen["discount_today"]
    )
    month = f"{ledger.today():%Y-%m}"
    sold = ok(b.boss.get(f"/company/marketing/report?period={month}"))
    check(
        "  báo cáo marketing không tính mã tiệc", not sold["vouchers"] and sold["discount"] == "0"
    )
    wallet = run(
        sql(
            "SELECT type::text, sum(amount) FROM wallet_transactions WHERE trip_id = :t GROUP BY 1",
            t=uuid.UUID(trip_id),
        )
    )
    kinds = {k.lower(): int(v) for k, v in wallet}
    share = fare * 80 // 100
    hold = vnd(done["escrow_deducted"])
    check("  tài xế được chia 80% cước", vnd(done["fare"]["driver_payout"]) == share, done["fare"])
    check("  ví cộng đủ, không trừ tiền mặt", kinds == {"trip_payout": share - hold}, kinds)
    row = ok(guest.get(f"/trips/{trip_id}"))
    check("  chuyến ghi đúng số tiệc trả", vnd(row["discount_amount"]) == fare)

    due, done, _ = go(guest, 45, 45, party["code"])
    second = vnd(done["fare"]["final_fare"])
    check("Cước trên mức: khách trả phần vượt", vnd(due["amount_due"]) == second - 200_000)
    left = 1_000_000 - fare - 200_000
    check("  ngân sách trừ đúng mức", b.money(party["id"]) == (fare + 200_000, 0, left))
    third = book(guest, 5, party["code"])
    said = third.json()["error"]["message"]
    check("Chuyến thứ ba của một khách bị từ chối", "hết lượt" in said, said)

    other = rider("Khách Hai")
    trip = ok(book(other, 30, party["code"]))["trip"]
    held = vnd(trip["discount_amount"])
    check("Giữ theo giá ước tính", b.money(party["id"])[1] == held == 200_000, held)
    cancel(other, trip["id"])
    due, done, _ = go(other, 9, 3, party["code"])
    low = vnd(done["fare"]["final_fare"])
    used = fare + 200_000 + low
    check(
        "Xuống sớm, cước thấp hơn: trừ số thật",
        b.money(party["id"]) == (used, 0, 1_000_000 - used),
        (low, used, b.money(party["id"]), done["fare"]),
    )
    due, done, _ = go(other, 3, 9, party["code"])
    high = vnd(done["fare"]["final_fare"])
    used += high
    check(
        "Đi xa hơn, cước cao hơn: trừ số thật",
        high > low and b.money(party["id"])[0] == used,
        (low, high, b.money(party["id"])),
    )

    seen = b.see(party["id"])
    check("Đủ 4 chuyến, mã vẫn chạy", (seen["trips"], seen["state"]) == (4, "active"), seen)

    small = b.party(1_000_000, 300_000)
    takers = [rider() for _ in range(4)]
    trips = [ok(book(g, 60, small["code"]))["trip"] for g in takers[:3]]
    last = rider("Khách Cuối")
    trip_id = ok(book(last, 60, small["code"]))["trip"]["id"]
    check("Còn 100.000đ thì giữ nốt 100.000đ", b.money(small["id"]) == (0, 1_000_000, 0))
    for g, t in zip(takers, trips, strict=False):
        cancel(g, t["id"])
    extra = ok(book(takers[3], 60, small["code"]))["trip"]
    cancel(last, trip_id)
    cancel(takers[3], extra["id"])

    trip_id = ok(book(last, 6, small["code"]))["trip"]["id"]
    wait_offer(driver, trip_id, seconds=15)
    ok(driver.post(f"/matching/trips/{trip_id}/accept"))
    before = b.money(small["id"])
    ok(driver.post(f"/trips/{trip_id}/cancel", json={"reason": "hỏng xe"}, headers=key()))
    back = ok(last.get(f"/trips/{trip_id}"))
    check(
        "Đổi tài xế: vẫn giữ đúng một phần",
        back["status"] == "matching" and b.money(small["id"]) == before,
        (back["status"], before, b.money(small["id"])),
    )
    run(
        sql(
            "UPDATE trips SET requested_at = requested_at - interval '2 days' WHERE id = :t",
            t=uuid.UUID(trip_id),
        )
    )
    for _ in range(40):
        row = ok(last.get(f"/trips/{trip_id}"))
        if row["status"] == "no_driver_found":
            break
        asyncio.run(asyncio.sleep(0.5))
    check(
        "Không có tài xế: trả lại ngân sách",
        b.money(small["id"]) == (0, 0, 1_000_000),
        row["status"],
    )
    back = ok(last.post(f"/trips/{trip_id}/retry-matching"))
    check("Tìm lại: giữ lại đúng số cũ", b.money(small["id"]) == before, b.money(small["id"]))
    check("  khách vẫn thấy số tiệc trả", vnd(back["discount_amount"]) == before[1], back)

    def lost() -> None:
        run(
            sql(
                "UPDATE trips SET requested_at = requested_at - interval '2 days' WHERE id = :t",
                t=uuid.UUID(trip_id),
            )
        )
        for _ in range(40):
            if ok(last.get(f"/trips/{trip_id}"))["status"] == "no_driver_found":
                return
            asyncio.run(asyncio.sleep(0.5))
        raise RuntimeError("Chuyến không hết giờ tìm")

    lost()
    lower = draft(1_000_000, 100_000)
    ok(b.save(small["id"], lower))
    ok(last.post(f"/trips/{trip_id}/retry-matching"))
    check("Hạ mức lúc chưa có tài xế: tìm lại theo mức mới", b.money(small["id"])[1] == 100_000)
    lost()
    ok(b.save(small["id"], draft(1_000_000, 300_000)))

    fill = [ok(book(g, 60, small["code"]))["trip"]["id"] for g in takers]
    check("  ngân sách đang giữ hết cho bốn khách", b.money(small["id"]) == (0, 1_000_000, 0))
    ok(driver.post("/drivers/me/online", json=at(0)))
    pick = {"driver_id": str(driver_id), "reason": "Khách gọi tổng đài"}
    told = b.calls.post(f"/trips/{trip_id}/desk-assign", json=pick)
    refused("Gán tay khi tiệc hết tiền bị chặn", told)
    said = told.json()["error"]["message"]
    check("  lời viết cho nhân viên", "Gọi khách" in said and "Bạn" not in said, said)
    for g, t in zip(takers, fill, strict=True):
        cancel(g, t)
    ok(b.calls.post(f"/trips/{trip_id}/desk-assign", json=pick))
    fare = vnd(ok(last.get(f"/trips/{trip_id}"))["discount_amount"])
    check(
        "Gán tay chuyến không có tài xế: giữ lại ngân sách",
        b.money(small["id"]) == (0, before[1], 1_000_000 - before[1]) and fare == before[1],
        (before, b.money(small["id"]), fare),
    )
    cancel(last, trip_id)

    near = ok(book(last, 5, small["code"]))["trip"]
    fill = [ok(book(g, 60, small["code"]))["trip"]["id"] for g in takers[:3]]
    check("Ngân sách giữ hết trước khi tài xế ở xa nhận", b.money(small["id"])[2] == 0)
    ok(driver.post("/drivers/me/online", json=at(-7)))
    wait_offer(driver, near["id"], seconds=20)
    ok(driver.post(f"/matching/trips/{near['id']}/accept"))
    far = ok(last.get(f"/trips/{near['id']}"))
    check(
        "Tài xế ở xa nhận, cước tăng: phần giữ không vượt ngân sách",
        vnd(far["estimated_fare"]) > vnd(near["estimated_fare"])
        and sums(small["code"]) == (1_000_000, 1_000_000),
        (near["estimated_fare"], far["estimated_fare"], sums(small["code"])),
    )
    for g, t in zip(takers, fill, strict=False):
        cancel(g, t)
    cancel(last, near["id"])

    ok(driver.post("/drivers/me/online", json=at(0)))
    trip_id = ok(book(takers[0], 5, small["code"]))["trip"]["id"]
    wait_offer(driver, trip_id, seconds=15)
    ok(driver.post(f"/matching/trips/{trip_id}/accept"))
    begin(driver, takers[0], trip_id, 0)
    past = "UPDATE promotions SET ends_at = now() - interval '1 minute' WHERE code = :c"
    run(sql(past, c=small["code"]))
    done = ok(driver.post(f"/trips/{trip_id}/complete", json=at(5), headers=key()))
    fare = vnd(done["fare"]["final_fare"])
    check("Mã hết hạn giữa đường: khách vẫn được trả", b.money(small["id"])[0] == fare)
    late = book(takers[1], 5, small["code"]).json()["error"]["message"]
    check("  chuyến mới thì báo hết hạn", "hết hạn" in late, late)
    check("  ví và sổ khớp nhau", b.gap() == "0", b.gap())
    ok(driver.post("/drivers/me/offline"))
    rewards = run(sql("SELECT count(*) FROM referral_rewards"))[0][0]
    flagged = run(sql("SELECT count(*) FROM fraud_review_queue WHERE reason LIKE '%chuyến đầu%'"))
    check("Mã tiệc không sinh thưởng giới thiệu, không bị nghi dùng mã mới", not rewards)
    check("  không vào hàng chờ gian lận", not flagged[0][0])


def finish_together(b: Books) -> None:
    for attempt in range(3):
        party = b.party(1_000_000, 200_000)
        code, pairs = party["code"], []
        for _ in range(6):
            driver, guest = run(person(UserRole.DRIVER, "Tài Xế Đêm"))[1], rider()
            ok(driver.post("/drivers/me/online", json=at(0)))
            trip_id = ok(book(guest, 3, code))["trip"]["id"]
            if not wait_offer(driver, trip_id, seconds=15):
                raise RuntimeError("Tài xế không được mời")
            ok(driver.post(f"/matching/trips/{trip_id}/accept"))
            begin(driver, guest, trip_id, 0)
            run(drive(trip_id, 45))
            pairs.append((driver, trip_id))
        run(sql("UPDATE promotions SET budget = 900000 WHERE code = :c", c=code))
        far = at(45) | {"far_reason": "Khách đổi điểm đến"}

        def call(step: str, pairs=pairs, far=far) -> list[dict]:
            with ThreadPoolExecutor(6) as pool:
                sent = [
                    pool.submit(d.post, f"/trips/{t}/{step}", json=far, headers=key())
                    for d, t in pairs
                ]
                return [ok(x.result()) for x in sent]

        dues = [vnd(t["amount_due"]) for t in call("payment-due")]
        held = sums(code)
        check(
            f"Sáu chuyến cùng chốt cước cao hơn lúc đặt, lần {attempt + 1}",
            held[1] == 900_000,
            held,
        )
        done = call("complete")
        paid = [vnd(d["trip"]["final_fare"]) - vnd(d["trip"]["discount_amount"]) for d in done]
        check("  kết thúc thu đúng số đã báo khách", paid == dues, (paid, dues))
        check("  tổng đã trả bằng đúng ngân sách", sums(code) == (900_000, 900_000), sums(code))
        for driver, _ in pairs:
            driver.post("/drivers/me/offline")
        run(sql("UPDATE promotions SET budget = 1000000 WHERE code = :c", c=code))


def owner_bonus(b: Books) -> None:
    owner_id, _ = run(person(UserRole.DRIVER, "Người Đưa Mã"))
    _, driver = run(person(UserRole.DRIVER, "Tài Xế Khác"))
    token = uuid.uuid4().hex[:12]

    async def point() -> None:
        async with SessionFactory() as db:
            place = Partner(name="Quán thử", type="restaurant", qr_code_token=token)
            place.created_by_driver_id = owner_id
            db.add(place)
            await db.commit()

    run(point())
    guest, party = rider(), b.party()
    ok(driver.post("/drivers/me/online", json=at(0)))
    body = booking(5, party["code"]) | {"restaurant_partner_qr_token": token}
    trip_id = ok(guest.post("/trips", json=body, headers=key()))["trip"]["id"]
    wait_offer(driver, trip_id, seconds=15)
    ok(driver.post(f"/matching/trips/{trip_id}/accept"))
    begin(driver, guest, trip_id, 0)
    fare = ok(driver.post(f"/trips/{trip_id}/complete", json=at(5), headers=key()))["fare"]
    paid = run(
        sql(
            "SELECT amount FROM wallet_transactions WHERE trip_id = :t AND driver_id = :d",
            t=uuid.UUID(trip_id),
            d=owner_id,
        )
    )
    want = (Decimal(fare["final_fare"]) * 3 / 100).quantize(Decimal(1), "ROUND_HALF_UP")
    check("Người đưa mã quán vẫn được 3% khi tiệc trả", [x[0] for x in paid] == [want], paid)
    ok(driver.post("/drivers/me/offline"))


def buying(b: Books) -> None:
    host, stranger = rider("Chủ Tiệc"), rider()
    offer = ok(host.get("/parties/offer"))
    check("App biết đang mở bán", offer["open"] and offer["caps"][0] == "100000", offer)
    body = {k: v for k, v in draft(3_000_000).items() if k != "contact"}
    for name, bad in (
        ("Ngân sách dưới 1 triệu", {"budget": 999_999}),
        ("Ngân sách trên 50 triệu", {"budget": 50_000_001}),
        ("Mức lạ", {"cap": 120_000}),
        ("Ngày đã qua", {"event_at": "2026-01-01T19:00:00+07:00"}),
    ):
        refused(f"{name} bị từ chối", host.post("/parties", json=body | bad), 400)
    once = key()
    made = ok(host.post("/parties", json=body, headers=once))
    twin = ok(host.post("/parties", json=body, headers=once))
    check("Gửi lại cùng khoá không tạo đơn thứ hai", twin["id"] == made["id"])
    check("Chưa trả tiền thì chưa có mã", made["code"] is None and made["state"] == "waiting")
    note = made["transfer"]["transfer_note"]
    check("  có nội dung chuyển khoản", note.startswith("GOAN MH"), note)
    refused("Người khác không xem được gói", stranger.get(f"/parties/{made['id']}"), 404)
    money_in(f"THIEU{uuid.uuid4().hex[:6]}", 2_999_999, note)
    check("Chuyển thiếu thì chưa chạy", ok(host.get(f"/parties/{made['id']}"))["code"] is None)
    refs = [f"DUA{uuid.uuid4().hex[:8]}" for _ in range(6)]
    with ThreadPoolExecutor(7) as pool:
        jobs = [pool.submit(money_in, r, 3_000_000, note) for r in refs]
        cash = {"amount": 3_000_000}
        hand = pool.submit(
            lambda: b.cashier.post(f"/parties/{made['id']}/paid", json=cash, headers=key())
        )
        for j in jobs:
            j.result()
    seen = ok(host.get(f"/parties/{made['id']}"))
    check("Sáu lần tiền về và một lần thu tay cùng lúc: một mã", seen["state"] == "active", seen)
    n = run(sql("SELECT count(*) FROM promotions WHERE kind = 'party' AND title = 'Tiệc cuối năm'"))
    matched = run(sql("SELECT count(*) FROM bank_transfers WHERE content = :n AND matched", n=note))
    once = n[0][0] == 1 and matched[0][0] + hand.result().is_success == 1
    check("  đúng một nguồn tiền được nhận, phần còn lại chờ trả khách", once, (n, matched))
    check("Sổ sách không lệch sau khi nhận tiền", b.gap() == "0", b.gap())
    listed = ok(host.get("/membership/orders"))
    check("Gói tiệc không lẫn vào đơn thẻ quà", listed == [], listed)

    token = seen["link"].rsplit("/", 1)[1]
    check("Mã trang không đoán được", len(token) >= 20, token)
    page = httpx.get(f"{BASE}/t/b/{token}")
    text = page.text
    shown = all(x in text for x in ("Tiệc cuối năm", seen["code"], "goan://party-code?code="))
    check("Trang của khách có tên tiệc, mã, nút mở app", page.status_code == 200 and shown)
    hidden = not any(x in text for x in ("3.000.000", "3000000", "ngân sách", "Ngân sách"))
    check(
        "  không lộ ngân sách",
        hidden and "3.000.000" not in httpx.get(f"{BASE}/t/b/{token}/in").text,
    )
    check("  có tờ in kèm mã QR", "<svg" in httpx.get(f"{BASE}/t/b/{token}/in").text)
    gone = httpx.get(f"{BASE}/t/b/khong-co")
    check("  mã lạ báo nhẹ nhàng", gone.status_code == 200 and "không còn dùng" in gone.text)
    found = ok(stranger.get(f"/parties/invite/{token}"))
    check("Quét trong app ra đúng mã", found["code"] == seen["code"])
    quote = ok(
        stranger.post("/promotions/check", json={"code": seen["code"].lower(), "fare": 133000})
    )
    check(
        "Báo giá: tiệc trả 133.000đ, khách trả 0đ",
        (quote["discount"], quote["fare_after"]) == ("133000", "0"),
    )
    check("  không lộ ngân sách", "budget" not in quote["promotion"])
    errand = booking(5, seen["code"]) | {
        "errand": {"type": "wash", "stop": at(5), "stop_address": "Gara"},
        "scheduled_at": (ledger.day_start(ledger.today()) + timedelta(hours=34)).isoformat(),
    }
    said = stranger.post("/trips", json=errand, headers=key())
    check("Đưa xe đi việc không dùng được mã", "đưa xe đi việc" in said.text, said.text[:120])

    user = run(
        sql("SELECT user_id FROM rider_orders WHERE code = :c", c=note.removeprefix("GOAN "))
    )[0][0]

    firm = {"company_name": "Công ty Riêng", "tax_code": "0100000009", "address": "9 Đường Riêng"}
    mine = draft(3_000_000, **firm) | {"email": "rieng@example.com", "phone": "0900000456"}
    ok(b.save(made["id"], mine))
    phone = run(sql("SELECT phone FROM users WHERE id = :u", u=user))[0][0]
    spaced = f"+84 {phone[1:4]} {phone[4:7]} {phone[7:]}"
    other = {"company_name": "Công ty Giữ Lại", "phone": spaced, "email": "ho@example.com"}
    beside = ok(b.sales.post("/parties", json=draft(**other), headers=key()))
    run(erase(user))
    left = b.see(made["id"])
    gone = {k: left[k] for k in ("company_name", "tax_code", "address", "contact", "email")}
    check("Xoá tài khoản thì gỡ tên tiệc", left["event_name"] == "Tiệc", left["event_name"])
    check("  gỡ hết người mua, công ty, địa chỉ", not any(gone.values()), gone)
    check("  không còn số điện thoại", not left["phone"] or "xoa" in left["phone"], left["phone"])
    desk_made = b.see(beside["id"])
    check(
        "  gói do nhân viên tạo cho số này cũng gỡ người liên hệ",
        not (desk_made["contact"] or desk_made["phone"] or desk_made["email"])
        and desk_made["company_name"] == "Công ty Giữ Lại",
        desk_made,
    )


async def erase(user: uuid.UUID) -> None:
    async with SessionFactory() as db:
        await erasure.erase(db, await db.get_one(User, user))


def desk(b: Books) -> None:
    sales, cashier = b.sales, b.cashier
    refused("Tổng đài không xem được", b.calls.get("/parties"), 403)
    refused("Marketing không xem được", b.marketing.get("/parties"), 403)
    refused("Kế toán không tạo được", cashier.post("/parties", json=draft()), 403)
    refused("Thiếu người mua", sales.post("/parties", json=draft() | {"contact": None}), 422)
    company = {
        "company_name": "Công ty Thử",
        "tax_code": "0100000000",
        "address": "1 Đường Thử",
        "email": "thu@example.com",
    }
    made = ok(sales.post("/parties", json=draft(2_000_000, **company), headers=key()))
    url = f"/parties/{made['id']}"
    refused(
        "Kinh doanh không tự bật được", sales.post(f"{url}/paid", json={"amount": 2_000_000}), 403
    )
    refused("Kế toán gõ sai số", cashier.post(f"{url}/paid", json={"amount": 1_999_999}))
    refused("Gõ thừa cũng không nhận", cashier.post(f"{url}/paid", json={"amount": 2_000_001}))
    check("  vẫn chưa có mã", b.see(made["id"])["code"] is None)
    edited = draft(2_500_000, 150_000, **company)
    check("Chưa trả tiền thì sửa được", ok(b.save(made["id"], edited))["budget"] == "2500000")
    stale = sales.put(url, json=edited | {"seen": made["version"]})
    refused("Hai người cùng sửa: bản cũ bị chặn", stale)
    check("  lời báo có người vừa sửa", "vừa sửa" in stale.text, stale.text)
    funds = {f["kind"]: f["id"] for f in ok(cashier.get("/company/funds"))}
    body = {"amount": 2_500_000, "fund_id": funds["bank"]}
    refused("Thu tay vào tài khoản có webhook bị chặn", cashier.post(f"{url}/paid", json=body))
    ok(cashier.post(f"{url}/paid", json={"amount": 2_500_000}, headers=key()))
    refused("Thu lần hai bị chặn", cashier.post(f"{url}/paid", json={"amount": 2_500_000}))
    mh = b.mh(made["id"])
    check("Một phiếu thu đúng số", entries(mh) == [("order_in", 2_500_000)], entries(mh))
    check("  sổ không lệch", b.gap() == "0", b.gap())
    money_in(f"TRE{uuid.uuid4().hex[:8]}", 2_500_000, f"GOAN {mh}")
    check("Tiền chuyển đến sau thành tiền chờ xử lý", b.see(made["id"])["budget"] == "2500000")
    check("  sổ vẫn không lệch", b.gap() == "0", b.gap())
    code = b.see(made["id"])["code"]
    refused(
        "Trang voucher không tắt được mã tiệc", sales.post(f"/promotions/{code}/deactivate"), 404
    )
    guest = rider()
    trip = ok(book(guest, 45, code))["trip"]
    refused("Đã có khách thì không huỷ", sales.post(f"{url}/void"))
    low = draft(1_000_000, 150_000, **company)
    refused("Hạ ngân sách khi đã nhận tiền", b.save(made["id"], low))
    refused("Đổi mức khi đã có khách", b.save(made["id"], edited | {"cap": 200_000}))
    refused("Hoàn quá phần còn lại", cashier.post(f"{url}/refund", json={"amount": 2_350_001}))
    refused("Kinh doanh không hoàn tiền được", sales.post(f"{url}/refund", json={"amount": 1}), 403)
    again = key()
    for _ in range(2):
        ok(cashier.post(f"{url}/refund", json={"amount": 1_350_000}, headers=again))
    check("Hoàn một phần, bấm hai lần chỉ hoàn một", b.money(made["id"]) == (0, 150_000, 1_000_000))
    both = [("order_in", 2_500_000), ("order_refund", 1_350_000)]
    check("  một phiếu chi", [x for x in entries(mh) if x[0] != "bank_in"] == both, entries(mh))
    check("  sổ không lệch", b.gap() == "0", b.gap())
    cancel(guest, trip["id"])
    ok(cashier.post(f"{url}/refund", json={"amount": 400_000}, headers=key()))
    renamed = draft(750_000, 150_000, **company) | {"event_name": "Tất niên đổi tên"}
    check(
        "Hoàn bớt rồi vẫn đổi tên tiệc được",
        ok(b.save(made["id"], renamed))["event_name"] == "Tất niên đổi tên",
    )
    run(sql("UPDATE promotions SET ends_at = now() - interval '1 day' WHERE code = :c", c=code))
    left = vnd(b.see(made["id"])["left"])
    check("Mã hết hạn: phần chưa dùng vẫn còn nguyên", left == 750_000, left)
    ok(cashier.post(f"{url}/refund", json={"amount": 750_000}, headers=key()))
    check("  kế toán vẫn hoàn được, hoàn hết thì gói tự huỷ", b.see(made["id"])["state"] == "void")
    refused("  mã không dùng được nữa", book(guest, 5, code), 400)
    check("  sổ không lệch", b.gap() == "0", b.gap())

    empty = ok(sales.post("/parties", json=draft(), headers=key()))
    check(
        "Huỷ gói chưa trả tiền", ok(sales.post(f"/parties/{empty['id']}/void"))["state"] == "void"
    )
    money_in(f"MUON{uuid.uuid4().hex[:8]}", 1_000_000, b.note(empty["id"]))
    check("  tiền về sau khi huỷ không bật lại", b.see(empty["id"])["code"] is None)

    party = b.party(1_000_000, 300_000)
    guests = [rider() for _ in range(12)]
    with ThreadPoolExecutor(16) as pool:
        booked = [pool.submit(book, g, 60, party["code"]) for g in guests]
        backs = [
            pool.submit(
                lambda: cashier.post(
                    f"/parties/{party['id']}/refund", json={"amount": 400_000}, headers=key()
                )
            )
            for _ in range(4)
        ]
    budget, taken = sums(party["code"])
    gone = 400_000 * sum(j.result().is_success for j in backs)
    wins = sum(j.result().is_success for j in booked)
    check(
        "Vừa đặt vừa hoàn tiền: không bao giờ vượt số còn lại",
        budget == 1_000_000 - gone and taken <= budget and bool(gone or wins),
        (budget, taken, gone, wins),
    )
    codes = {j.result().status_code for j in [*backs, *booked]}
    check("  không lỗi lạ", codes <= {200, 201, 400, 409}, codes)
    check("  sổ không lệch", b.gap() == "0", b.gap())


def closed(b: Books) -> None:
    port = int(BASE.rsplit(":", 1)[1]) + 1
    log = Path(gettempdir()) / f"party-closed-{uuid.uuid4().hex[:6]}.log"
    server = serve(port, os.environ | {"RIDER_STORE_OPEN": "false"}, log)
    try:
        guest = rider("Người Hỏi")
        guest.base_url = f"http://127.0.0.1:{port}/api/v1"
        check("Chưa mở bán thì app biết", not ok(guest.get("/parties/offer"))["open"])
        body = {k: v for k, v in draft().items() if k != "contact"}
        refused("  không tạo được đơn", guest.post("/parties", json=body, headers=key()))
        wish = body | {"name": "Người Hỏi", "phone": "0900000123", "company": "Công ty Thử"}
        refused(
            "  số điện thoại sai",
            guest.post("/parties/request", json=wish | {"phone": "12345678"}),
            422,
        )
        ok(guest.post("/parties/request", json=wish, headers=key()), 202)
        leads = [x for x in ok(b.sales.get("/company/leads")) if x["source"] == "app"]
        check(
            "  yêu cầu vào Đang chào mời", len(leads) == 1 and leads[0]["kind"] == "company", leads
        )
        lead = {"id": uuid.UUID(leads[0]["id"])}
        run(erase(account(guest)))
        kept = run(
            sql(
                "SELECT name, contact, phone, address, note, user_id FROM company_leads "
                "WHERE id = :id",
                **lead,
            )
        )[0]
        check("Xoá tài khoản gỡ luôn yêu cầu đã gửi", kept[0] == erasure.ERASED_NAME, kept)
        check("  kể cả khi để lại số khác", not any(kept[1:]), kept)
        guest = rider("Người Hỏi Nhiều")
        guest.base_url = f"http://127.0.0.1:{port}/api/v1"
        for _ in range(5):
            guest.post("/parties/request", json=wish, headers=key())
        refused(
            "  gửi dồn dập bị chặn", guest.post("/parties/request", json=wish, headers=key()), 429
        )
    finally:
        server.terminate()
        server.wait(timeout=20)
        log.unlink(missing_ok=True)


def main() -> int:
    who, _ = run(setup())
    b = Books(who)
    buying(b)
    finding(b)
    rush(b)
    ride(b)
    finish_together(b)
    owner_bonus(b)
    desk(b)
    closed(b)
    written = str(run(sql("SELECT payload FROM audit_logs WHERE path LIKE '%parties%'")))
    private = (
        "0100000009",
        "9 Đường Riêng",
        "rieng@example.com",
        "0900000456",
        "0900000123",
        "Người Hỏi",
        "Công ty Riêng",
        "ho@example.com",
    )
    leaked = [x for x in private if x in written]
    check("Nhật ký không giữ thông tin người mua", "budget" in written and not leaked, leaked)
    over = run(
        sql(
            "SELECT count(*) FROM promotions p WHERE p.budget IS NOT NULL AND p.budget < "
            "(SELECT coalesce(sum(r.discount_amount), 0) FROM promotion_redemptions r "
            "WHERE r.promotion_id = p.id AND r.status IN ('reserved', 'applied'))"
        )
    )[0][0]
    check("Không gói nào vượt ngân sách", over == 0, over)
    check("Cuối bài, sổ không lệch", b.gap() == "0", b.gap())
    print(f"  TỔNG: {sum(results)}/{len(results)}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    if os.environ.get("BOOKS_INNER"):
        sys.exit(main())
    os.environ |= {
        "RIDER_STORE_OPEN": "true",
        "BANK_BIN": "970436",
        "BANK_ACCOUNT_NO": "0000000000",
        "BANK_ACCOUNT_NAME": "GOAN THU",
        "DRIVER_CONTRACT_REQUIRED": "false",
    }
    sys.exit(outer("party_e2e", "uvicorn", "app.main:app", "--workers", "2"))
