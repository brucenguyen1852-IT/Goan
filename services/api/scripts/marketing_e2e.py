import asyncio
import json
import logging
import os
import re
import secrets
import smtplib
import sys
import threading
import time
import uuid
from collections.abc import Awaitable, Callable
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from email.message import EmailMessage
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs

import cv2
import httpx
import numpy as np
from celery.signals import setup_logging
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app import models_registry  # noqa: F401
from app.config import settings
from app.core.constants import TripStatus, UserRole, UserStatus
from app.core.logging import RedactUrlFilter, hide_path
from app.core.security import create_access_token
from app.database import SessionFactory, engine
from app.domains.auth import email_login
from app.domains.company.marketing import campaigns, channels, consent, posts, templates
from app.domains.company.models import (
    MarketingCampaign,
    MarketingChannel,
    MarketingConsent,
    MarketingInbox,
    MarketingLink,
    MarketingPost,
    MarketingSend,
)
from app.domains.iam import service as iam
from app.domains.iam.models import StaffUser
from app.domains.notifications.constants import DevicePlatform
from app.domains.notifications.models import PushToken
from app.domains.promotions.models import Promotion
from app.domains.trips.models import Trip
from app.domains.users import erasure
from app.domains.users.customers import SLEEP_DAYS, done_trips
from app.domains.users.models import User
from app.integrations import email as mailer
from app.integrations import facebook
from app.integrations import push as phones
from app.redis_client import get_redis
from app.workers import tasks
from app.workers.celery_app import celery_app

BASE = os.environ.get("GOAN_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
PHONE = {"User-Agent": "Mozilla/5.0 (Linux; Android 14)"}
results: list[bool] = []
mails: list[tuple[str, str, str, str]] = []
calls: list[tuple[str, dict]] = []
keys: list[str] = []
trips_made: list[uuid.UUID] = []
real_note = mailer.send_note
answers: list[tuple[int, dict] | str] = []
on_mail: list[Callable[[], Awaitable[None]]] = []
claims: list[bool] = []


def check(name: str, passed: object, note: object = "") -> None:
    results.append(bool(passed))
    print(f"[{'OK  ' if passed else 'SAI '}] {name}  {'' if passed else note}")


def made(trip_id: uuid.UUID) -> uuid.UUID:
    trips_made.append(trip_id)
    return trip_id


class FakeFacebook(BaseHTTPRequestHandler):
    def log_message(self, *_: object) -> None:
        pass

    def _reply(self, status: int, body: dict) -> None:
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        name = parse_qs(self.path.split("?")[-1]).get("metric", [""])[0]
        value = {"post_media_view": 321, "post_reactions_like_total": 12}[name]
        self._reply(200, {"data": [{"name": name, "values": [{"value": value}]}]})

    def do_POST(self) -> None:
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        kind = self.headers["Content-Type"]
        if kind.startswith("multipart"):
            msg = BytesParser().parsebytes(b"Content-Type: " + kind.encode() + b"\r\n\r\n" + raw)
            data = {
                p.get_param("name", header="content-disposition"): p.get_payload(decode=True)
                for p in msg.get_payload()
            }
        else:
            data = {k: v[0] for k, v in parse_qs(raw.decode()).items()}
        calls.append((self.path, data))
        keys.append(self.headers.get("Authorization", ""))
        answer = answers.pop(0) if answers else (200, {"id": f"77_{len(calls)}"})
        if answer == "drop":
            self.connection.close()
            return
        self._reply(*answer)


async def staff(role: str) -> httpx.Client:
    async with SessionFactory() as db:
        person, _ = await iam.create_staff(
            db,
            email=f"mkt-{role}-{secrets.token_hex(4)}@goan.test",
            full_name=f"Nhân viên {role}",
            password=secrets.token_urlsafe(16),
            role_codes=[role],
        )
        await db.commit()
        await db.refresh(person)
        token = create_access_token(
            str(person.id), "staff", family=secrets.token_hex(8), stamp=iam.session_stamp(person)
        )
    return httpx.Client(
        base_url=f"{BASE}/api/v1/ops/company",
        headers={"Authorization": f"Bearer {token}"},
        timeout=30,
    )


async def rider(
    *, trips: int = 0, last_days: float = 1, age_days: int = 5, gmail: bool = False, token: str = ""
) -> tuple[uuid.UUID, httpx.Client]:
    async with SessionFactory() as db:
        at = datetime.now(timezone.utc)
        user = User(
            phone=f"09{secrets.randbelow(10**8):08d}",
            full_name="Khách thử",
            role=UserRole.RIDER,
            phone_verified=True,
            login_email=f"khach-{secrets.token_hex(5)}@goan.test" if gmail else None,
            created_at=at - timedelta(days=age_days),
        )
        db.add(user)
        await db.flush()
        if token:
            db.add(
                PushToken(
                    user_id=user.id,
                    token=f"{token}-{secrets.token_hex(6)}",
                    platform=DevicePlatform.ANDROID,
                )
            )
        for i in range(trips):
            done = at - timedelta(days=last_days, minutes=i)
            db.add(trip(user.id, done))
        await db.commit()
        return user.id, httpx.Client(
            base_url=f"{BASE}/api/v1/rider",
            headers={"Authorization": f"Bearer {create_access_token(str(user.id), 'rider')}"},
            timeout=30,
        )


def trip(rider_id: uuid.UUID, done: datetime) -> Trip:
    return Trip(
        id=made(uuid.uuid4()),
        rider_id=rider_id,
        pickup_address="A",
        pickup_lat=16.06,
        pickup_lng=108.22,
        dropoff_address="B",
        dropoff_lat=16.07,
        dropoff_lng=108.23,
        status=TripStatus.COMPLETED,
        requested_at=done - timedelta(minutes=30),
        completed_at=done,
        final_fare=Decimal(100000),
        discount_amount=Decimal(10000),
    )


async def voucher(*, live: bool = True, limit: int | None = None) -> str:
    async with SessionFactory() as db:
        code = f"MKT{secrets.token_hex(3).upper()}"
        at = datetime.now(timezone.utc)
        db.add(
            Promotion(
                code=code,
                title="Voucher thử",
                kind="public",
                percent_off=10,
                total_limit=limit,
                approval_status="approved",
                is_active=True,
                starts_at=at - timedelta(days=9),
                ends_at=at + timedelta(days=9 if live else -1),
            )
        )
        await db.commit()
        return code


async def together(client: httpx.Client, *asks: tuple[str, dict, dict]) -> list[httpx.Response]:
    async with httpx.AsyncClient(
        base_url=client.base_url, headers=client.headers, timeout=30
    ) as http:
        return list(
            await asyncio.gather(
                *(http.post(path, json=body, headers=head) for path, body, head in asks)
            )
        )


async def change(user_id: uuid.UUID, **values: object) -> None:
    async with SessionFactory() as db:
        await db.execute(update(User).where(User.id == user_id).values(**values))
        await db.commit()


async def job(run) -> int:  # type: ignore[no-untyped-def]
    async with SessionFactory() as db:
        return await run(db)


async def expire(code: str) -> None:
    async with SessionFactory() as db:
        await db.execute(
            update(Promotion)
            .where(Promotion.code == code)
            .values(ends_at=datetime.now(timezone.utc) - timedelta(hours=1))
        )
        await db.commit()


async def forget_week(*users: uuid.UUID) -> None:
    async with SessionFactory() as db:
        await db.execute(
            update(MarketingSend)
            .where(MarketingSend.user_id.in_(users))
            .values(sent_at=MarketingSend.sent_at - timedelta(days=8))
        )
        await db.commit()


async def got(campaign: str, user_id: uuid.UUID) -> str | None:
    async with SessionFactory() as db:
        row = await db.scalar(
            select(MarketingSend).where(
                MarketingSend.campaign_id == uuid.UUID(campaign), MarketingSend.user_id == user_id
            )
        )
        return None if row is None else row.via or "missed"


async def clean() -> None:
    async with SessionFactory() as db:
        await db.execute(
            update(MarketingCampaign)
            .where(MarketingCampaign.state.in_(("draft", "pending", "approved")))
            .values(state="stopped")
        )
        await db.execute(
            update(MarketingPost).where(MarketingPost.state == "scheduled").values(state="draft")
        )
        await db.execute(update(User).values(offers_push=False, offers_email=False))
        await db.commit()
        testers = select(StaffUser.id).where(StaffUser.email.like("mkt-%@goan.test"))
        mine = select(MarketingCampaign.id).where(MarketingCampaign.created_by.in_(testers))
        for rows in (
            delete(MarketingSend).where(MarketingSend.campaign_id.in_(mine)),
            delete(MarketingInbox).where(MarketingInbox.campaign_id.in_(mine)),
            delete(MarketingCampaign).where(MarketingCampaign.created_by.in_(testers)),
            delete(MarketingPost).where(MarketingPost.created_by.in_(testers)),
        ):
            await db.execute(rows)
        await db.commit()
    redis = get_redis()
    await redis.delete(
        campaigns.LOCK,
        campaigns.REST,
        campaigns.PUSH_REST,
        campaigns.PUSH_MISSES,
        campaigns._counter(),
    )
    async for key in redis.scan_iter("email:sent:*"):
        await redis.delete(key)


async def measuring(sales: httpx.Client, books: httpx.Client) -> None:
    period = date.today().strftime("%Y-%m")

    def report(channel: str | None) -> dict:
        rows = sales.get("/marketing/report", params={"period": period}).json()["channels"]
        return next(r for r in rows if r["channel"] == channel)

    before, blank = report("tiktok"), report(None)
    link = sales.post(
        "/marketing/links", json={"name": "Bài thử đo kênh", "channel": "tiktok"}
    ).json()
    web = httpx.Client(base_url=BASE, headers=PHONE)
    r = web.get(f"/t/l/{link['code']}")
    check(
        "Link bài đăng dẫn về trang và mang theo mã", f"?l={link['code']}" in r.headers["location"]
    )
    web.get(f"/t/l/{link['code']}", headers={"User-Agent": "facebookexternalhit/1.1"})
    r = web.get("/t/a/rider", params={"l": link["code"]})
    check("Nút tải app chuyển tới tệp APK", r.headers["location"] == settings.APP_RIDER_ANDROID_URL)
    web.get("/t/a/rider", params={"l": link["code"]}, headers={"User-Agent": "Googlebot"})
    web.get("/t/a/driver", params={"l": "khongco"})
    check("App lạ bị từ chối", web.get("/t/a/khac").status_code in (404, 422))
    check("Mã link có ký tự rác không làm sập", web.get("/t/a/rider?l=%00%27").status_code == 302)

    user_id, me = await rider(trips=1, last_days=0.01, age_days=0)
    state = me.get("/offers").json()
    check("Tài khoản mới được hỏi biết GoAn từ đâu", state["ask_source"] is True, state)
    me.post("/offers/source", json={"source": "tiktok"})
    me.post("/offers/source", json={"source": "google"})
    check("Trả lời rồi thì thôi hỏi", me.get("/offers").json()["ask_source"] is False)
    _, old = await rider(age_days=20)
    check("Tài khoản cũ không bị hỏi", old.get("/offers").json()["ask_source"] is False)

    entry = {
        "occurred_on": date.today().isoformat(),
        "amount": "300000",
        "description": "Thử chi quảng cáo",
    }
    key = {"Idempotency-Key": secrets.token_hex(8)}
    r = books.post(
        "/entries", json={**entry, "category": "marketing", "channel": "tiktok"}, headers=key
    )
    check("Sổ thu chi ghi được kênh quảng cáo", r.status_code == 201, r.text)
    check("Dòng sổ trả lại kênh", r.json().get("channel") == "tiktok", r.text)
    key = {"Idempotency-Key": secrets.token_hex(8)}
    r = books.post("/entries", json={**entry, "category": "rent", "channel": "tiktok"}, headers=key)
    check("Khoản không phải quảng cáo không gắn kênh được", r.status_code == 422, r.text)

    key = {"Idempotency-Key": secrets.token_hex(8)}
    void = books.post(
        "/entries", json={**entry, "category": "marketing", "channel": "tiktok"}, headers=key
    ).json()
    books.post(f"/entries/{void['id']}/void", json={"reason": "Ghi nhầm khoản thử"})

    after, blank2 = report("tiktok"), report(None)
    grown = {k: after[k] - before[k] for k in ("visits", "downloads", "heard", "first_trips")}
    check(
        "Báo cáo kênh: 1 mở, 1 tải, 1 khách mới, 1 chuyến đầu, máy quét không tính",
        grown == {"visits": 1, "downloads": 1, "heard": 1, "first_trips": 1},
        grown,
    )
    check("Tiền chi vào đúng kênh", Decimal(after["spend"]) - Decimal(before["spend"]) == 300000)
    check(
        "Tiền cho một khách mới tính đúng",
        abs(Decimal(after["cost_per_customer"]) - Decimal(after["spend"]) / after["first_trips"])
        <= 1,
        after,
    )
    whole = sales.get("/marketing/report", params={"period": period}).json()
    check(
        "Tiền cho một khách của cả tháng gồm cả voucher",
        abs(
            Decimal(whole["cost_per_customer"])
            - (Decimal(whole["spend"]) + Decimal(whole["discount"])) / whole["first_trips"]
        )
        <= 1
        and Decimal(whole["discount"]) > 0,
        whole,
    )
    check(
        "Lượt tải không rõ link vào dòng chưa rõ",
        blank2["downloads"] - blank["downloads"] == 2,
        (blank, blank2),
    )
    listed = next(x for x in sales.get("/marketing/links").json() if x["id"] == link["id"])
    check("Danh sách link có lượt tải", listed["visits"] == 1 and listed["downloads"] == 1, listed)


async def posting(sales: httpx.Client) -> None:
    async with SessionFactory() as db:
        row = await db.get(MarketingChannel, "facebook")
        if row is not None:
            await db.delete(row)
            await db.commit()
    at = datetime.now(timezone.utc)
    soon = at.isoformat()
    kit = sales.get("/marketing/templates").json()
    check("Có 14 mẫu bài", len(kit["items"]) == 14, len(kit["items"]))
    check(
        "Ô giá tự điền theo bảng giá",
        all(re.fullmatch(r"[\d.]+đ", s["value"]) for s in kit["slots"] if "gia_" in s["slot"]),
        kit["slots"],
    )
    clean_words = " ".join(t["title"] + t["body"] + t["note"] for t in kit["items"]).lower()
    check(
        "Mẫu không nhắc cụng ly, hãng bia",
        not any(w in clean_words for w in ("cụng", "dô", "heineken", "tiger", "huda", "larue")),
    )

    base = {"channel": "facebook", "title": "Bài thử", "publish_at": soon, "scheduled": True}

    def post(**more: object) -> httpx.Response:
        return sales.post("/marketing/posts", json={**base, **more})

    r = post(body="Giá {gia_dem_5km}, xem {link}")
    one = r.json()
    check(
        "Soạn bài có link riêng, giá điền sẵn",
        r.status_code == 201 and "{" not in one["text"],
        r.text,
    )
    check("Link trong bài là link đếm", one["link"] in one["text"])
    check("Ô lạ bị từ chối", post(body="Giá {gia_bia}").status_code == 400)
    check("Ô mã mà không chọn voucher bị từ chối", post(body="Nhập {ma} nhé").status_code == 400)
    check(
        "Hẹn giờ đã qua bị từ chối",
        post(body="Bài cũ", publish_at=(at - timedelta(hours=1)).isoformat()).status_code == 400,
    )

    calls.clear()
    await job(posts.publish_due)
    check("Chưa nối Facebook thì không gọi đi đâu", not calls)

    async with SessionFactory() as db:
        await channels.connect_facebook(db, page_id="77", name="GoAn thử", token="khoa-thu")
        stored = await db.scalar(
            select(MarketingChannel.token_encrypted).where(MarketingChannel.key == "facebook")
        )
    check("Khoá Facebook được mã hoá trong DB", stored and "khoa-thu" not in stored)
    shown = sales.get("/marketing/channels").text
    check("Console không trả khoá ra ngoài", "khoa-thu" not in shown and "token" not in shown)

    await asyncio.gather(*(job(posts.publish_due) for _ in range(4)))
    await job(posts.publish_due)
    check("Bốn lượt chạy cùng lúc chỉ đăng một lần", len(calls) == 1, calls)
    check(
        "Khoá trang đi trong header, không nằm ở địa chỉ hay nội dung",
        keys[-1:] == ["Bearer khoa-thu"] and "khoa-thu" not in str(calls),
        (keys, calls),
    )

    def state(post_id: str) -> dict:
        today = date.today()
        rows = sales.get(
            "/marketing/posts",
            params={
                "since": (today - timedelta(days=1)).isoformat(),
                "until": (today + timedelta(days=1)).isoformat(),
            },
        ).json()
        return next(p for p in rows if p["id"] == post_id)

    now_one = state(one["id"])
    check(
        "Bài đăng rồi có link Facebook, lời đã chốt giá",
        now_one["state"] == "posted"
        and now_one["external_url"].startswith("https://www.facebook.com/77_")
        and "{" not in now_one["body"]
        and calls[0][1]["message"] == now_one["body"],
        now_one,
    )
    check(
        "Bài đăng rồi không sửa, không xoá được",
        sales.put(f"/marketing/posts/{one['id']}", json={**base, "body": "Đổi lời"}).status_code
        == 409
        and sales.delete(f"/marketing/posts/{one['id']}").status_code == 409,
    )

    seen_state: list[str] = []
    publish = facebook.publish

    async def watched(*args: object, **kwargs: object) -> str:
        async with SessionFactory() as db:
            found = await db.scalar(
                select(MarketingPost.state).where(MarketingPost.title == "Xem trạng thái")
            )
            seen_state.append(str(found))
        return await publish(*args, **kwargs)  # type: ignore[arg-type]

    facebook.publish = watched  # type: ignore[assignment]
    peek = post(body="Bài xem trạng thái", title="Xem trạng thái").json()
    await job(posts.publish_due)
    facebook.publish = publish  # type: ignore[assignment]
    check("Ghi đang đăng trước khi gọi Facebook", seen_state == ["publishing"], seen_state)
    async with SessionFactory() as db:
        await db.execute(
            update(MarketingPost)
            .where(MarketingPost.id == uuid.UUID(peek["id"]))
            .values(title="Bài đã xem")
        )
        await db.commit()

    img = cv2.imencode(".jpg", np.full((80, 80, 3), 90, dtype=np.uint8))[1].tobytes()
    up = sales.post("/marketing/posts/photo", files={"file": ("a.jpg", img, "image/jpeg")}).json()
    bad = sales.post("/marketing/posts/photo", files={"file": ("a.jpg", b"<svg/>", "image/jpeg")})
    check("Tệp không phải ảnh bị từ chối", bad.status_code == 400)
    check("Xem được ảnh vừa tải", httpx.get(BASE + up["url"]).content == img)
    calls.clear()
    pic = post(body="Bài có ảnh {link}", photo=up["photo"]).json()
    await job(posts.publish_due)
    check(
        "Bài có ảnh gửi đúng ảnh và lời",
        len(calls) == 1
        and calls[0][0].endswith("/77/photos")
        and calls[0][1]["source"] == img
        and calls[0][1]["caption"].decode() == state(pic["id"])["body"],
        calls and calls[0][0],
    )

    pair = [
        post(body="Dùng chung ảnh", photo=up["photo"], scheduled=False, publish_at=None).json()
        for _ in range(2)
    ]
    sales.delete(f"/marketing/posts/{pair[0]['id']}")
    check("Xoá một bài không làm mất ảnh bài kia", httpx.get(BASE + up["url"]).status_code == 200)
    sales.delete(f"/marketing/posts/{pair[1]['id']}")

    for name, answer, want in (
        (
            "Facebook từ chối thì báo lỗi",
            (400, {"error": {"code": 100, "message": "sai"}}),
            "failed",
        ),
        ("Facebook lỗi 500 thì chờ người xem", (500, {"error": {"code": 100}}), "unsure"),
        ("Lỗi tạm mã 2 thì chờ người xem", (400, {"error": {"code": 2}}), "unsure"),
        (
            "Facebook báo lỗi tạm thì chờ người xem",
            (400, {"error": {"code": 368, "is_transient": True}}),
            "unsure",
        ),
        ("Trả lời lạ thì chờ người xem", (302, {}), "unsure"),
        ("Lỗi tạm mã 1 thì chờ người xem", (400, {"error": {"code": 1}}), "unsure"),
        ("Từ chối không rõ mã thì chờ người xem", (400, {}), "unsure"),
        ("Nhận mà không trả mã bài thì chờ người xem", (200, {"success": True}), "unsure"),
        ("Đứt kết nối giữa chừng thì chờ người xem", "drop", "unsure"),
    ):
        calls.clear()
        answers[:] = [answer]
        row = post(body=f"{name}").json()
        await job(posts.publish_due)
        await job(posts.publish_due)
        check(f"{name}, không tự đăng lại", state(row["id"])["state"] == want and len(calls) == 1)
        sales.delete(f"/marketing/posts/{row['id']}")

    calls.clear()
    graph, settings.FACEBOOK_GRAPH_URL = settings.FACEBOOK_GRAPH_URL, "http://127.0.0.1:9"
    row = post(body="Không nối được tới Facebook").json()
    await job(posts.publish_due)
    settings.FACEBOOK_GRAPH_URL = graph
    check("Không nối được thì chắc chắn chưa đăng", state(row["id"])["state"] == "failed")
    hand = post(body="Bài TikTok tới giờ", channel="tiktok").json()
    await job(posts.publish_due)
    check(
        "Bài TikTok không bao giờ tự đăng", state(hand["id"])["state"] == "scheduled" and not calls
    )
    long = post(body="x" * 1501, channel="google")
    check("Bài Google quá dài bị từ chối", long.status_code == 400, long.text)
    url = f"/marketing/posts/{hand['id']}"
    sales.post(f"{url}/posted", json={"url": "https://www.tiktok.com/@goan/video/1"})
    back = sales.put(
        url,
        json={**base, "channel": "tiktok", "body": "Sửa lại", "photo": None, "scheduled": False},
    ).json()
    check(
        "Sửa bài đăng tay thì về nháp, bỏ link cũ",
        (back["state"], back["external_url"], back["posted_at"]) == ("draft", None, None),
        back,
    )
    httpx.get(back["link"].replace(settings.PUBLIC_BASE_URL.rstrip("/"), BASE), headers=PHONE)
    sales.delete(url)
    async with SessionFactory() as db:
        closed = await db.scalar(
            select(MarketingLink.closed_at).where(
                MarketingLink.code == back["link"].rsplit("/", 1)[-1]
            )
        )
    check("Xoá bài thì link của bài ngừng đếm", closed is not None)
    up = sales.post("/marketing/posts/photo", files={"file": ("a.jpg", img, "image/jpeg")}).json()
    swap = post(body="Bài đổi ảnh", photo=up["photo"], scheduled=False).json()
    sales.put(
        f"/marketing/posts/{swap['id']}",
        json={**base, "body": "Bài đổi ảnh", "photo": None, "scheduled": False},
    )
    check("Bỏ ảnh khỏi bài thì ảnh cũ bị xoá", httpx.get(BASE + up["url"]).status_code == 404)
    sales.delete(f"/marketing/posts/{swap['id']}")

    calls.clear()
    code = await voucher()
    row = post(body="Mã {ma}", promo_code=code.lower()).json()
    check("Bài có mã điền đúng mã", row["text"] == f"Mã {code}", row)
    await expire(code)
    late = post(body="Bài trễ giờ").json()
    async with SessionFactory() as db:
        await db.execute(
            update(MarketingPost)
            .where(MarketingPost.id == uuid.UUID(late["id"]))
            .values(publish_at=at - timedelta(hours=3))
        )
        await db.commit()
    await job(posts.publish_due)
    check("Voucher hết hạn thì không đăng bài", state(row["id"])["state"] == "failed" and not calls)
    check("Quá giờ hẹn 2 tiếng thì không tự đăng", state(late["id"])["state"] == "failed")

    async with SessionFactory() as db:
        await db.execute(
            update(MarketingPost)
            .where(MarketingPost.id == uuid.UUID(late["id"]))
            .values(state="publishing", updated_at=at - timedelta(minutes=30))
        )
        await db.commit()
    await job(posts.publish_due)
    check("Máy chủ dừng giữa chừng thì chờ người xem", state(late["id"])["state"] == "unsure")
    wrong = sales.post(
        f"/marketing/posts/{late['id']}/posted", json={"url": "https://facebook.com.evil.test/1"}
    )
    check("Link bài phải thuộc Facebook", wrong.status_code == 400, wrong.text)
    tricks = ("https://evil.test\\\\@facebook.com/1", "https://a@facebook.com/1")
    check(
        "Link lách tên miền bị từ chối",
        all(
            sales.post(f"/marketing/posts/{late['id']}/posted", json={"url": u}).status_code == 400
            for u in tricks
        ),
    )
    done = sales.post(
        f"/marketing/posts/{late['id']}/posted", json={"url": "https://www.facebook.com/goan/1"}
    ).json()
    check("Dán link là thành đã đăng", done["state"] == "posted", done)
    again = sales.post(
        f"/marketing/posts/{late['id']}/posted", json={"url": "https://www.facebook.com/goan/2"}
    ).json()
    check(
        "Dán nhầm link thì dán lại được, ngày đăng giữ nguyên",
        again.get("external_url", "").endswith("/2") and again["posted_at"] == done["posted_at"],
        again,
    )

    await job(posts.refresh_stats)
    seen = state(one["id"])
    check("Lấy được lượt xem, lượt thích", (seen["views"], seen["likes"]) == (321, 12), seen)

    answers[:] = [(401, {"error": {"code": 190, "message": "expired"}})]
    calls.clear()
    dead = post(body="Khoá hết hạn").json()
    await job(posts.publish_due)
    fb = next(c for c in sales.get("/marketing/channels").json() if c["key"] == "facebook")
    check(
        "Khoá chết thì báo nối lại", state(dead["id"])["state"] == "failed" and not fb["connected"]
    )
    post(body="Bài kế tiếp")
    await job(posts.publish_due)
    check("Khoá chết thì thôi gọi Facebook", len(calls) == 1)

    async with SessionFactory() as db:
        await db.execute(
            update(MarketingPost)
            .where(
                or_(
                    MarketingPost.publish_at > at + timedelta(hours=1),
                    MarketingPost.title.in_([t.title for t in templates.STARTER]),
                )
            )
            .values(publish_at=None, title="Bài cũ của lần thử trước")
        )
        await db.commit()
    key = {"Idempotency-Key": secrets.token_hex(8)}
    twice = await together(
        sales, *[("/marketing/posts", {**base, "body": "Bấm hai lần", "scheduled": False}, key)] * 2
    )
    ids = {r.json()["id"] for r in twice if r.status_code == 201}
    check("Bấm Lưu hai lần chỉ ra một bài", len(ids) == 1, [r.text for r in twice])
    tries = await together(
        sales,
        *(
            ("/marketing/posts/starter", {}, {"Idempotency-Key": secrets.token_hex(8)})
            for _ in range(3)
        ),
    )
    check(
        "Ba lần nạp lịch mẫu cùng lúc chỉ ra một lịch",
        sorted(r.status_code for r in tries) == [201, 409, 409],
        [r.status_code for r in tries],
    )
    plan = next(r.json() for r in tries if r.status_code == 201)
    check(
        "Lịch mẫu 4 tuần có 12 bản nháp",
        len(plan) == 12 and {p["state"] for p in plan} == {"draft"},
    )
    days = {
        datetime.fromisoformat(p["publish_at"]).astimezone(timezone(timedelta(hours=7))).weekday()
        for p in plan
    }
    check("Ba bài một tuần: thứ ba, thứ năm, thứ sáu", days == {1, 3, 4}, days)
    check("Nạp lần hai bị chặn", sales.post("/marketing/posts/starter").status_code == 409)
    sales.delete(f"/marketing/posts/{plan.pop()['id']}")
    refill = sales.post("/marketing/posts/starter").json()
    check("Thiếu một bài thì chỉ nạp bài thiếu", len(refill) == 1, refill)
    plan += refill
    order = sorted(plan, key=lambda p: p["publish_at"])
    async with SessionFactory() as db:
        for i, p in enumerate(order):
            week = datetime.fromisoformat(p["publish_at"]) - timedelta(weeks=1)
            await db.execute(
                update(MarketingPost)
                .where(MarketingPost.id == uuid.UUID(p["id"]))
                .values(publish_at=None if i == 11 else week)
            )
        await db.commit()
    later = sales.post("/marketing/posts/starter").json()
    held = {datetime.fromisoformat(p["publish_at"]) - timedelta(weeks=1) for p in order[:11]}
    check(
        "Tuần sau nạp lại: chỉ ba bài đã qua, vào giờ còn trống, nháp bỏ ngày vẫn tính là có",
        {p["title"] for p in later} == {p["title"] for p in order[:3]}
        and not held & {datetime.fromisoformat(p["publish_at"]) for p in later},
        [(p["title"], p["publish_at"]) for p in later],
    )
    plan += later
    check("Mỗi bài một link riêng", len({p["link"] for p in plan}) == len(plan) == 15)
    check(
        "Xoá bản nháp được",
        all(sales.delete(f"/marketing/posts/{p['id']}").status_code == 204 for p in plan),
    )

    async with SessionFactory() as db:
        await channels.connect_facebook(db, page_id="77", name="GoAn thử", token="khoa-thu")
        await db.execute(
            update(MarketingChannel)
            .where(MarketingChannel.key == "facebook")
            .values(token_encrypted="AAAAAAAAAAD_____")
        )
        await db.commit()
    await job(posts.publish_due)
    fb = next(c for c in sales.get("/marketing/channels").json() if c["key"] == "facebook")
    check("Khoá lưu hỏng thì báo nối lại, việc nền không sập", bool(fb["error"]), fb)
    sold = await voucher(limit=0)
    async with SessionFactory() as db:
        await channels.connect_facebook(db, page_id="77", name="GoAn thử", token="khoa-thu")
    calls.clear()
    row = post(body="Mã {ma}", promo_code=sold).json()
    await job(posts.publish_due)
    check(
        "Voucher hết lượt thì không đăng bài",
        state(row["id"])["state"] == "failed" and sold not in str(calls),
    )


async def sending(sales: httpx.Client, boss: httpx.Client) -> None:
    settings.MARKETING_START_HOUR, settings.MARKETING_END_HOUR = 0, 24
    yes, a = await rider(token="may")
    no, _ = await rider(token="may")
    mail, m = await rider(gmail=True, trips=1)
    dead, d = await rider(token="invalid", gmail=True)
    gone, g = await rider(token="may")

    check("Mặc định không nhận gì", a.get("/offers").json()["push"] is False)
    check("Chưa đi chuyến nào thì chưa mời", a.get("/offers").json()["invite"] is False)
    check("Sau chuyến đầu mới mời nhận ưu đãi", m.get("/offers").json()["invite"] is True)
    r = a.put("/offers", json={"via": "email", "granted": True, "lang": "vi"})
    check("Chưa có Gmail thì không bật email được", r.status_code == 400, r.text)
    a.put("/offers", json={"via": "push", "granted": True, "source": "home", "lang": "vi"})
    m.put("/offers", json={"via": "email", "granted": True, "lang": "en"})
    d.put("/offers", json={"via": "push", "granted": True, "lang": "vi"})
    d.put("/offers", json={"via": "email", "granted": True, "lang": "vi"})
    g.put("/offers", json={"via": "push", "granted": True, "lang": "vi"})
    check("Trả lời rồi thì thôi mời", m.get("/offers").json()["invite"] is False)
    async with SessionFactory() as db:
        proof = await db.scalar(select(MarketingConsent).where(MarketingConsent.user_id == mail))
    check(
        "Có bằng chứng: câu chữ khách đã xem",
        proof and proof.wording == consent.WORDING["en"]["email"],
        proof and proof.wording,
    )

    code = await voucher()
    draft = {
        "name": "Tin thử",
        "audience": "all",
        "title": "Cuối tuần có mã",
        "body": "Nhập mã lúc đặt chuyến trong app.",
        "promo_code": code,
    }

    def act(who: httpx.Client, row: dict, what: str, **body: object) -> httpx.Response:
        return who.post(f"/marketing/campaigns/{row['id']}/{what}", json=body or None)

    bad = {**draft, "promo_code": None, "body": "Nhập mã {ma} lúc đặt chuyến."}
    r = sales.post("/marketing/campaigns", json=bad)
    check("Tin có ô mã mà không chọn voucher bị từ chối", r.status_code == 400, r.text)
    r = sales.post("/marketing/campaigns", json={**draft, "title": "Mã {ma} cho bạn"})
    check("Tiêu đề không nhận ô mã", r.status_code == 400, r.text)
    night = {**draft, "send_at": "2027-06-01T00:30:00+07:00"}
    r = sales.post("/marketing/campaigns", json=night)
    check("Không hẹn được giờ ngoài khung gửi", r.status_code == 400, r.text)
    r = sales.post("/marketing/campaigns", json={**night, "send_at": "2027-06-01T20:59:00+07:00"})
    check("Hẹn trong khung giờ Việt Nam thì nhận", r.status_code == 201, r.text)
    key = {"Idempotency-Key": secrets.token_hex(8)}
    twice = await together(
        sales, *[("/marketing/campaigns", {**draft, "title": "Hai dòng\r\nBcc: x"}, key)] * 2
    )
    check(
        "Bấm hai lần chỉ ra một tin, tiêu đề luôn một dòng",
        len({r.json()["id"] for r in twice if r.status_code == 201}) == 1
        and twice[0].json().get("title") == "Hai dòng Bcc: x",
        [r.text for r in twice],
    )

    def launch(**more: object) -> dict:
        row = sales.post("/marketing/campaigns", json={**draft, **more}).json()
        row = act(sales, row, "submit").json()
        r = act(boss, row, "approve", seen=row["updated_at"])
        assert r.status_code == 200, r.text
        return r.json()

    def seen(row: dict) -> dict:
        return next(c for c in sales.get("/marketing/campaigns").json() if c["id"] == row["id"])

    count = sales.get("/marketing/campaigns/audience", params={"audience": "all"}).json()
    check(
        "Đếm trước: 4 người đồng ý trong nhóm", count["agreed"] == 4 and count["total"] >= 5, count
    )

    row = sales.post("/marketing/campaigns", json=draft).json()
    await job(campaigns.send_due)
    check("Bản nháp không gửi cho ai", await got(row["id"], yes) is None)
    r = act(boss, row, "approve", seen=row["updated_at"])
    check("Chưa trình thì Boss cũng không duyệt được", r.status_code == 409)
    row = act(sales, row, "submit").json()
    r = act(sales, row, "approve", seen=row["updated_at"])
    check("Kinh doanh không tự duyệt được", r.status_code == 403, r.text)
    await job(campaigns.send_due)
    check("Chờ duyệt không gửi cho ai", await got(row["id"], yes) is None)
    old = row
    sales.put(f"/marketing/campaigns/{row['id']}", json={**draft, "title": "Đổi lời phút chót"})
    r = act(boss, row, "approve", seen=old["updated_at"])
    check("Đang chờ duyệt mà sửa thì phải trình lại", r.status_code == 409)
    row = act(sales, row, "submit").json()
    r = act(boss, row, "approve", seen=old["updated_at"])
    check("Boss không duyệt nhầm bản chưa đọc", r.status_code == 409, r.text)
    r = act(sales, row, "reject", reason="Tự trả lại")
    check("Kinh doanh không trả lại hộ Boss được", r.status_code == 403, r.text)
    r = act(boss, row, "reject", reason="Nói rõ hạn dùng")
    check("Trả lại kèm lý do", r.json()["review_note"] == "Nói rõ hạn dùng", r.text)
    row = act(sales, row, "submit").json()
    row = act(boss, row, "approve", seen=row["updated_at"]).json()

    dying = await voucher()
    r = sales.post("/marketing/campaigns", json={**draft, "promo_code": dying})
    late_row = act(sales, r.json(), "submit").json()
    await expire(dying)
    r = act(boss, late_row, "approve", seen=late_row["updated_at"])
    check("Voucher hết hạn thì không duyệt được", r.status_code == 400, r.text)

    async with SessionFactory() as db:
        await erasure.erase(db, await db.get(User, gone))
        await db.commit()
        left = await db.get(User, gone, populate_existing=True)
        proof = await last_word(gone)
        check(
            "Xoá tài khoản thì tắt nhận ưu đãi, có bằng chứng",
            not (left.offers_push or left.offers_email)
            and (proof.via, proof.granted, proof.source) == ("push", False, "erase"),
        )
    locked, k = await rider(token="may")
    k.put("/offers", json={"via": "push", "granted": True, "lang": "vi"})
    await change(locked, status=UserStatus.SUSPENDED)
    worker, _ = await rider(token="may")
    await change(worker, role=UserRole.DRIVER, offers_push=True)

    settings.MARKETING_START_HOUR = settings.MARKETING_END_HOUR = 0
    await job(campaigns.send_due)
    check("Ngoài khung giờ thì không gửi", await got(row["id"], yes) is None)
    here = datetime.now(timezone(timedelta(hours=7))).hour
    utc = datetime.now(timezone.utc).hour
    settings.MARKETING_START_HOUR, settings.MARKETING_END_HOUR = utc, utc + 1
    await job(campaigns.send_due)
    check("Khung giờ tính theo giờ Việt Nam", await got(row["id"], yes) is None)
    settings.MARKETING_START_HOUR, settings.MARKETING_END_HOUR = here, here + 1
    await asyncio.gather(*(job(campaigns.send_due) for _ in range(3)))
    await job(campaigns.send_due)
    check("Người đồng ý thông báo nhận qua máy", await got(row["id"], yes) == "push")
    check("Người chưa đồng ý không nhận gì", await got(row["id"], no) is None)
    check("Người đồng ý email nhận qua Gmail", await got(row["id"], mail) == "email")
    check("Máy đã gỡ app thì chuyển sang email", await got(row["id"], dead) == "email")
    check("Tài khoản đã xoá không nhận gì", await got(row["id"], gone) is None)
    settings.MARKETING_START_HOUR, settings.MARKETING_END_HOUR = 0, 24
    check("Chạy nhiều lần vẫn một thư mỗi người", len(mails) == 2, len(mails))
    check("Ghi đã gửi trước khi thư đi", claims == [True, True], claims)
    check("Tài khoản bị khoá không nhận gì", await got(row["id"], locked) is None)
    check("Tài xế không nhận tin gửi khách", await got(row["id"], worker) is None)
    spent = await email_login.sent_today(get_redis())
    check("Thư ưu đãi trừ vào hạn thư chung trong ngày", spent == 2, spent)
    to, subject, body, stop = mails[0]
    check("Tiêu đề thư mở đầu bằng [QC]", subject.startswith("[QC] "), subject)
    check("Thư có mã, link ngừng nhận ở cuối", code in body and body.rstrip().endswith(stop), body)
    now_row = seen(row)
    check(
        "Kết quả đếm đúng và tin đã xong",
        (now_row["push"], now_row["email"], now_row["missed"], now_row["state"])
        == (1, 2, 0, "done"),
        now_row,
    )

    async with SessionFactory() as db:
        send_id = await db.scalar(
            select(MarketingSend.id).where(
                MarketingSend.campaign_id == uuid.UUID(row["id"]), MarketingSend.user_id == yes
            )
        )
        db.add(trip(yes, datetime.now(timezone.utc) + timedelta(minutes=40)))
        db.add(trip(mail, datetime.now(timezone.utc) + timedelta(days=8)))
        await db.commit()
    m.post(f"/offers/{send_id}/opened")
    check("Người khác không đánh dấu mở hộ được", seen(row)["opened"] == 0)
    a.post(f"/offers/{send_id}/opened")
    check("Bấm thông báo thì tính đã mở", seen(row)["opened"] == 1)
    check("Đếm người đi chuyến trong 7 ngày", seen(row)["riders"] == 1, seen(row))

    second = launch(name="Tin thứ hai trong tuần")
    await job(campaigns.send_due)
    check("Một tuần chỉ một tin mỗi khách", await got(second["id"], yes) is None)
    act(sales, second, "stop")
    await forget_week(yes, mail, dead)
    await job(campaigns.send_due)
    check("Dừng rồi thì không gửi nữa", await got(second["id"], yes) is None)

    web = httpx.Client(base_url=BASE, headers=PHONE)
    path = stop.split("/t/")[-1]
    owner, me = (mail, m) if to.startswith("khach") and to == await address(mail) else (dead, d)
    r = web.get(f"/t/ngung/{path.split('/')[-1]}")
    check(
        "Mở link ngừng nhận chưa đổi gì", r.status_code == 200 and me.get("/offers").json()["email"]
    )
    r = web.post(f"/t/ngung/{path.split('/')[-1]}")
    check(
        "Bấm ngừng là ngừng ngay và báo lại",
        "đã ngừng" in r.text and not me.get("/offers").json()["email"],
    )
    proof = await last_word(owner)
    check(
        "Ngừng nhận cũng có bằng chứng",
        (proof.via, proof.granted, proof.source) == ("email", False, "email"),
    )
    cut = web.post(f"/t/ngung/{path.split('/')[-1][:20]}")
    check(
        "Link ngừng bị cắt cụt thì nói thẳng là chưa ngừng",
        cut.status_code == 200 and "không đúng" in cut.text and "đã ghi nhận" not in cut.text,
    )
    check("Link ngừng giả không lỗi", web.post(f"/t/ngung/{uuid.uuid4()}").status_code == 200)
    before = seen(row)["opened"]
    web.get(f"/t/m/{path.split('/')[-1]}", headers={"User-Agent": "Googlebot"})
    check("Máy quét mở link trong thư không tính", seen(row)["opened"] == before)
    r = web.get(
        body.split("Xem thêm: ")[1].split()[0].replace(settings.PUBLIC_BASE_URL.rstrip("/"), "")
    )
    check(
        "Link trong thư dẫn về trang kèm mã",
        r.headers["location"].endswith(f"?ma={code}"),
        r.headers,
    )

    settings.MARKETING_EMAILS_PER_DAY = 0
    m.put("/offers", json={"via": "email", "granted": True, "lang": "vi"})
    d.put("/offers", json={"via": "push", "granted": False, "lang": "vi"})
    d.put("/offers", json={"via": "email", "granted": True, "lang": "vi"})
    third = launch(name="Hết lượt email hôm nay")
    await job(campaigns.send_due)
    check("Hết trần email thì để dành, không mất lượt", await got(third["id"], mail) is None)
    check("Còn người chờ thì tin chưa xong", seen(third)["state"] == "approved")
    settings.MARKETING_EMAILS_PER_DAY = 100
    await expire(code)
    await job(campaigns.send_due)
    check(
        "Voucher hết hạn thì thôi gửi, tin đã vào hộp vẫn giữ",
        seen(third)["state"] == "done" and await got(third["id"], mail) is None,
    )
    fresh = await voucher()
    sent_before = len(mails)
    fourth = launch(name="Gửi tiếp hôm sau", promo_code=fresh)
    await job(campaigns.send_due)
    check("Có lượt lại thì gửi", len(mails) - sent_before == 2, len(mails) - sent_before)
    check("Tin sau vẫn chỉ một thư mỗi người", await got(fourth["id"], mail) == "email")

    act(sales, fourth, "stop")
    await breakdowns(sales, launch, seen, (mail, m), (dead, d), (yes, a))
    await outages(sales, launch, seen)
    await timing(sales, launch, seen)
    await groups()
    new, n = await rider(token="may", age_days=4)
    late, o = await rider(token="may", age_days=60)
    n.put("/offers", json={"via": "push", "granted": True, "lang": "vi"})
    o.put("/offers", json={"via": "push", "granted": True, "lang": "vi"})
    auto = {"name": "Tự động", "audience": "never", "auto": True, "promo_code": None}
    running = launch(**auto)
    await job(campaigns.send_due)
    check("Tin tự động tới khách mới 3 ngày chưa đi", await got(running["id"], new) == "push")
    check("Khách cũ hai tháng không bị nhắn", await got(running["id"], late) is None)
    check("Tin tự động chạy tiếp, không tự xong", seen(running)["state"] == "approved")
    await forget_week(new)
    await job(campaigns.send_due)
    async with SessionFactory() as db:
        times = await db.scalar(
            select(func.count()).select_from(MarketingSend).where(MarketingSend.user_id == new)
        )
    check("Tin tự động chỉ gửi một lần mỗi người", times == 1, times)
    twin, rival = [
        act(
            sales, sales.post("/marketing/campaigns", json={**draft, **auto}).json(), "submit"
        ).json()
        for _ in range(2)
    ]
    r = act(boss, twin, "approve", seen=twin["updated_at"])
    check("Hai tin tự động cùng nhóm bị chặn", r.status_code == 409, r.text)
    act(sales, running, "stop")
    both = await together(
        boss,
        *(
            (f"/marketing/campaigns/{t['id']}/approve", {"seen": t["updated_at"]}, {})
            for t in (twin, rival)
        ),
    )
    check(
        "Duyệt hai tin tự động cùng lúc chỉ một tin chạy",
        sorted(r.status_code for r in both) == [200, 409],
        [r.text for r in both],
    )
    act(sales, twin, "stop")
    act(sales, rival, "stop")
    check(
        "Nhóm không hợp với tự động bị chặn",
        sales.post(
            "/marketing/campaigns", json={**draft, "audience": "all", "auto": True}
        ).status_code
        == 400,
    )


async def breakdowns(
    sales: httpx.Client,
    launch: Callable[..., dict],
    seen: Callable[[dict], dict],
    first: tuple[uuid.UUID, httpx.Client],
    second: tuple[uuid.UUID, httpx.Client],
    third: tuple[uuid.UUID, httpx.Client],
) -> None:
    redis = get_redis()
    (one, m), (two, d), (phone, a) = first, second, third
    a.put("/offers", json={"via": "push", "granted": False, "lang": "vi"})
    plain = {"promo_code": None, "body": "Nội dung tin thử không kèm mã."}

    async def rest() -> None:
        await redis.delete(campaigns.REST, campaigns.PUSH_REST)
        await forget_week(one, two, phone)

    def stop(row: dict) -> None:
        sales.post(f"/marketing/campaigns/{row['id']}/stop")

    async def both(row: dict) -> list[str | None]:
        return sorted((await got(row["id"], one), await got(row["id"], two)), key=str)

    def fails(unsent: bool) -> Callable[[], Awaitable[None]]:
        async def fail() -> None:
            raise mailer.EmailError("hỏng", unsent=unsent)

        return fail

    await rest()
    settings.MARKETING_EMAILS_PER_DAY = int(await redis.get(campaigns._counter()) or 0) + 1
    row = launch(name="Hết lượt giữa chừng", **plain)
    await job(campaigns.send_due)
    check(
        "Hết lượt email giữa chừng thì người sau được để dành", await both(row) == [None, "email"]
    )
    settings.MARKETING_EMAILS_PER_DAY = 100
    await job(campaigns.send_due)
    check("Có lượt lại thì người sau vẫn nhận", await both(row) == ["email", "email"])

    await rest()
    row = launch(name="Máy thư hỏng", **plain)
    on_mail.append(fails(unsent=True))
    await job(campaigns.send_due)
    check("Máy thư hỏng thì không ai mất lượt", await both(row) == [None, None])
    await job(campaigns.send_due)
    check("Máy thư vừa hỏng thì nghỉ, không gọi dồn", await both(row) == [None, None])
    await rest()
    await job(campaigns.send_due)
    check("Máy thư chạy lại thì gửi đủ", await both(row) == ["email", "email"])

    await rest()
    row = launch(name="Đứt giữa chừng", **plain)
    on_mail.append(fails(unsent=False))
    await job(campaigns.send_due)
    check("Không rõ thư đi chưa thì không gửi lại", await both(row) == [None, "missed"])
    lost = one if await got(row["id"], one) == "missed" else two
    stop(row)
    await redis.delete(campaigns.REST)
    row = launch(name="Tin kế tiếp", **plain)
    await job(campaigns.send_due)
    check(
        "Không rõ thư tới chưa thì vẫn tính vào trần một tuần", await got(row["id"], lost) is None
    )
    stop(row)

    await rest()
    row = launch(name="Đổi ý lúc đang gửi", **plain)

    async def regret() -> None:
        async with SessionFactory() as db:
            await db.execute(update(User).where(User.id.in_((one, two))).values(offers_email=False))
            await db.commit()

    on_mail.append(regret)
    await job(campaigns.send_due)
    check("Tắt nhận lúc đang gửi thì người đó không nhận", await both(row) == [None, "email"])
    stop(row)
    await change(one, offers_email=True)

    await rest()
    await change(
        phone, offers_push=True, offers_email=True, login_email=f"{uuid.uuid4()}@goan.test"
    )
    await change(one, offers_email=False)
    row = launch(name="Tắt lúc máy đang nhận", **plain)
    push = campaigns.notifications.push_outcome
    for name, off in (
        ("Tắt cả hai lúc đang đẩy thì không có thư đi theo", {"offers_email": False}),
        ("Bị khoá lúc đang đẩy thì không có thư đi theo", {"status": UserStatus.SUSPENDED}),
    ):

        async def refuse(*_: object, _off: dict = off, **__: object) -> tuple[str, int]:
            await change(phone, **_off)
            return "gone", 0

        campaigns.notifications.push_outcome = refuse  # type: ignore[assignment]
        before = len(mails)
        await job(campaigns.send_due)
        campaigns.notifications.push_outcome = push  # type: ignore[assignment]
        check(name, len(mails) == before and await got(row["id"], phone) == "missed")
        stop(row)
        await rest()
        await change(phone, offers_email=True)
        row = launch(name="Khoá lúc máy đang nhận", **plain)
    stop(row)
    await change(phone, offers_push=False, offers_email=False, status=UserStatus.ACTIVE)
    await change(one, offers_email=True)

    await rest()
    day = datetime.now(timezone.utc).strftime("%Y%m%d")
    spent = await redis.get(f"email:sent:{day}")
    await redis.set(f"email:sent:{day}", settings.EMAIL_MAX_PER_DAY // 2)
    row = launch(name="Chừa thư đăng nhập", **plain)
    await job(campaigns.send_due)
    check("Chừa nửa hạn thư cho mã đăng nhập", await got(row["id"], one) is None)
    await redis.set(f"email:sent:{day}", spent or 0)
    async with SessionFactory() as db:
        await db.execute(
            update(MarketingCampaign)
            .where(MarketingCampaign.id == uuid.UUID(row["id"]))
            .values(approved_at=datetime.now(timezone.utc) - timedelta(days=4))
        )
        await db.commit()
    settings.MARKETING_EMAILS_PER_DAY = 0
    await job(campaigns.send_due)
    settings.MARKETING_EMAILS_PER_DAY = 100
    ended = seen(row)
    check(
        "Hết hạn gửi mà còn người thì ghi rõ còn bao nhiêu",
        ended["state"] == "done" and "còn 1 người" in (ended["review_note"] or ""),
        ended,
    )

    r = m.delete("/users/me/login-email")
    state = m.get("/offers").json()
    check(
        "Huỷ liên kết Gmail thì tắt luôn nhận qua email",
        r.status_code == 200 and state["email"] is False and state["email_ready"] is False,
        (r.text, state),
    )
    proof = await last_word(one)
    check(
        "Huỷ liên kết Gmail cũng có bằng chứng", (proof.granted, proof.source) == (False, "unlink")
    )
    m.put("/offers", json={"via": "email", "granted": False, "lang": "vi"})
    d.put("/offers", json={"via": "email", "granted": False, "lang": "vi"})


async def last_word(user_id: uuid.UUID) -> MarketingConsent:
    async with SessionFactory() as db:
        return (
            await db.scalars(
                select(MarketingConsent)
                .where(MarketingConsent.user_id == user_id)
                .order_by(MarketingConsent.created_at.desc())
                .limit(1)
            )
        ).one()


class Firebase(phones.FcmPushProvider):
    def __init__(self, reply: Callable[[int], httpx.Response], *, key: bool = True) -> None:
        super().__init__(
            {
                "project_id": "goan-thu",
                "client_email": "thu@goan.test",
                "token_uri": "https://oauth.goan.test/token",
                "private_key": "khoá hỏng",
            }
        )
        if key:
            self._token, self._token_exp = "khoa", time.time() + 3600
        self.reply = reply
        self.asked: list[str] = []

    async def send(self, *args: list[str], **kwargs: Any) -> phones.PushResult:
        def answer(request: httpx.Request) -> httpx.Response:
            self.asked.append(json.loads(request.content)["message"]["token"])
            return self.reply(len(self.asked))

        real = httpx.AsyncClient
        httpx.AsyncClient = lambda **k: real(transport=httpx.MockTransport(answer), **k)  # type: ignore[assignment, misc]
        try:
            return await super().send(*args, **kwargs)
        finally:
            httpx.AsyncClient = real  # type: ignore[misc]


def says(status: int, word: str = "") -> Callable[[int], httpx.Response]:
    return lambda _: httpx.Response(status, text=word)


def breaks(error: Exception) -> Callable[[int], httpx.Response]:
    def fail(_: int) -> httpx.Response:
        raise error

    return fail


async def outages(
    sales: httpx.Client, launch: Callable[..., dict], seen: Callable[[dict], dict]
) -> None:
    redis = get_redis()
    works = phones._provider
    plain = {"promo_code": None, "body": "Nội dung tin thử không kèm mã."}

    async def crowd(
        n: int, *, push: bool = False, email: bool = False, each: int = 1
    ) -> list[uuid.UUID]:
        who = [(await rider(token="may", gmail=email))[0] for _ in range(n)]
        async with SessionFactory() as db:
            for user_id in who:
                for _ in range(each - 1):
                    db.add(
                        PushToken(
                            user_id=user_id,
                            token=f"may-{secrets.token_hex(6)}",
                            platform=DevicePlatform.ANDROID,
                        )
                    )
            await db.commit()
        for user_id in who:
            await change(user_id, offers_push=push, offers_email=email)
        return who

    async def alive(who: list[uuid.UUID]) -> int:
        async with SessionFactory() as db:
            return int(
                await db.scalar(
                    select(func.count())
                    .select_from(PushToken)
                    .where(PushToken.user_id.in_(who), PushToken.is_active.is_(True))
                )
                or 0
            )

    async def result(row: dict, who: list[uuid.UUID]) -> list[str | None]:
        return [await got(row["id"], user_id) for user_id in who]

    async def run(provider: phones.PushProvider = works) -> None:
        phones._provider = provider
        await job(campaigns.send_due)
        phones._provider = works

    async def over(row: dict, who: list[uuid.UUID]) -> None:
        sales.post(f"/marketing/campaigns/{row['id']}/stop")
        for user_id in who:
            await change(user_id, offers_push=False, offers_email=False)
        await redis.delete(campaigns.REST, campaigns.PUSH_REST, campaigns.PUSH_MISSES)

    def broken(**how: bool) -> None:
        async def fail() -> None:
            raise mailer.EmailError("hỏng", **how)

        on_mail.append(fail)

    ok = says(200)
    slow, refused = breaks(httpx.ReadTimeout("chậm")), httpx.ConnectError("hỏng")
    for name, down, each, lost in (
        ("Khoá Firebase hỏng", Firebase(ok, key=False), 1, 0),
        ("Không nối được Firebase, mỗi khách hai máy", Firebase(breaks(refused)), 2, 0),
        ("Firebase lỗi 503", Firebase(says(503)), 1, 3),
        ("Cắm nhầm khoá dự án khác", Firebase(says(403, "SENDER_ID_MISMATCH")), 1, 3),
        ("Firebase đứt giữa chừng", Firebase(slow), 1, 3),
    ):
        who = await crowd(5, push=True, each=each)
        row = launch(name=name, **plain)
        await run(down)
        asked = len(down.asked)
        await run(down)
        shown = await result(row, who)
        rest = await redis.ttl(campaigns.PUSH_REST)
        check(
            f"{name}: mất nhiều nhất {lost} người rồi nghỉ 30 phút, không gỡ máy của ai",
            (shown.count("missed"), shown.count(None)) == (lost, 5 - lost)
            and len(down.asked) == asked
            and 0 < rest <= campaigns.REST_SECONDS
            and await alive(who) == 5 * each
            and seen(row)["state"] == "approved",
            (shown, asked, len(down.asked), rest, await alive(who)),
        )
        rules = sales.get("/marketing/campaigns/rules").json()
        check("Console nói rõ thông báo đang nghỉ", "tạm nghỉ" in rules[0], rules)
        await redis.delete(campaigns.PUSH_REST)
        await run(down)
        shown = await result(row, who)
        probed = lost + bool(lost)
        check(
            f"{name}: nghỉ xong vẫn hỏng thì chỉ thử thêm một người",
            shown.count("missed") == probed and await redis.exists(campaigns.PUSH_REST),
            shown,
        )
        await redis.delete(campaigns.PUSH_REST)
        await run(Firebase(ok))
        shown = await result(row, who)
        check(
            f"{name}: chạy lại thì gửi đủ người còn lại", shown.count("push") == 5 - probed, shown
        )
        await over(row, who)

    who = await crowd(8, push=True)
    row = launch(name="Một máy lỗi riêng", **plain)
    await run(Firebase(lambda n: httpx.Response(401 if n % 2 else 200)))
    check(
        "Máy lỗi riêng không chặn người khác",
        await result(row, who) == ["missed", "push"] * 4
        and not await redis.exists(campaigns.PUSH_REST),
        await result(row, who),
    )
    await over(row, who)

    def second_cut(n: int) -> httpx.Response:
        if n == 1:
            return httpx.Response(200)
        raise refused

    who = await crowd(1, push=True, email=True, each=2)
    row = launch(name="Máy thứ hai không nối được", **plain)
    before = len(mails)
    await run(Firebase(second_cut))
    await redis.delete(campaigns.REST, campaigns.PUSH_REST)
    await run(Firebase(ok))
    check(
        "Một máy đã nhận, máy kia đứt thì không gửi lại, không gửi thêm email",
        await result(row, who) == ["missed"] and len(mails) == before,
        (await result(row, who), len(mails) - before),
    )
    await over(row, who)

    who = await crowd(1, push=True)

    async def ring(db: AsyncSession) -> int:
        return await campaigns.notifications.send_push(db, who[0], title="Thử", body="Thử")

    phones._provider = Firebase(ok)
    rang = await job(ring)
    phones._provider = Firebase(says(404, "UNREGISTERED"))
    dead = await job(ring)
    phones._provider = works
    check(
        "Máy còn app trả 1, máy đã gỡ app trả 0 và bị gỡ khỏi danh sách",
        (rang, dead, await alive(who)) == (1, 0, 0),
        (rang, dead, await alive(who)),
    )

    for name, down, want in (
        ("Thông báo chưa đi được thì đợi, không đốt lượt email", Firebase(ok, key=False), None),
        ("Firebase từ chối rõ ràng thì chuyển sang email", Firebase(says(503)), "email"),
        ("Có thể đã tới máy thì không gửi thêm email", Firebase(slow), "missed"),
        ("Cổng Firebase quá giờ thì cũng không gửi thêm email", Firebase(says(504)), "missed"),
    ):
        who = await crowd(2, push=True, email=True)
        row = launch(name="Nhận cả hai đường", **plain)
        before = len(mails)
        await run(down)
        check(
            name,
            await result(row, who) == [want] * 2
            and len(mails) - before == (2 if want == "email" else 0),
            (await result(row, who), len(mails) - before),
        )
        await over(row, who)

    who = await crowd(1, push=True, email=True)
    row = launch(name="Cả hai cùng hỏng", **plain)
    broken(unsent=True)
    await run(Firebase(says(503)))
    check(
        "Máy thư hỏng thì nghỉ có hạn",
        0 < await redis.ttl(campaigns.REST) <= campaigns.REST_SECONDS,
    )
    await over(row, who)

    who = await crowd(2, email=True)
    row = launch(name="Có app nhưng chỉ nhận email", **plain)
    broken(unsent=True)
    await run()
    check(
        "Có app mà chỉ nhận email: máy thư hỏng không mất lượt",
        await result(row, who) == [None] * 2,
    )
    await redis.delete(campaigns.REST)
    await run()
    check("Máy thư chạy lại thì họ nhận", await result(row, who) == ["email"] * 2)
    await over(row, who)

    who = await crowd(3, email=True)
    row = launch(name="Một địa chỉ sai", **plain)
    broken(bad_address=True)
    await run()
    check(
        "Một địa chỉ sai không chặn người sau",
        await result(row, who) == ["missed", "email", "email"],
        await result(row, who),
    )
    await over(row, who)

    code = await voucher()
    who = await crowd(1, push=True)
    await change(who[0], inspection_due=date.today() + timedelta(days=9))
    sent = works.sent  # type: ignore[attr-defined]
    for more, want in (
        ({"promo_code": code}, ("promotions", code)),
        ({**plain, "audience": "all"}, ("search", "")),
        ({**plain, "audience": "inspection"}, ("errand", "")),
    ):
        row = launch(name="Nội dung thông báo", **more)
        await run()
        data = sent[-1]["data"]
        check(
            f"Bấm thông báo mở đúng trang {want[0]}",
            (data["screen"], data["code"]) == want and phones._channel(data) == "offers",
            data,
        )
        await forget_week(*who)
    check("Thông báo chuyến đi không đi kênh ưu đãi", phones._channel({"type": "trip"}) == "trip")
    await over(row, who)


async def timing(
    sales: httpx.Client, launch: Callable[..., dict], seen: Callable[[dict], dict]
) -> None:
    vietnam = timezone(timedelta(hours=7))
    plain = {"promo_code": None, "body": "Nội dung tin thử không kèm mã."}
    who = [(await rider(gmail=True))[0] for _ in range(2)]
    for user_id in who:
        await change(user_id, offers_email=True)

    async def result(row: dict) -> list[str | None]:
        return [await got(row["id"], user_id) for user_id in who]

    async def shift(row: dict, **values: object) -> None:
        async with SessionFactory() as db:
            await db.execute(
                update(MarketingCampaign)
                .where(MarketingCampaign.id == uuid.UUID(row["id"]))
                .values(**values)
            )
            await db.commit()

    def stop(row: dict) -> None:
        sales.post(f"/marketing/campaigns/{row['id']}/stop")

    at = datetime.now(timezone.utc)
    morning = (at.astimezone(vietnam) + timedelta(days=1)).replace(hour=10, minute=0)
    row = launch(name="Hẹn sáng mai", send_at=morning.isoformat(), **plain)
    await job(campaigns.send_due)
    check("Chưa tới giờ hẹn thì chưa gửi", await result(row) == [None, None])
    await shift(row, send_at=at - timedelta(hours=1), approved_at=at - timedelta(days=5))
    settings.MARKETING_EMAILS_PER_DAY = 0
    await job(campaigns.send_due)
    settings.MARKETING_EMAILS_PER_DAY = 100
    check("Hạn gửi tính từ giờ hẹn, không từ lúc duyệt", seen(row)["state"] == "approved")

    busy, campaigns.BUSY_SECONDS = campaigns.BUSY_SECONDS, -1
    await job(campaigns.send_due)
    campaigns.BUSY_SECONDS = busy
    check("Hết giờ của một lượt thì dừng, lượt sau làm tiếp", await result(row) == [None, None])

    async def press() -> None:
        stop(row)

    on_mail.append(press)
    await job(campaigns.send_due)
    check(
        "Bấm Dừng giữa chừng thì người sau không nhận",
        await result(row) == ["email", None] and seen(row)["state"] == "stopped",
        await result(row),
    )
    await forget_week(*who)
    await change(who[1], offers_email=False)
    row = launch(name="Dừng ở người cuối", **plain)
    on_mail.append(press)
    await job(campaigns.send_due)
    check("Bấm Dừng ở người cuối vẫn ghi là đã dừng", seen(row)["state"] == "stopped", seen(row))

    await forget_week(*who)
    await change(who[1], offers_email=True)
    sick, well = launch(name="Tin hỏng", **plain), launch(name="Tin lành", **plain)
    real = campaigns._run

    async def shaky(db: object, campaign_id: uuid.UUID, deadline: float) -> int:
        if campaign_id == uuid.UUID(sick["id"]):
            raise RuntimeError("tin hỏng")
        return await real(db, campaign_id, deadline)  # type: ignore[arg-type]

    campaigns._run = shaky  # type: ignore[assignment]
    raised = False
    try:
        await job(campaigns.send_due)
    except RuntimeError:
        raised = True
    campaigns._run = real
    check(
        "Một tin hỏng không chặn tin khác, và vẫn báo lỗi",
        raised and await result(well) == ["email", "email"],
        (raised, await result(well)),
    )
    stop(sick)
    stop(well)
    for user_id in who:
        await change(user_id, offers_email=False)


async def groups() -> None:
    made = {
        "mới": (await rider(age_days=5))[0],
        "hôm qua": (await rider(age_days=1))[0],
        "cũ": (await rider(age_days=60))[0],
        "một chuyến": (await rider(trips=1, last_days=0.5))[0],
        "hai chuyến": (await rider(trips=2, last_days=0.5))[0],
        "bốn chuyến": (await rider(trips=4, last_days=1))[0],
        "năm chuyến": (await rider(trips=5, last_days=1))[0],
        "ngủ": (await rider(trips=6, last_days=SLEEP_DAYS + 5))[0],
        "ngủ lâu": (await rider(trips=6, last_days=2 * SLEEP_DAYS + 5))[0],
    }
    names = {user_id: name for name, user_id in made.items()}
    await change(made["cũ"], inspection_due=date.today() + timedelta(days=10))
    await change(made["mới"], inspection_due=date.today() + timedelta(days=60))
    empty = {"mới", "hôm qua", "cũ"}
    for audience, auto, want in (
        ("all", False, set(made)),
        ("never", False, empty),
        ("never", True, {"mới"}),
        ("sleeping", False, {"ngủ", "ngủ lâu"}),
        ("sleeping", True, {"ngủ"}),
        ("frequent", False, {"năm chuyến"}),
        ("inspection", False, {"cũ"}),
        ("debut", True, {"một chuyến"}),
    ):
        async with SessionFactory() as db:
            found = await db.scalars(
                select(User.id)
                .outerjoin(done_trips, done_trips.c.rider_id == User.id)
                .where(*campaigns._group(audience, auto), User.id.in_(names))
            )
            got_names = {names[user_id] for user_id in found}
        check(
            f"Nhóm {audience}{' tự động' if auto else ''} đúng người", got_names == want, got_names
        )


async def mail_stages() -> None:
    fault: tuple[str, Exception] = ("", OSError())

    class Server:
        def __init__(self, *_: object, **__: object) -> None:
            self.step("connect")

        def __enter__(self) -> "Server":
            return self

        def __exit__(self, *_: object) -> None:
            pass

        def step(self, name: str) -> None:
            if fault[0] == name:
                raise fault[1]

        def starttls(self, **_: object) -> None:
            self.step("starttls")

        def login(self, *_: object) -> None:
            self.step("login")

        def send_message(self, _: object) -> None:
            self.step("send")

    real, smtplib.SMTP = smtplib.SMTP, Server  # type: ignore[misc, assignment]
    cut = smtplib.SMTPServerDisconnected("đứt")
    for name, stage, exc, want in (
        ("Nối máy thư quá giờ: chắc chắn chưa đi", "connect", TimeoutError(), (True, False)),
        ("Máy thư cúp ngay lúc nối: chắc chắn chưa đi", "connect", cut, (True, False)),
        (
            "Máy thư không mã hoá: chắc chắn chưa đi",
            "starttls",
            smtplib.SMTPNotSupportedError("không"),
            (True, False),
        ),
        ("Đứt lúc đăng nhập: chắc chắn chưa đi", "login", cut, (True, False)),
        (
            "Không cho người gửi này: chắc chắn chưa đi",
            "send",
            smtplib.SMTPSenderRefused(550, b"5.7.1 no", "a"),
            (True, False),
        ),
        ("Đứt lúc đang gửi: không rõ", "send", cut, (False, False)),
        (
            "Địa chỉ không có thật: lỗi của riêng địa chỉ",
            "send",
            smtplib.SMTPRecipientsRefused({"a": (550, b"5.1.1 no such user")}),
            (False, True),
        ),
        (
            "Từ chối địa chỉ gửi của GoAn: lỗi của cả máy thư",
            "send",
            smtplib.SMTPRecipientsRefused({"a": (550, b"5.1.8 Sender address rejected")}),
            (False, False),
        ),
        (
            "Chặn theo IP có số giống mã địa chỉ sai: lỗi của cả máy thư",
            "send",
            smtplib.SMTPRecipientsRefused({"a": (550, b"5.7.1 client 5.1.1.4 rejected")}),
            (False, False),
        ),
        (
            "Hết hạn thư trong ngày: lỗi của cả máy thư",
            "send",
            smtplib.SMTPRecipientsRefused({"a": (550, b"5.4.5 daily limit")}),
            (False, False),
        ),
    ):
        fault = (stage, exc)
        try:
            await real_note("a@goan.test", "Thử", "Nội dung")
            shown: object = "không báo lỗi"
        except mailer.EmailError as err:
            shown = (err.unsent, err.bad_address)
        check(name, shown == want, shown)
    smtplib.SMTP = real  # type: ignore[misc]


def chores() -> None:
    beat = {job["task"] for job in celery_app.conf.beat_schedule.values()}
    real, tasks._run = tasks._run, lambda work: work  # type: ignore[assignment]
    ran = (tasks.publish_posts(), tasks.send_offers())
    tasks._run = real
    check(
        "Việc nền đăng bài và gửi khách có trong lịch và gọi đúng hàm",
        {"app.workers.tasks.publish_posts", "app.workers.tasks.send_offers"} <= beat
        and ran == (posts.publish_due, campaigns.send_due),
        ran,
    )
    check(
        "Nhật ký che mã trong link thư",
        all("abc" not in hide_path(f"GET /t/{p}/abc") for p in ("m", "ngung")),
    )


async def headers() -> None:
    out: list[EmailMessage] = []

    async def deliver(msg: EmailMessage) -> None:
        out.append(msg)

    real, mailer._deliver = mailer._deliver, deliver
    await real_note("a@goan.test", "[QC] Thử", "Nội dung", unsubscribe="https://goan.test/x")
    mailer._deliver = real
    check(
        "Thư có nút ngừng nhận của Gmail",
        out[0]["List-Unsubscribe"] == "<https://goan.test/x>"
        and out[0]["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click",
    )


def worker_logs() -> None:
    names = ("httpx", "httpcore")
    for name in names:
        logging.getLogger(name).setLevel(logging.NOTSET)
    root = logging.getLogger()
    before = root.handlers, root.level
    setup_logging.send(None)
    quiet = all(not logging.getLogger(n).isEnabledFor(logging.INFO) for n in names)
    hides = any(isinstance(f, RedactUrlFilter) for h in root.handlers for f in h.filters)
    root.handlers, root.level = before
    check("Nhật ký việc nền không ghi địa chỉ gọi ra ngoài", quiet and hides, (quiet, hides))


async def address(user_id: uuid.UUID) -> str | None:
    async with SessionFactory() as db:
        return await db.scalar(select(User.login_email).where(User.id == user_id))


async def banners(sales: httpx.Client, books: httpx.Client) -> None:
    _, me = await rider()
    had = sales.get("/marketing/banners").json()
    check("Có banner mẫu", len(had["items"]) == 4 and had["limit"] == 5, had)
    shown = [b["title"] for b in me.get("/offers/banners").json()]
    check("App khách thấy đúng thứ tự", shown == [b["title"] for b in had["items"]], shown)
    new = {"title": "Banner thử", "theme": "sea", "art": "car", "screen": "search", "position": 9}
    check("Kế toán không thêm được", books.post("/marketing/banners", json=new).status_code == 403)
    strange = sales.post("/marketing/banners", json=new | {"screen": "https://a.vn"})
    check("Không mở link ngoài", strange.status_code == 422, strange.text)
    for link in ("http://a.vn", "javascript:alert(1)", "https://", "https://u@a.vn", "goan://x"):
        bad = sales.post("/marketing/banners", json=new | {"button": "Xem", "link": link})
        check(f"Nút từ chối link {link}", bad.status_code == 422, bad.text)
    mute = sales.post("/marketing/banners", json=new | {"link": "https://a.vn/x"})
    check("Có link mà thiếu chữ trên nút thì từ chối", mute.status_code == 422, mute.text)
    lost = sales.post("/marketing/banners", json=new | {"photo": "0" * 32 + ".jpg"})
    check("Ảnh không có thì từ chối", 400 <= lost.status_code < 500, lost.text)
    made = sales.post("/marketing/banners", json=new)
    check("Thêm banner thứ năm", made.status_code == 201, made.text)
    path = f"/marketing/banners/{made.json()['id']}"
    check("Banner thứ sáu bị chặn", sales.post("/marketing/banners", json=new).status_code == 409)
    check("App thấy năm banner", len(me.get("/offers/banners").json()) == 5)
    linked = new | {"button": "Xem bài viết", "link": "https://www.facebook.com/goan?a=1"}
    sales.put(path, json=linked)
    last = me.get("/offers/banners").json()[-1]
    check(
        "App nhận link và chữ của nút", all(last[k] == linked[k] for k in ("button", "link")), last
    )
    sales.put(path, json=linked | {"show_button": False})
    last = me.get("/offers/banners").json()[-1]
    check("Tắt nút thì app biết để không vẽ nút", last["show_button"] is False, last)
    sales.put(path, json=new | {"active": False})
    check("Ẩn thì app không thấy", len(me.get("/offers/banners").json()) == 4)
    check("Xoá banner", sales.delete(path).status_code == 204)
    check("Xoá lần nữa là không có", sales.delete(path).status_code == 404)


async def doors(sales: httpx.Client, boss: httpx.Client, books: httpx.Client) -> None:
    paths = ("report?period=2026-12", "links", "templates", "channels", "campaigns")
    check(
        "Kế toán không vào Marketing",
        all(books.get(f"/marketing/{p}").status_code == 403 for p in paths),
    )
    check(
        "Kinh doanh, Boss xem được",
        all(c.get(f"/marketing/{p}").status_code == 200 for p in paths for c in (sales, boss)),
    )
    bad = sales.put("/marketing/channels/tiktok", json={"url": "javascript:alert(1)"})
    check("Link trang phải là https", bad.status_code == 400, bad.text)
    keep = {c["key"]: c for c in sales.get("/marketing/channels").json()}
    sales.put("/marketing/channels/tiktok", json={"url": "https://www.tiktok.com/@goan"})
    sales.put(
        "/marketing/channels/google",
        json={"url": "https://maps.app.goo.gl/abc", "review_url": "https://g.page/r/abc/review"},
    )
    shown = {x["key"]: x["url"] for x in httpx.get(f"{BASE}/api/v1/public/site/links").json()}
    check("Link trang hiện ở website", shown.get("tiktok") == "https://www.tiktok.com/@goan", shown)
    _, me = await rider()
    check(
        "App nhận link đánh giá Google",
        me.get("/offers").json()["review_url"] == "https://g.page/r/abc/review",
    )
    for key in ("tiktok", "google"):
        sales.put(
            f"/marketing/channels/{key}", json={k: keep[key][k] for k in ("url", "review_url")}
        )
    home = httpx.get(f"{BASE}/gioi-thieu").text
    data = [json.loads(x) for x in re.findall(r'ld\+json">(.*?)</script>', home)]
    check(
        "Trang chủ có dữ liệu doanh nghiệp và hỏi đáp",
        {x["@type"] for x in data} == {"LocalBusiness", "FAQPage"},
    )
    check(
        "Trang hỗ trợ chỉ có một khối hỏi đáp",
        httpx.get(f"{BASE}/ho-tro").text.count('"FAQPage"') == 1,
    )
    check(
        "Nút tải trên website đi qua chỗ đếm", 'href="/t/a/rider"' in home and "/t/a/driver" in home
    )


async def send_note(to: str, subject: str, body: str, *, unsubscribe: str = "") -> None:
    if on_mail:
        await on_mail.pop(0)()
    async with SessionFactory() as db:
        send_id = uuid.UUID(unsubscribe.rsplit("/", 1)[-1])
        claims.append(await db.get(MarketingSend, send_id) is not None)
    mails.append((to, subject, body, unsubscribe))


async def main() -> int:
    if settings.ENV != "dev":
        print("Bài này tạo dữ liệu giả, chỉ chạy với ENV=dev")
        return 2
    print("Bài này dừng mọi chiến dịch và tắt nhận ưu đãi của mọi khách trong DB đang dùng")
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeFacebook)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    settings.FACEBOOK_GRAPH_URL = f"http://127.0.0.1:{server.server_port}/v27.0"
    mailer.configured = lambda: True  # type: ignore[assignment]
    mailer.send_note = send_note  # type: ignore[assignment]
    started = time.monotonic()
    await clean()
    worker_logs()
    chores()
    await headers()
    await mail_stages()
    sales, boss, books = [await staff(r) for r in ("sales", "super_admin", "accountant")]
    await doors(sales, boss, books)
    await banners(sales, books)
    await measuring(sales, books)
    await posting(sales)
    await sending(sales, boss)
    await clean()
    async with SessionFactory() as db:
        await db.execute(delete(Trip).where(Trip.id.in_(trips_made)))
        await db.commit()
        row = await db.get(MarketingChannel, "facebook")
        if row is not None:
            await db.delete(row)
            await db.commit()
    await engine.dispose()
    print(f"\n{sum(results)}/{len(results)} đạt, {time.monotonic() - started:.0f} giây")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
