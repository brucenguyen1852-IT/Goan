"""Cổng cho quán, gara: một link riêng, mở là thấy số liệu. Không tài khoản, không mật khẩu.

Chủ quán cần đúng ba điều: khách có quét không, có chuyến không, GoAn còn nợ hoa hồng bao nhiêu. Bắt họ
nhớ thêm một mật khẩu thì không ai mở. Đổi lại, link là chìa khoá: chỉ lưu bản băm, cấp lại là link cũ
chết, và trang không có thông tin nào của khách hay tài xế.
"""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from html import escape

from fastapi import APIRouter, Depends, Form
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import SETTLED_TRIP_STATUSES, PartnerType
from app.core.timeutil import ensure_utc
from app.database import get_db
from app.domains.fraud import private_deals
from app.domains.partners.driver_points import point_url
from app.domains.partners.models import Partner, PartnerCommission
from app.domains.site.layout import page
from app.domains.trips.models import Trip

page_router = APIRouter(tags=["public"])
VN = timedelta(hours=7)
MONTHS = 6


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


async def issue_link(db: AsyncSession, partner: Partner) -> str:
    key = secrets.token_urlsafe(24)
    partner.portal_key_hash = _hash(key)
    await db.commit()
    return f"{settings.PUBLIC_BASE_URL.rstrip('/')}/t/doi-tac/{key}"


def _vnd(amount: Decimal) -> str:
    return f"{int(amount):,}".replace(",", ".") + "đ"


def _months(now: datetime) -> list[tuple[int, int]]:
    """Các tháng gần nhất theo giờ Việt Nam, mới nhất trước."""
    local = now + VN
    index = local.year * 12 + local.month - 1
    return [((index - i) // 12, (index - i) % 12 + 1) for i in range(MONTHS)]


async def _find(db: AsyncSession, key: str) -> Partner | None:
    return await db.scalar(select(Partner).where(Partner.portal_key_hash == _hash(key)))


def _dead_link() -> HTMLResponse:
    return page(
        "Link đã hết hiệu lực",
        "<h1>Link này không còn dùng được</h1><p>GoAn có thể đã cấp cho bạn một link mới hơn. "
        "Nhắn người đưa mã QR cho bạn, hoặc nhân viên GoAn, để xin lại.</p>",
        status=404,
        private=True,
    )


@page_router.post("/t/doi-tac/{key}/bao", response_class=HTMLResponse, include_in_schema=False)
async def venue_report(
    key: str, note: str = Form(default="", max_length=1000), db: AsyncSession = Depends(get_db)
) -> HTMLResponse:
    """Quán báo tài xế rủ làm riêng. Người đưa mã không biết ai đã báo cho tới khi có người xem."""
    partner = await _find(db, key)
    if partner is None:
        return _dead_link()
    back = f"<p><a class='button' href='/t/doi-tac/{escape(key, quote=True)}'>Về trang của quán</a></p>"
    if len(note.strip()) < 5 or not await private_deals.report_by_venue(db, partner, note):
        return page(
            "Chưa gửi được",
            f"<h1>Chưa gửi được</h1><p>Viết vài chữ về chuyện đã xảy ra rồi gửi lại.</p>{back}",
            status=400,
            private=True,
        )
    return page(
        "Đã gửi cho GoAn",
        "<h1>GoAn đã nhận</h1><p>Nhân viên GoAn sẽ xem và liên hệ nếu cần hỏi thêm. Mã QR và hoa hồng "
        f"của bạn không thay đổi.</p>{back}",
        private=True,
    )


@page_router.get("/t/doi-tac/{key}", response_class=HTMLResponse, include_in_schema=False)
async def partner_portal(key: str, db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    partner = await _find(db, key)
    if partner is None:
        return _dead_link()

    rows = (
        await db.execute(
            select(Trip.completed_at, PartnerCommission.amount, PartnerCommission.paid_at)
            .outerjoin(PartnerCommission, PartnerCommission.trip_id == Trip.id)
            .where(
                Trip.restaurant_partner_id == partner.id,
                Trip.status.in_(SETTLED_TRIP_STATUSES),
            )
        )
    ).all()
    months = _months(datetime.now(timezone.utc))
    trips = dict.fromkeys(months, 0)
    earned = dict.fromkeys(months, Decimal("0"))
    unpaid = paid = Decimal("0")
    for completed_at, amount, paid_at in rows:
        if amount is not None:
            if paid_at is None:
                unpaid += amount
            else:
                paid += amount
        if completed_at is None:
            continue
        local = ensure_utc(completed_at) + VN
        month = (local.year, local.month)
        if month in trips:
            trips[month] += 1
            earned[month] += amount or Decimal("0")

    garage = partner.type is PartnerType.GARAGE
    pays = partner.commission_rate > 0 or bool(unpaid or paid)
    top = max(trips.values()) or 1
    bars = "".join(
        f"<tr><th scope='row'>Tháng {m}/{y}</th>"
        f"<td class='bar'><i style='width:{round(trips[(y, m)] / top * 100)}%'></i></td>"
        f"<td>{trips[(y, m)]} chuyến</td>"
        + (f"<td>{_vnd(earned[(y, m)])}</td>" if pays else "")
        + "</tr>"
        for y, m in months
    )
    money = (
        f"<dl class='money'><div><dt>GoAn còn phải trả bạn</dt><dd>{_vnd(unpaid)}</dd></div>"
        f"<div><dt>Đã trả</dt><dd>{_vnd(paid)}</dd></div>"
        f"<div><dt>Mức hoa hồng</dt><dd>{partner.commission_rate.normalize():f}%</dd></div></dl>"
        if pays
        else ""
    )
    if not partner.active:
        action = (
            "<p class='note'>Mã QR của bạn đang ngừng. Khách quét sẽ thấy báo mã đã ngừng dùng.</p>"
        )
    else:
        action = (
            f"<p><a class='button' href='{escape(point_url(partner.qr_code_token or ''))}/in'>"
            "Mở tờ mã QR để in</a></p>"
            "<p class='quiet'>"
            + (
                "Dán ở quầy nhận xe. Khách quét là tài xế GoAn tới lấy xe đưa đến gara của bạn."
                if garage
                else "Dán ở bàn hoặc quầy thanh toán. Khách quét là điểm đón đã điền sẵn tên quán."
            )
            + "</p>"
        )
    lost = "không được tính hoa hồng và " if partner.commission_rate > 0 else ""
    report = (
        "<h2>Tài xế rủ làm riêng?</h2>"
        f"<p>Chuyến gọi ngoài app {lost}không có hồ sơ khi xe của khách gặp chuyện. Kể cho GoAn, "
        "tài xế không được báo là ai đã nói.</p>"
        f"<form method='post' action='/t/doi-tac/{escape(key, quote=True)}/bao'>"
        "<label>Chuyện đã xảy ra<textarea name='note' required minlength='5' maxlength='300'></textarea></label>"
        "<button>Gửi cho GoAn</button></form>"
        if partner.created_by_driver_id is not None
        else ""
    )
    body = (
        f"<h1>{escape(partner.name)}</h1><p class='quiet'>{escape(partner.address or '')}</p>"
        f"<p class='count'><b>{len(rows)}</b> chuyến đã chạy xong qua mã của bạn, "
        f"từ <b>{partner.scan_count}</b> lượt quét.</p>{money}{action}"
        f"<h2>Sáu tháng gần đây</h2><table>{bars}</table>"
        f"{report}<p class='quiet'>Ai có link này đều xem được trang. Lỡ gửi nhầm thì xin GoAn cấp link mới, "
        "link cũ sẽ hết hiệu lực ngay.</p>"
    )
    return page(f"{partner.name} trên GoAn", body, private=True, form=bool(report))
