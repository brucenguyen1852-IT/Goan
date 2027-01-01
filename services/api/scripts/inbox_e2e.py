import asyncio
import io
import secrets
import sys
import time
import uuid
from datetime import date, datetime, timedelta, timezone

import httpx
import numpy as np
from PIL import Image
from sqlalchemy import delete, func, insert, select, text, update

from app.config import settings
from app.core.constants import UserRole, UserStatus
from app.core.security import create_access_token
from app.database import SessionFactory, engine
from app.domains.company.marketing import campaigns, inbox, posts, templates
from app.domains.company.models import (
    CompanyNotice,
    MarketingCampaign,
    MarketingInbox,
    MarketingSend,
    NoticeRead,
)
from app.domains.trips.models import Trip
from app.domains.users import erasure
from app.domains.users.models import User
from app.integrations import email as mailer
from app.integrations.push import get_push
from app.workers import tasks
from scripts import marketing_e2e as m

check, job, rider, results = m.check, m.job, m.rider, m.results
CROWD = 1000
PLAIN = {"name": "Tin hộp thư", "audience": "all", "title": "Tin thử", "body": "Nội dung tin thử."}
DRINKS = ("rượu", "bia", "nhậu", "cồn", "say", "uống", "cụng")


def listed(me: httpx.Client, **params: object) -> list[dict]:
    r = me.get("/inbox", params=params)
    assert r.status_code == 200, r.text
    return r.json()["items"]


def ids(me: httpx.Client) -> list[str]:
    return [x["id"] for x in listed(me, limit=50)]


def unread(me: httpx.Client) -> int:
    return me.get("/inbox/unread").json()["unread"]


def photo() -> bytes:
    out = io.BytesIO()
    Image.fromarray(np.random.randint(0, 255, (40, 60, 3), np.uint8)).save(out, "JPEG")
    return out.getvalue()


async def rows(campaign: str) -> int:
    async with SessionFactory() as db:
        return (
            await db.scalar(
                select(func.count())
                .select_from(MarketingInbox)
                .where(MarketingInbox.campaign_id == uuid.UUID(campaign))
            )
            or 0
        )


async def age(campaign: str, days: float) -> None:
    async with SessionFactory() as db:
        await db.execute(
            update(MarketingInbox)
            .where(MarketingInbox.campaign_id == uuid.UUID(campaign))
            .values(created_at=datetime.now(timezone.utc) - timedelta(days=days))
        )
        await db.commit()


class Desk:
    def __init__(self, sales: httpx.Client, boss: httpx.Client) -> None:
        self.sales, self.boss = sales, boss

    def draft(self, **more: object) -> dict:
        r = self.sales.post("/marketing/campaigns", json=PLAIN | more)
        assert r.status_code == 201, r.text
        return r.json()

    def act(self, who: httpx.Client, row: dict, what: str, **body: object) -> httpx.Response:
        return who.post(f"/marketing/campaigns/{row['id']}/{what}", json=body or None)

    def launch(self, **more: object) -> dict:
        row = self.act(self.sales, self.draft(**more), "submit").json()
        r = self.act(self.boss, row, "approve", seen=row["updated_at"])
        assert r.status_code == 200, r.text
        return r.json()

    def seen(self, row: dict) -> dict:
        every = self.sales.get("/marketing/campaigns").json()
        return next(c for c in every if c["id"] == row["id"])

    def stop(self, row: dict) -> int:
        return self.act(self.sales, row, "stop").status_code


async def consent(desk: Desk) -> None:
    never, n = await rider(token="may", gmail=True)
    keen, k = await rider(token="may")
    k.put("/offers", json={"via": "push", "granted": True, "lang": "vi"})
    locked, _ = await rider()
    await m.change(locked, status=UserStatus.SUSPENDED)
    worker, _ = await rider()
    await m.change(worker, role=UserRole.DRIVER)
    phones = get_push().sent  # type: ignore[attr-defined]
    pushed, mailed = len(phones), len(m.mails)

    count = desk.sales.get("/marketing/campaigns/audience", params={"audience": "all"}).json()
    row = desk.draft(screen="hourly")
    await job(campaigns.send_due)
    check("Chưa duyệt thì hộp thông báo trống", await rows(row["id"]) == 0)
    row = desk.act(desk.sales, row, "submit").json()
    r = desk.act(desk.sales, row, "approve", seen=row["updated_at"])
    check("Kinh doanh không tự duyệt được", r.status_code == 403, r.text)
    desk.act(desk.boss, row, "approve", seen=row["updated_at"])

    settings.MARKETING_START_HOUR = settings.MARKETING_END_HOUR = 0
    await job(campaigns.send_due)
    check("Ngoài giờ gửi thì chưa vào hộp", await rows(row["id"]) == 0)
    settings.MARKETING_END_HOUR = 24
    await asyncio.gather(*(job(campaigns.send_due) for _ in range(3)))
    await job(campaigns.send_due)
    total = await rows(row["id"])
    check("Cả nhóm đều có tin, mỗi người một dòng", total == count["total"], (total, count))
    check("Người chưa đồng ý vẫn có tin trong hộp", ids(n) == [row["id"]], ids(n))
    check("Người chưa đồng ý không nhận thông báo, email", await m.got(row["id"], never) is None)
    check("Cả đợt chỉ một thông báo, không thư nào", len(phones) - pushed == 1, phones[pushed:])
    check("Không có thư nào đi", len(m.mails) == mailed, m.mails[mailed:])
    data = phones[-1]["data"]
    check(
        "Thông báo mang mã tin và màn cần mở",
        (data["item"], data["screen"]) == (row["id"], "hourly"),
        data,
    )
    async with SessionFactory() as db:
        out = list(
            await db.scalars(
                select(MarketingInbox.user_id).where(MarketingInbox.user_id.in_((locked, worker)))
            )
        )
    check("Tài khoản bị khoá và tài xế không có tin", out == [], out)

    late, newcomer = await rider(token="may")
    newcomer.put("/offers", json={"via": "push", "granted": True, "lang": "vi"})
    async with SessionFactory() as db:
        await db.execute(
            update(MarketingCampaign)
            .where(MarketingCampaign.id == uuid.UUID(row["id"]))
            .values(state="approved")
        )
        await db.commit()
    await job(campaigns.send_due)
    check(
        "Khách mới không nhận tin một lần đã gửi, kể cả thông báo",
        ids(newcomer) == [] and await m.got(row["id"], late) is None,
    )

    only = desk.launch(title="Chỉ vào hộp", inbox_only=True)
    gap, settings.MARKETING_GAP_DAYS = settings.MARKETING_GAP_DAYS, 0
    before = len(phones), len(m.mails)
    await job(campaigns.send_due)
    settings.MARKETING_GAP_DAYS = gap
    check(
        "Chỉ vào hộp thì người đã đồng ý cũng không bị nhắn",
        ids(k) == [only["id"], row["id"]]
        and (len(phones), len(m.mails)) == before
        and await m.got(only["id"], keen) is None,
        ids(k),
    )
    check("Tin chỉ vào hộp xong ngay", desk.seen(only)["state"] == "done", desk.seen(only))
    check("Chuông đếm hai tin", unread(k) == 2, unread(k))

    other, o = await rider()
    r = o.post(f"/inbox/{row['id']}/open")
    check("Không mở được tin của người khác", r.status_code == 404, r.text)
    token = create_access_token(str(worker), "driver")
    codes = [
        o.get("/inbox", headers={"Authorization": f"Bearer {key}"}).status_code
        for key in ("sai", token)
    ]
    check("Chưa đăng nhập và tài xế bị từ chối", codes == [401, 403], codes)

    k.post("/inbox/seen")
    after = listed(k)
    check(
        "Mở hộp là hết số trên chuông, tin chưa đọc vẫn đánh dấu",
        unread(k) == 0 and all(x["unread"] for x in after),
        after,
    )
    check("Người khác không bị xoá số theo", unread(n) == 2, unread(n))
    one = k.post(f"/inbox/{row['id']}/open").json()
    k.post(f"/inbox/{row['id']}/open")
    check(
        "Mở tin trả đủ chữ và nút",
        (one["body"], one["screen"], one["unread"]) == (PLAIN["body"], "hourly", False),
        one,
    )
    check("Tin đã mở hết đánh dấu", [x["unread"] for x in listed(k)] == [True, False])
    check("Mở hai lần tính một người", desk.seen(row)["opened"] == 1, desk.seen(row))
    k.post(f"/offers/{data['send']}/opened")
    check("Mở cả từ thông báo vẫn tính một người", desk.seen(row)["opened"] == 1)
    n.post(f"/inbox/{row['id']}/open")
    check("Người không nhận thông báo mở trong hộp cũng được tính", desk.seen(row)["opened"] == 2)

    async with SessionFactory() as db:
        at = datetime.now(timezone.utc)
        db.add(m.trip(never, at + timedelta(minutes=40)))
        db.add(m.trip(keen, at + timedelta(minutes=40)))
        db.add(m.trip(keen, at + timedelta(minutes=50)))
        await db.commit()
    shown = desk.seen(row)
    check(
        "Kết quả: vào hộp, thông báo, email, người có đi chuyến",
        (shown["inbox"], shown["push"], shown["email"], shown["riders"]) == (total, 1, 0, 2),
        shown,
    )

    edges = [
        k.get("/inbox", params={"before": edge}).status_code
        for edge in (
            "9999-12-31T23:59:59-12:00",
            "0001-01-01T00:00:00+14:00",
            "9999-12-31T23:59:59Z",
            "0001-01-01T00:00:00Z",
        )
    ]
    check("Mốc lật trang vô lý bị từ chối, không sập", edges == [400, 400, 200, 200], edges)
    page = k.get("/inbox", params={"limit": 1}).json()
    rest = k.get("/inbox", params={"limit": 1, "before": page["before"]}).json()
    check(
        "Lật trang không mất, không trùng",
        [page["items"][0]["id"], rest["items"][0]["id"]] == [only["id"], row["id"]]
        and rest["before"] is None,
        (page, rest),
    )

    check("Tin đã xong vẫn gỡ khỏi hộp được", desk.stop(only) == 200)
    gone = k.post(f"/inbox/{only['id']}/open").status_code
    check(
        "Gỡ là ẩn ở mọi hộp, mở link cũ báo không còn",
        ids(k) == [row["id"]] and unread(n) == 0 and gone == 404,
        (ids(k), gone),
    )
    check("Gỡ lần hai bị từ chối", desk.stop(only) == 409)

    before_old = desk.seen(row)
    await age(row["id"], settings.INBOX_DAYS - 0.5)
    check("Tin 89 ngày vẫn còn", ids(k) == [row["id"]])
    await age(row["id"], settings.INBOX_DAYS + 0.1)
    gone = k.post(f"/inbox/{row['id']}/open").status_code
    check("Quá 90 ngày thì tin biến mất", (ids(k), unread(n), gone) == ([], 0, 404), ids(k))
    async with SessionFactory() as db:
        await db.execute(
            update(Trip)
            .where(Trip.rider_id == never)
            .values(requested_at=Trip.requested_at - timedelta(days=settings.INBOX_DAYS))
        )
        await db.commit()
    await asyncio.gather(*(job(inbox.purge) for _ in range(6)))
    await job(inbox.purge)
    kept = desk.seen(row)
    same = ("inbox", "opened", "push", "email", "riders")
    check(
        "Việc đêm xoá tin cũ mà kết quả không đổi",
        await rows(row["id"]) == 0 and all(kept[x] == before_old[x] for x in same),
        (before_old, kept),
    )


async def purged(desk: Desk) -> None:
    keen, k = await rider(token="may")
    k.put("/offers", json={"via": "push", "granted": True, "lang": "vi"})
    await rider()
    row = desk.launch(title="Dọn cùng lúc")
    await job(campaigns.send_due)
    async with SessionFactory() as db:
        send = await db.scalar(
            select(MarketingSend.id).where(
                MarketingSend.campaign_id == uuid.UUID(row["id"]), MarketingSend.user_id == keen
            )
        )
    check("Khách đồng ý nhận cả thông báo", send is not None)
    k.post(f"/inbox/{row['id']}/open")
    at = datetime.now(timezone.utc) - timedelta(days=settings.INBOX_DAYS + 1)
    async with SessionFactory() as db:
        where = MarketingSend.campaign_id == uuid.UUID(row["id"])
        sent_at = at + timedelta(days=2)
        await db.execute(update(MarketingSend).where(where).values(sent_at=sent_at))
        await db.commit()
    await age(row["id"], settings.INBOX_DAYS + 1)
    fields = ("inbox", "opened", "push", "riders")
    start = [desk.seen(row)[x] for x in fields]
    async with SessionFactory() as db:
        db.add(m.trip(keen, at + timedelta(days=1)))
        await db.commit()
    before = [desk.seen(row)[x] for x in fields]
    check(
        "Đi chuyến trước lúc thông báo tới vẫn được tính",
        before == [*start[:3], start[3] + 1],
        (start, before),
    )
    await job(inbox.purge)
    after = [desk.seen(row)[x] for x in fields]
    check("Dọn xong thì kết quả giữ nguyên", after == before, (before, after))
    k.post(f"/offers/{send}/opened")
    opened = desk.seen(row)["opened"]
    check("Mở link thư sau khi dọn không tính thêm người", opened == 1, opened)

    crowd = desk.launch(title="Bốn lượt dọn", inbox_only=True)
    await job(campaigns.send_due)
    k.post(f"/inbox/{crowd['id']}/open")
    await age(crowd["id"], settings.INBOX_DAYS + 1)
    before = [desk.seen(crowd)[x] for x in fields]
    async with SessionFactory() as holder:
        await holder.execute(select(MarketingCampaign.id).with_for_update())
        runs = [asyncio.create_task(job(inbox.purge)) for _ in range(4)]
        await asyncio.sleep(1)
        await holder.rollback()
    await asyncio.gather(*runs)
    after = [desk.seen(crowd)[x] for x in fields]
    check("Bốn lượt dọn cùng lúc chỉ cộng một lần", after == before, (before, after))


async def halted(desk: Desk) -> None:
    _, me = await rider()
    row = desk.launch(title="Dừng trước lúc ghi", inbox_only=True)
    async with SessionFactory() as db:
        campaign = await db.get(MarketingCampaign, uuid.UUID(row["id"]))
        desk.stop(row)
        filled = await campaigns._fill(db, campaign)  # type: ignore[arg-type]
    state = desk.seen(row)["state"]
    check(
        "Dừng ngay trước lúc ghi thì không ai có tin",
        (filled, state, await rows(row["id"])) == (False, "stopped", 0),
        (filled, state),
    )

    row = desk.launch(title="Dừng giữa lúc ghi", inbox_only=True)
    async with SessionFactory() as db:
        campaign = await db.get(MarketingCampaign, uuid.UUID(row["id"]))
        real, stops = db.commit, []

        async def slow() -> None:
            stops.append(asyncio.create_task(asyncio.to_thread(desk.stop, row)))
            await asyncio.sleep(0.5)
            await real()

        db.commit = slow  # type: ignore[method-assign]
        await campaigns._fill(db, campaign)  # type: ignore[arg-type]
        code = await stops[0]
    state = desk.seen(row)["state"]
    check(
        "Dừng giữa lúc đang ghi vẫn là dừng và ẩn",
        (code, state) == (200, "stopped") and row["id"] not in ids(me),
        (code, state),
    )


async def cut_off(desk: Desk) -> None:
    _, me = await rider()
    row = desk.launch(title="Đứt giữa chừng")
    async with SessionFactory() as db:
        real = db.commit

        async def die() -> None:
            db.commit = real  # type: ignore[method-assign]
            raise RuntimeError("mất điện")

        campaign = await db.get(MarketingCampaign, uuid.UUID(row["id"]))
        db.commit = die  # type: ignore[method-assign]
        try:
            await campaigns._fill(db, campaign)  # type: ignore[arg-type]
        except RuntimeError:
            await db.rollback()
    empty = await rows(row["id"])
    await job(campaigns.send_due)
    check("Đứt giữa chừng thì lượt sau ghi lại đủ", empty == 0 and ids(me) == [row["id"]], empty)

    code = await m.voucher()
    gift = desk.launch(title="Có mã", promo_code=code, body="Nhập mã {ma} lúc đặt chuyến.")
    await job(campaigns.send_due)
    item = me.post(f"/inbox/{gift['id']}/open").json()
    check(
        "Tin có mã: điền mã vào lời, nút mở Ưu đãi",
        (item["promo_code"], item["screen"], item["code_over"]) == (code, "promotions", False)
        and item["body"] == f"Nhập mã {code} lúc đặt chuyến.",
        item,
    )
    await m.expire(code)
    item = me.post(f"/inbox/{gift['id']}/open").json()
    check("Mã hết hạn thì tin nói rõ", item["code_over"] is True, item)

    _, waiting = await rider(token="may")
    waiting.put("/offers", json={"via": "push", "granted": True, "lang": "vi"})
    code = await m.voucher()
    half = desk.launch(title="Mã hết giữa chừng", promo_code=code)
    async with SessionFactory() as db:
        await campaigns._fill(db, await db.get(MarketingCampaign, uuid.UUID(half["id"])))  # type: ignore[arg-type]
    await m.expire(code)
    seen = []
    phones = len(get_push().sent)  # type: ignore[attr-defined]
    for state in ("approved", "done"):
        r = waiting.post(f"/inbox/{half['id']}/open")
        seen.append((desk.seen(half)["state"], r.status_code, r.json().get("code_over")))
        check(f"Mã hết lúc tin {state}: tin còn trong hộp", half["id"] in ids(waiting))
        await job(campaigns.send_due)
    sent = len(get_push().sent) - phones  # type: ignore[attr-defined]
    check(
        "Mã hết giữa chừng: thôi gửi, tin vẫn mở được và nói mã đã hết",
        seen == [("approved", 200, True), ("done", 200, True)] and sent == 0,
        (seen, sent, desk.seen(half)["review_note"]),
    )

    code = await m.voucher()
    dying = desk.launch(
        title="Tự động có mã", audience="never", auto=True, promo_code=code, inbox_only=True
    )
    fresh, f = await rider(age_days=5)
    await job(campaigns.send_due)
    old = await rows(dying["id"])
    await job(campaigns.send_due)
    joined, j = await rider(age_days=5, token="may")
    j.put("/offers", json={"via": "push", "granted": True, "lang": "vi"})
    await job(campaigns.send_due)
    check("Tin tự động chỉ vào hộp cũng không nhắn ai", await m.got(dying["id"], joined) is None)
    check(
        "Tin tự động: ai vào nhóm sau cũng có, chạy lại không trùng",
        dying["id"] in ids(f) and ids(j) == [dying["id"]] and await rows(dying["id"]) == old + 1,
        (old, await rows(dying["id"])),
    )
    check("Tin tự động vẫn chạy tiếp", desk.seen(dying)["state"] == "approved")
    await m.expire(code)
    await job(campaigns.send_due)
    check(
        "Voucher hết hạn thì tin tự động dừng và ẩn khỏi hộp",
        desk.seen(dying)["state"] == "stopped" and ids(j) == [],
    )

    ahead = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=3)
    later = desk.launch(title="Hẹn mai", send_at=ahead.isoformat())
    await job(campaigns.send_due)
    check("Chưa tới giờ hẹn thì chưa vào hộp", await rows(later["id"]) == 0)
    desk.stop(later)

    async with SessionFactory() as db:
        await erasure.erase(db, await db.get(User, fresh))  # type: ignore[arg-type]
        left = await db.scalar(
            select(func.count()).select_from(MarketingInbox).where(MarketingInbox.user_id == fresh)
        )
    check("Xoá tài khoản là xoá hộp thông báo", left == 0, left)


async def notices(desk: Desk) -> None:
    async with SessionFactory() as db:
        await db.execute(
            update(CompanyNotice)
            .where(CompanyNotice.stopped_at.is_(None))
            .values(stopped_at=datetime.now(timezone.utc))
        )
        await db.commit()
    who, me = await rider()
    row = desk.launch(title="Tin dưới", inbox_only=True)
    await job(campaigns.send_due)
    day = datetime.now(timezone(timedelta(hours=7))).date()

    def post(title: str, start: date = day, **more: object) -> dict:
        show = {"title": title, "body": "Lời tin", "starts_on": str(start), "ends_on": str(start)}
        r = desk.sales.post("/marketing/notices", json=show | {"on_web": False} | more)
        assert r.status_code == 201, r.text
        return r.json()

    first = post("Tổng đài đổi giờ", page="/dich-vu/dua-xe-di-viec")
    post("Chỉ website", on_web=True, on_app=False)
    post("Ngày mai mới chạy", day + timedelta(days=1))
    got = listed(me)
    check(
        "Tin công ty đang chạy đứng đầu hộp, tin khác không lẫn vào",
        [(x["id"], x["kind"]) for x in got] == [(first["id"], "notice"), (row["id"], "offer")],
        got,
    )
    check("Nút của tin công ty mở màn trong app", got[0]["screen"] == "errand", got[0])
    _, new = await rider()
    check("Khách mới vẫn thấy tin công ty", ids(new) == [first["id"]])
    check("Tin công ty tính vào số trên chuông", (unread(me), unread(new)) == (2, 1))
    for _ in range(2):
        me.post("/inbox/seen")
    check("Mở hộp thì chuông về 0", (unread(me), unread(new)) == (0, 1))
    check("Chưa mở tin thì còn đánh dấu", listed(me)[0]["unread"] is True)
    for _ in range(2):
        r = me.post(f"/inbox/{first['id']}/open")
    check("Mở tin công ty thì hết đánh dấu", r.status_code == 200 and not listed(me)[0]["unread"])
    opened = new.post(f"/inbox/{first['id']}/open").status_code
    check("Mở thẳng tin khi chưa mở hộp cũng hết số", opened == 200 and unread(new) == 0)
    desk.sales.post(f"/marketing/notices/{first['id']}/stop")
    gone = me.post(f"/inbox/{first['id']}/open").status_code
    check("Gỡ tin công ty là hết ở hộp", ids(me) == [row["id"]] and gone == 404, gone)
    async with SessionFactory() as db:
        await db.execute(
            update(CompanyNotice)
            .where(CompanyNotice.id == uuid.UUID(first["id"]))
            .values(stopped_at=datetime.now(timezone.utc) - timedelta(days=91))
        )
        await db.commit()
    await job(inbox.purge)
    async with SessionFactory() as db:
        left = await db.scalar(
            select(func.count()).where(NoticeRead.notice_id == uuid.UUID(first["id"]))
        )
    check("Dấu đã đọc của tin cũ cũng được dọn", left == 0, left)


async def writing(desk: Desk) -> None:
    def refused(**more: object) -> int:
        return desk.sales.post("/marketing/campaigns", json=PLAIN | more).status_code

    bad = [
        refused(screen="https://example.com"),
        refused(screen="/hourly"),
        refused(photo="../../etc/passwd"),
        refused(photo=f"{uuid.uuid4().hex}.jpg"),
    ]
    check("Nút chỉ mở màn trong danh sách, ảnh phải có thật", bad == [422, 422, 422, 400], bad)

    def upload() -> str:
        files = {"file": ("anh.jpg", photo(), "image/jpeg")}
        r = desk.sales.post("/marketing/posts/photo", files=files)
        assert r.status_code == 201, r.text
        return r.json()["photo"]

    first, second = upload(), upload()
    _, me = await rider()
    row = desk.draft(photo=first, screen="party")
    desk.sales.post(
        "/marketing/posts",
        json={"channel": "facebook", "title": "Dùng chung ảnh", "body": "Lời", "photo": second},
    ).raise_for_status()
    body = PLAIN | {"photo": second, "screen": "party"}
    desk.sales.put(f"/marketing/campaigns/{row['id']}", json=body).raise_for_status()
    check("Đổi ảnh thì ảnh cũ được dọn", not (posts.PHOTOS / first).exists())
    desk.sales.put(f"/marketing/campaigns/{row['id']}", json=body | {"photo": None})
    check("Ảnh bài đăng đang dùng thì giữ", (posts.PHOTOS / second).is_file())
    desk.sales.put(f"/marketing/campaigns/{row['id']}", json=body).raise_for_status()
    third = upload()
    twins = [desk.draft(photo=third) for _ in range(2)]
    kept = []
    for twin in twins:
        desk.sales.put(f"/marketing/campaigns/{twin['id']}", json=PLAIN).raise_for_status()
        kept.append((posts.PHOTOS / third).is_file())
    check("Ảnh chung của hai tin chỉ dọn khi không tin nào dùng", kept == [True, False], kept)
    row = desk.act(desk.sales, row, "submit").json()
    desk.act(desk.boss, row, "approve", seen=row["updated_at"]).raise_for_status()
    await job(campaigns.send_due)
    item = listed(me)[0]
    path = item["photo_url"].replace(settings.PUBLIC_BASE_URL.rstrip("/"), m.BASE)
    shown = me.get(path)
    check(
        "Ảnh trong tin mở được",
        (shown.status_code, shown.headers["content-type"], item["screen"])
        == (200, "image/jpeg", "party"),
        item,
    )
    said = " ".join(t.title + " " + t.body for t in templates.CAMPAIGNS).lower().split()
    check("Tin mẫu không nhắc rượu bia", not set(DRINKS) & {w.strip(".,") for w in said})
    rules = desk.sales.get("/marketing/campaigns/rules").json()
    check("Luật trên trang nói đúng về hộp thông báo", "hộp thông báo" in rules[0], rules)


async def crowd(desk: Desk) -> None:
    at = datetime.now(timezone.utc)
    people = [uuid.uuid4() for _ in range(CROWD)]
    async with SessionFactory() as db:
        await db.execute(
            insert(User),
            [
                {
                    "id": user_id,
                    "phone": f"099{secrets.randbelow(10**9):09d}",
                    "full_name": "Khách đông",
                    "role": UserRole.RIDER,
                    "created_at": at - timedelta(days=40),
                }
                for user_id in people
            ],
        )
        await db.commit()
    made = [desk.launch(title=f"Tin đông {i}", inbox_only=True) for i in range(5)]
    started = time.monotonic()
    await job(campaigns.send_due)
    took = (time.monotonic() - started) * 1000 / len(made)
    sizes = {await rows(r["id"]) for r in made}
    check("1.000 khách: mỗi tin ghi đủ", min(sizes) >= CROWD, sizes)
    check(f"Ghi một tin cho {min(sizes)} khách hết {took:.0f} ms", took < 500, took)
    started = time.monotonic()
    desk.sales.get("/marketing/campaigns").raise_for_status()
    took = (time.monotonic() - started) * 1000
    check(f"Danh sách tin kèm kết quả hết {took:.0f} ms", took < 1500, took)
    if engine.dialect.name == "postgresql":
        async with SessionFactory() as db:
            await db.execute(text("ANALYZE marketing_inbox"))
            plan = "\n".join(
                await db.scalars(
                    text(
                        "EXPLAIN (ANALYZE, BUFFERS) SELECT count(*) FROM marketing_inbox i "
                        "JOIN marketing_campaigns c ON c.id = i.campaign_id "
                        "WHERE i.user_id = :u AND i.created_at > now() - interval '90 days' "
                        "AND i.seen_at IS NULL AND c.state <> 'stopped'"
                    ),
                    {"u": people[500]},
                )
            )
        check("Đếm chưa đọc đi bằng chỉ mục", "Seq Scan on marketing_inbox" not in plan, plan)
        print(plan)
    async with SessionFactory() as db:
        await db.execute(delete(MarketingInbox).where(MarketingInbox.user_id.in_(people)))
        await db.execute(delete(MarketingSend).where(MarketingSend.user_id.in_(people)))
        await db.execute(delete(User).where(User.id.in_(people)))
        await db.commit()


async def nightly() -> None:
    real, purge, called = tasks._run, inbox.purge, []

    async def spy(_db: object) -> int:
        called.append(True)
        return 0

    tasks._run = lambda work: work  # type: ignore[assignment]
    inbox.purge = spy  # type: ignore[assignment]
    await job(tasks.anonymize_expired_chat())
    tasks._run, inbox.purge = real, purge  # type: ignore[assignment]
    check("Việc đêm có dọn hộp thông báo", called == [True], called)


async def main() -> int:
    if settings.ENV != "dev":
        print("Bài này tạo dữ liệu giả, chỉ chạy với ENV=dev")
        return 2
    print("Bài này dừng mọi chiến dịch và tắt nhận ưu đãi của mọi khách trong DB đang dùng")
    mailer.configured = lambda: True  # type: ignore[assignment]
    mailer.send_note = m.send_note  # type: ignore[assignment]
    settings.MARKETING_START_HOUR, settings.MARKETING_END_HOUR = 0, 24
    started = time.monotonic()
    await m.clean()
    desk = Desk(await m.staff("sales"), await m.staff("super_admin"))
    try:
        for part in (consent, purged, halted, cut_off, notices, writing, crowd):
            await part(desk)
        await nightly()
    finally:
        await m.clean()
        async with SessionFactory() as db:
            await db.execute(delete(Trip).where(Trip.id.in_(m.trips_made)))
            await db.commit()
    await engine.dispose()
    print(f"\n{sum(results)}/{len(results)} đạt, {time.monotonic() - started:.0f} giây")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
