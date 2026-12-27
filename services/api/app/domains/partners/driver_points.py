"""Mã QR tài xế tự tạo để đưa cho quán, gara.

Tài xế quen quán nào thì tạo mã cho quán đó, in ra dán ở bàn hoặc quầy. Khách quét là điểm đón (quán)
hoặc nơi làm việc (gara) đã điền sẵn. Không tốn tiền quảng cáo và không đổi cách chia cước: phần thưởng
cho tài xế là được mời TRƯỚC người khác `MATCHING_OFFER_TTL_SECONDS` giây khi đang rảnh ở gần đó
(`matching/service.py`).
"""

import logging
import secrets
import uuid
from decimal import Decimal
from html import escape
from urllib.parse import quote

from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import (
    SETTLED_TRIP_STATUSES,
    DriverApprovalStatus,
    PartnerType,
    UserStatus,
)
from app.core.exceptions import ConflictError, NotFoundError, PermissionDeniedError
from app.core.logging import log_event
from app.core.money import vnd
from app.database import get_db
from app.deps import get_driver_profile
from app.domains.fraud import private_deals
from app.domains.partners.models import Partner
from app.domains.payments import service as payments_service
from app.domains.payments.banks import qr_svg
from app.domains.trips.models import Trip
from app.domains.users.models import DriverProfile, User

logger = logging.getLogger("goan.partners")

router = APIRouter(prefix="/drivers/me/qr-points", tags=["partners"])
# Nằm dưới /t/ vì Caddy đã chuyển tiếp /t/* về backend; đường khác sẽ rơi vào trang Console.
page_router = APIRouter(tags=["public"])


class QrPointIn(BaseModel):
    type: str = Field(pattern="^(restaurant|garage)$")
    name: str = Field(min_length=2, max_length=80)
    address: str = Field(min_length=3, max_length=255)
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class QrPointOut(BaseModel):
    id: uuid.UUID
    type: PartnerType
    name: str
    address: str | None
    url: str  # nội dung của mã QR
    print_url: str  # tờ in sẵn mã, mở bằng trình duyệt
    scans: int
    trips: int
    bonus_percent: Decimal = Decimal("0")  # thưởng trên cước mỗi chuyến qua mã; 0 = không có


def point_url(token: str) -> str:
    return f"{settings.PUBLIC_BASE_URL.rstrip('/')}/t/q/{token}"


def _out(p: Partner, trips: int = 0) -> QrPointOut:
    url = point_url(p.qr_code_token or "")
    return QrPointOut(
        id=p.id,
        type=p.type,
        name=p.name,
        address=p.address,
        url=url,
        print_url=f"{url}/in",
        scans=p.scan_count,
        trips=trips,
        bonus_percent=settings.DRIVER_POINT_BONUS_RATE * 100,
    )


async def pay_owner_bonus(db: AsyncSession, trip: Trip, *, partner_commission: Decimal) -> Decimal:
    """Thưởng người đưa mã cho chuyến vừa xong, dù chính họ hay người khác chạy.

    Có khoản này thì đưa quán vào GoAn lời hơn giữ quán làm riêng: lúc bận vẫn có phần. Không trả
    quá số GoAn thực giữ sau khi trừ giảm giá và hoa hồng quán, nên không chuyến nào lỗ vì thưởng.
    """
    rate = settings.DRIVER_POINT_BONUS_RATE
    if rate <= 0 or trip.restaurant_partner_id is None or trip.final_fare is None:
        return Decimal("0")
    point = await db.get(Partner, trip.restaurant_partner_id)
    owner_id = point.created_by_driver_id if point is not None else None
    if owner_id is None or (trip.distance_km or 0) < settings.INCENTIVE_MIN_TRIP_KM:
        return Decimal("0")
    owner = await db.get(User, owner_id)
    if owner is None or owner.status is not UserStatus.ACTIVE:
        return Decimal("0")
    if await private_deals.is_sidelined(db, owner_id):
        return Decimal("0")
    kept = (trip.platform_commission or Decimal("0")) - trip.discount_amount - partner_commission
    amount = min(vnd(trip.final_fare * rate), vnd(kept))
    if amount <= 0:
        return Decimal("0")
    await payments_service.credit_driver_incentive(db, owner_id, amount, trip_id=trip.id)
    log_event(logger, "qr_point_bonus", driver_id=str(owner_id), amount=str(amount))
    return amount


@router.get("", response_model=list[QrPointOut])
async def my_qr_points(
    profile: DriverProfile = Depends(get_driver_profile), db: AsyncSession = Depends(get_db)
) -> list[QrPointOut]:
    stmt = (
        select(Partner)
        .where(Partner.created_by_driver_id == profile.user_id, Partner.active.is_(True))
        .order_by(Partner.created_at.desc())
    )
    points = list((await db.execute(stmt)).scalars().all())
    if not points:
        return []
    done = await db.execute(
        select(Trip.restaurant_partner_id, func.count())
        .where(
            Trip.restaurant_partner_id.in_([p.id for p in points]),
            Trip.status.in_(SETTLED_TRIP_STATUSES),
        )
        .group_by(Trip.restaurant_partner_id)
    )
    counts: dict = {row[0]: row[1] for row in done}
    return [_out(p, counts.get(p.id, 0)) for p in points]


@router.post("", response_model=QrPointOut, status_code=201)
async def create_qr_point(
    payload: QrPointIn,
    profile: DriverProfile = Depends(get_driver_profile),
    db: AsyncSession = Depends(get_db),
) -> QrPointOut:
    if (
        settings.DRIVER_APPROVAL_REQUIRED
        and profile.approval_status is not DriverApprovalStatus.APPROVED
    ):
        # Tên và địa chỉ này hiện trên trang mang tên GoAn: chỉ người đã qua xét duyệt được tạo.
        raise PermissionDeniedError("Hồ sơ được duyệt xong là bạn tạo được mã QR cho quán, gara")
    count = await db.scalar(
        select(func.count())
        .select_from(Partner)
        .where(Partner.created_by_driver_id == profile.user_id, Partner.active.is_(True))
    )
    if (count or 0) >= settings.DRIVER_QR_POINTS_MAX:
        raise ConflictError(
            f"Mỗi tài xế tạo tối đa {settings.DRIVER_QR_POINTS_MAX} mã. Xoá mã không dùng nữa trước."
        )
    point = Partner(
        type=PartnerType(payload.type),
        name=payload.name.strip(),
        address=payload.address.strip(),
        lat=payload.lat,
        lng=payload.lng,
        qr_code_token=secrets.token_hex(6),
        created_by_driver_id=profile.user_id,
    )
    db.add(point)
    await db.commit()
    await db.refresh(point)
    log_event(logger, "driver_qr_point_created", driver_id=str(profile.user_id), id=str(point.id))
    return _out(point)


@router.delete("/{point_id}", status_code=204)
async def delete_qr_point(
    point_id: uuid.UUID,
    profile: DriverProfile = Depends(get_driver_profile),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Ngừng mã, không xoá dòng: các chuyến đã đặt qua mã vẫn trỏ tới nó."""
    point = await db.get(Partner, point_id)
    if point is None or point.created_by_driver_id != profile.user_id:
        raise NotFoundError("Không tìm thấy mã QR này")
    point.active = False
    await db.commit()


async def count_scan(db: AsyncSession, partner_id: uuid.UUID) -> None:
    await db.execute(
        update(Partner)
        .where(Partner.id == partner_id)
        .values(scan_count=Partner.scan_count + 1)
        .execution_options(synchronize_session=False)
    )
    await db.commit()


async def _find(db: AsyncSession, token: str) -> Partner | None:
    stmt = select(Partner).where(Partner.qr_code_token == token, Partner.active.is_(True))
    return (await db.execute(stmt)).scalar_one_or_none()


_HEADERS = {
    "Cache-Control": "no-store",
    "X-Robots-Tag": "noindex",
    # Trang chỉ có chữ và hình tĩnh; tên quán do tài xế gõ nên chặn hẳn script cho chắc.
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:",
}


@page_router.get("/t/q/{token}", response_class=HTMLResponse, include_in_schema=False)
async def point_page(token: str, db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """Trang mở ra khi quét bằng camera của máy: có app thì vào thẳng, chưa có thì tải."""
    p = await _find(db, token)
    garage = p is not None and p.type is PartnerType.GARAGE
    if p is not None:
        await count_scan(db, p.id)
    title = "Đưa xe tới đây, khỏi phải tự đi" if garage else "Uống rồi thì để GoAn lái xe bạn về"
    body = (
        "Tài xế GoAn tới lấy xe, đưa đi làm xong rồi trả tận nhà. Bạn thấy giá trọn gói trước khi đặt."
        if garage
        else "Tài xế đã xác minh tới tận bàn, lái chính xe của bạn đưa bạn về nhà. Bạn thấy giá trước khi đặt."
    )
    place = (
        f'<p class="place"><b>{escape(p.name)}</b><span>{escape(p.address or "")}</span></p>'
        if p
        else '<p class="place"><span>Mã này đã ngừng dùng. Bạn vẫn đặt được tài xế trong app GoAn.</span></p>'
    )
    link = f"goan://partner/{quote(token, safe='')}" if p else "goan://"
    html = (
        _PAGE.replace("__TITLE__", title)
        .replace("__BODY__", body)
        .replace("__LINK__", escape(link, quote=True))
        .replace("__APK__", escape(settings.APP_RIDER_ANDROID_URL, quote=True))
        .replace("__PLACE__", place)
    )
    return HTMLResponse(html, headers=_HEADERS)


@page_router.get("/t/q/{token}/in", response_class=HTMLResponse, include_in_schema=False)
async def point_poster(token: str, db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """Tờ A6 để in và dán. Không đếm lượt quét: đây là lúc in, không phải khách quét."""
    p = await _find(db, token)
    if p is None:
        raise NotFoundError("Mã QR này đã ngừng dùng")
    garage = p.type is PartnerType.GARAGE
    html = (
        _POSTER.replace("__TITLE__", "Bận không đi được?" if garage else "Uống rồi đừng lái")
        .replace(
            "__BODY__",
            "Tài xế GoAn tới lấy xe, đưa tới đây rồi trả tận nhà."
            if garage
            else "Tài xế GoAn tới tận bàn, lái xe của bạn đưa bạn về.",
        )
        .replace("__QR__", qr_svg(point_url(token)))
        .replace("__NAME__", escape(p.name))
    )
    return HTMLResponse(html, headers=_HEADERS)


_PAGE = """<!doctype html>
<html lang="vi"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex"><title>GoAn, lái hộ</title>
<style>
:root{color-scheme:light}
*{box-sizing:border-box}
body{margin:0;min-height:100vh;background:#0D4F4F;color:#fff;font:17px/1.5 -apple-system,"Segoe UI",Roboto,sans-serif;display:flex;flex-direction:column;justify-content:space-between}
main{padding:40px 24px 28px;max-width:520px;width:100%;margin:0 auto}
.brand{font-weight:800;font-size:22px;letter-spacing:-.02em}
.brand i{display:inline-block;width:28px;height:4px;border-radius:2px;background:#F97316;margin-left:8px;vertical-align:middle}
h1{font-size:34px;line-height:1.15;letter-spacing:-.02em;margin:44px 0 14px;text-wrap:balance}
p{margin:0;color:#D5E6E4}
.place{margin-top:28px;padding-left:16px;border-left:4px solid #F97316}
.place b,.place span{display:block}
.place b{color:#fff;font-size:19px}
.act{background:#fff;color:#14302F;border-radius:26px 26px 0 0;padding:24px 24px 34px}
.act div{max-width:472px;margin:0 auto}
a{display:block;text-align:center;text-decoration:none;font-weight:700;border-radius:16px;padding:16px}
a:focus-visible{outline:3px solid #F97316;outline-offset:3px}
.go{background:#0D4F4F;color:#fff}
.get{margin-top:10px;border:2px solid #0D4F4F;color:#0D4F4F}
small{display:block;margin-top:14px;color:#4C6664;font-size:14px;text-align:center}
</style></head><body>
<main><div class="brand">GoAn<i></i></div><h1>__TITLE__</h1><p>__BODY__</p>__PLACE__</main>
<section class="act"><div>
<a class="go" href="__LINK__">Mở app GoAn</a>
<a class="get" href="__APK__">Tải app cho Android</a>
<small>Đặt trong app thì giá chốt trước và GoAn có hồ sơ chuyến để giải quyết khi cần. Đặt riêng bên ngoài thì không.</small>
<small>Chưa có app thì tải xong hãy quét lại mã này. Bản iPhone đang được chuẩn bị.</small>
</div></section>
</body></html>"""

_POSTER = """<!doctype html>
<html lang="vi"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex"><title>Tờ mã QR GoAn</title>
<style>
@page{size:A6;margin:0}
*{box-sizing:border-box;-webkit-print-color-adjust:exact;print-color-adjust:exact}
body{margin:0;background:#E7ECEB;font-family:-apple-system,"Segoe UI",Roboto,sans-serif}
.sheet{width:105mm;height:148mm;margin:0 auto;background:#0D4F4F;color:#fff;padding:8mm;display:flex;flex-direction:column;align-items:center;text-align:center;overflow:hidden}
h1{font-size:25pt;line-height:1.1;letter-spacing:-.02em;margin:0}
p{margin:2.5mm 0 0;font-size:11.5pt;line-height:1.35;color:#D5E6E4}
.qr{background:#fff;border-radius:5mm;padding:3mm;margin:5mm 0 4mm;width:66mm;height:66mm}
.qr svg{display:block;width:100%;height:100%}
.how{font-size:11.5pt;font-weight:700}
.foot{margin-top:auto;width:100%;display:flex;justify-content:space-between;align-items:baseline;gap:4mm;border-top:1mm solid #F97316;padding-top:3mm}
.foot b{font-size:14pt}
.foot span{font-size:9.5pt;color:#D5E6E4;text-align:right;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.hint{text-align:center;color:#4C6664;padding:14px 20px;font-size:15px}
@media print{body{background:none}.hint{display:none}.sheet{margin:0}}
</style></head><body>
<div class="hint">Mở trình đơn của trình duyệt rồi chọn In. Khổ giấy A6, bật in nền.</div>
<div class="sheet"><h1>__TITLE__</h1><p>__BODY__</p><div class="qr">__QR__</div>
<div class="how">Mở camera điện thoại, quét mã để đặt</div>
<div class="foot"><b>GoAn</b><span>__NAME__</span></div></div>
</body></html>"""
