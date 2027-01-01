import asyncio
import uuid
from html import escape
from urllib.parse import quote
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Path, Query, status
from fastapi.responses import HTMLResponse
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core import alerts
from app.core.exceptions import NotFoundError, RateLimitedError
from app.core.pii import mask_phone
from app.database import get_db
from app.deps import get_current_rider, require_permission
from app.domains.company.ledger import dong, local_date, today
from app.domains.company.models import CompanyLead
from app.domains.company.schemas import NO_NUL
from app.domains.iam.models import StaffUser
from app.domains.loyalty import service as loyalty
from app.domains.loyalty.models import RiderOrder
from app.domains.notifications import service as notifications
from app.domains.parties import page, service
from app.domains.parties.models import Party
from app.domains.parties.schemas import (
    OpsPartyEdit,
    OpsPartyIn,
    OpsPartyList,
    OpsPartyOut,
    PartyDetail,
    PartyIn,
    PartyInvite,
    PartyMoneyIn,
    PartyOffer,
    PartyOut,
    PartyRequestIn,
    PartyRide,
    PartyTransfer,
)
from app.domains.parties.service import View
from app.domains.payments.banks import qr_png_data_uri, qr_svg
from app.domains.payments.vietqr import vietqr_url
from app.domains.users.models import User
from app.redis_client import get_redis

router = APIRouter(prefix="/parties", tags=["parties"])
ops_router = APIRouter(prefix="/ops/parties", tags=["ops-parties"])
page_router = APIRouter(tags=["public"])

READ = "partner:partner:read"
WRITE = "pricing:promo:write"
MONEY = "finance:payout:create"
Token = Path(max_length=32)


def party_url(token: str) -> str:
    return f"{settings.PUBLIC_BASE_URL.rstrip('/')}/t/b/{token}"


def _fields(v: View) -> dict:
    p, promo, state = v.party, v.promo, v.state
    starts, ends = service.window(p.event_at)
    live = promo is not None and state != "void"
    note = f"GOAN {v.order.code}"
    bank = state == "waiting" and settings.BANK_BIN and settings.BANK_ACCOUNT_NO
    return {
        "id": p.id,
        "state": state,
        "event_name": p.event_name,
        "event_at": p.event_at,
        "guests": p.guests,
        "cap": p.cap,
        "budget": v.budget,
        "used": v.used,
        "held": v.held,
        "left": v.budget - v.used - v.held if v.paid else service.ZERO,
        "trips": v.trips,
        "starts_at": starts,
        "ends_at": ends,
        "code": promo.code if promo is not None and live else None,
        "link": party_url(p.token) if live else None,
        "poster": f"{party_url(p.token)}/in" if live else None,
        "transfer": PartyTransfer(
            transfer_note=note,
            bank_bin=settings.BANK_BIN,
            account_no=settings.BANK_ACCOUNT_NO,
            account_name=settings.BANK_ACCOUNT_NAME,
            qr_image_url=vietqr_url(v.order.amount, note),
        )
        if bank
        else None,
        "created_at": p.created_at,
    }


async def _detail(db: AsyncSession, v: View) -> PartyDetail:
    rides = [PartyRide(at=at, amount=amount) for at, amount in await service.rides(db, v.promo)]
    fields = _fields(v)
    qr = qr_png_data_uri(fields["link"]) if fields["link"] else None
    return PartyDetail(**fields, qr=qr, rides=rides)


@router.get("/offer", response_model=PartyOffer)
async def party_offer(_: User = Depends(get_current_rider)) -> PartyOffer:
    """Các mức của gói tiệc. `open` sai thì app gửi yêu cầu để GoAn gọi lại thay vì tạo đơn."""
    return PartyOffer(
        open=loyalty.store_open(),
        caps=list(settings.PARTY_CAPS),
        budget_min=settings.PARTY_BUDGET_MIN,
        budget_max=settings.PARTY_BUDGET_MAX,
        guests_max=settings.PARTY_GUESTS_MAX,
        trips_per_guest=settings.PARTY_TRIPS_PER_GUEST,
        valid_days=settings.PARTY_VALID_DAYS,
        hours_before=settings.PARTY_OPEN_HOURS_BEFORE,
    )


@router.post("", response_model=PartyDetail, status_code=status.HTTP_201_CREATED)
async def create_party(
    payload: PartyIn, rider: User = Depends(get_current_rider), db: AsyncSession = Depends(get_db)
) -> PartyDetail:
    """Tạo gói tiệc và đơn chuyển khoản. Mã cho khách chỉ có khi ngân hàng báo tiền đã về."""
    party_id = await service.create(db, payload, user=rider)
    return await _detail(db, await service.view(db, Party.id == party_id))


@router.post("/request", status_code=status.HTTP_202_ACCEPTED)
async def request_party(
    payload: PartyRequestIn,
    rider: User = Depends(get_current_rider),
    redis: Redis = Depends(get_redis),
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:
    """Chưa bán trên app thì khách để lại thông tin; lưu vào Đang chào mời và báo qua email."""
    service.check(payload)
    key = f"party:request:{rider.id}"
    count = await redis.incr(key)
    if count == 1:
        await redis.expire(key, 3600)
    if count > settings.PARTY_REQUESTS_PER_HOUR:
        raise RateLimitedError("Bạn đã gửi nhiều lần liên tiếp. Thử lại sau một giờ nhé")
    wish = [
        f"Gói tiệc: {payload.event_name}, ngày {local_date(payload.event_at):%d/%m/%Y}",
        f"Số khách: {payload.guests or 'chưa rõ'}",
        f"Ngân sách {dong(payload.budget)}, mỗi chuyến tới {dong(payload.cap)}",
    ]
    db.add(
        CompanyLead(
            kind="company" if payload.company else "other",
            name=payload.company or payload.name,
            contact=payload.name,
            phone=payload.phone,
            note=". ".join(wish),
            source="app",
            user_id=rider.id,
            stage="new",
            next_on=today(),
        )
    )
    await db.commit()
    await asyncio.to_thread(
        alerts.notice,
        "[GoAn] Khách muốn đặt gói tiệc",
        [
            *wish,
            f"Người liên hệ: {payload.name}",
            f"Điện thoại: {payload.phone}",
            f"Công ty: {payload.company or 'không có'}",
            "",
            "Họ tự điền trong app. Đã lưu ở Console, mục Đang chào mời.",
        ],
    )
    return {"ok": True}


@router.get("", response_model=list[PartyOut])
async def my_parties(
    rider: User = Depends(get_current_rider), db: AsyncSession = Depends(get_db)
) -> list[PartyOut]:
    mine = (RiderOrder.user_id == rider.id, Party.voided_at.is_(None))
    paid = await service.views(db, *mine, RiderOrder.promotion_id.is_not(None))
    unpaid = await service.views(db, *mine, RiderOrder.promotion_id.is_(None), limit=20)
    shown = sorted([*paid, *unpaid], key=lambda v: v.party.created_at, reverse=True)
    return [PartyOut(**_fields(v)) for v in shown]


@router.get("/invite/{token}", response_model=PartyInvite)
async def party_invite(
    token: str = Token, _: User = Depends(get_current_rider), db: AsyncSession = Depends(get_db)
) -> PartyInvite:
    """Khách quét mã QR của tiệc ngay trong app."""
    v = await service.by_token(db, token)
    if v is None or v.promo is None:
        raise NotFoundError("Mã tiệc này không còn dùng được")
    return PartyInvite(code=v.promo.code, event_name=v.party.event_name)


@router.get("/{party_id}", response_model=PartyDetail)
async def my_party(
    party_id: uuid.UUID,
    rider: User = Depends(get_current_rider),
    db: AsyncSession = Depends(get_db),
) -> PartyDetail:
    """Chủ tiệc theo dõi: đã dùng bao nhiêu, mấy chuyến. Không có tên hay số của khách."""
    v = await service.view(db, Party.id == party_id, RiderOrder.user_id == rider.id)
    return await _detail(db, v)


@router.post("/{party_id}/drop", status_code=204, response_model=None)
async def drop_party(
    party_id: uuid.UUID,
    rider: User = Depends(get_current_rider),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Chủ tiệc bỏ gói chưa trả tiền. Đã trả thì báo 409."""
    await service.void(db, party_id, RiderOrder.user_id == rider.id)


def _ops_out(v: View) -> OpsPartyOut:
    p = v.party
    return OpsPartyOut(
        **_fields(v),
        from_app=v.order.user_id is not None,
        buyer=v.buyer,
        company_name=p.company_name,
        tax_code=p.tax_code,
        address=p.address,
        contact=p.contact,
        phone=p.phone or mask_phone(v.user.phone if v.user else None),
        email=p.email,
        paid_at=v.order.paid_at,
        version=v.version,
    )


async def _shown(db: AsyncSession, party_id: uuid.UUID) -> OpsPartyOut:
    return _ops_out(await service.view(db, Party.id == party_id))


@ops_router.get("", response_model=OpsPartyList)
async def list_parties(
    group: service.Group | None = None,
    q: str = Query(
        default="",
        max_length=100,
        pattern=NO_NUL,
        description="Tên tiệc, người mua, mã số thuế, mã tiệc, mã chuyển khoản; hoặc đủ số điện thoại",
    ),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _: StaffUser = Depends(require_permission(READ)),
    db: AsyncSession = Depends(get_db),
) -> OpsPartyList:
    """Mới nhất trước. `live` là gói đã nhận tiền và còn hạn, `over` là hết hạn hoặc đã huỷ."""
    found, total, counts = await service.find(db, group, q, limit, offset)
    return OpsPartyList(items=[_ops_out(v) for v in found], total=total, counts=counts)


@ops_router.get("/offer", response_model=PartyOffer)
async def ops_party_offer(_: StaffUser = Depends(require_permission(READ))) -> PartyOffer:
    return await party_offer()


@ops_router.get("/{party_id}", response_model=OpsPartyOut)
async def ops_see_party(
    party_id: uuid.UUID,
    _: StaffUser = Depends(require_permission(READ)),
    db: AsyncSession = Depends(get_db),
) -> OpsPartyOut:
    return await _shown(db, party_id)


@ops_router.post("", response_model=OpsPartyOut, status_code=status.HTTP_201_CREATED)
async def ops_create_party(
    payload: OpsPartyIn,
    staff: StaffUser = Depends(require_permission(WRITE)),
    db: AsyncSession = Depends(get_db),
) -> OpsPartyOut:
    """Tạo gói cho công ty. Mã chỉ chạy khi tiền về, không có cách nào bật tay mà không có tiền."""
    return await _shown(db, await service.create(db, payload, staff=staff))


@ops_router.put("/{party_id}", response_model=OpsPartyOut)
async def ops_edit_party(
    party_id: uuid.UUID,
    payload: OpsPartyEdit,
    _: StaffUser = Depends(require_permission(WRITE)),
    db: AsyncSession = Depends(get_db),
) -> OpsPartyOut:
    """`seen` khác `version` đang lưu thì báo 409."""
    await service.edit(db, party_id, payload)
    return await _shown(db, party_id)


@ops_router.post("/{party_id}/void", response_model=OpsPartyOut)
async def ops_void_party(
    party_id: uuid.UUID,
    staff: StaffUser = Depends(require_permission(WRITE)),
    db: AsyncSession = Depends(get_db),
) -> OpsPartyOut:
    """Chỉ huỷ được gói chưa nhận tiền. Đã nhận thì kế toán hoàn phần chưa dùng."""
    await service.void(db, party_id, staff=staff)
    return await _shown(db, party_id)


@ops_router.post("/{party_id}/paid", response_model=OpsPartyOut)
async def ops_party_paid(
    party_id: uuid.UUID,
    payload: PartyMoneyIn,
    staff: StaffUser = Depends(require_permission(MONEY)),
    db: AsyncSession = Depends(get_db),
) -> OpsPartyOut:
    """Kế toán xác nhận đã cầm tiền: ghi một phiếu thu rồi mã chạy."""
    order = await service.take_money(
        db, staff, party_id, payload.amount, payload.fund_id, payload.paid_on
    )
    if order.user_id is not None:
        title, body = loyalty.PAID_TEXTS[loyalty.PARTY]
        data = await loyalty.paid_data(db, order)
        await notifications.send_push(db, order.user_id, title=title, body=body, data=data)
    return await _shown(db, party_id)


@ops_router.post("/{party_id}/refund", response_model=OpsPartyOut)
async def ops_party_refund(
    party_id: uuid.UUID,
    payload: PartyMoneyIn,
    staff: StaffUser = Depends(require_permission(MONEY)),
    db: AsyncSession = Depends(get_db),
) -> OpsPartyOut:
    """Trả lại phần chưa dùng: một phiếu chi, ngân sách giảm đúng số đó. Hoàn hết thì gói huỷ."""
    await service.refund(db, staff, party_id, payload.amount, payload.fund_id, payload.paid_on)
    return await _shown(db, party_id)


@page_router.get("/t/b/{token}", response_class=HTMLResponse, include_in_schema=False)
async def party_page(token: str = Token, db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    v = await service.by_token(db, token)
    if v is None or v.promo is None:
        html = page.GONE
        link = "goan://"
    else:
        text = page.SPENT if v.state == "spent" else page.INVITE.format(cap=dong(v.party.cap))
        if v.state == "upcoming":
            opens = service.window(v.party.event_at)[0].astimezone(ZoneInfo(settings.LOCAL_TZ))
            text += f" Mã bắt đầu dùng được từ {opens:%H:%M} ngày {opens:%d/%m/%Y}."
        html = (
            page.PAGE.replace("__BODY__", text)
            .replace("__CODE__", escape(v.promo.code))
            .replace("__NAME__", escape(v.party.event_name))
        )
        link = f"goan://party-code?code={quote(v.promo.code, safe='')}"
    html = html.replace("__LINK__", escape(link, quote=True)).replace(
        "__APK__", escape(settings.APP_RIDER_ANDROID_URL, quote=True)
    )
    return HTMLResponse(html, headers=page.HEADERS)


@page_router.get("/t/b/{token}/in", response_class=HTMLResponse, include_in_schema=False)
async def party_poster(token: str = Token, db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    v = await service.by_token(db, token)
    if v is None or v.promo is None:
        raise NotFoundError("Mã tiệc này không còn dùng được")
    html = (
        page.POSTER.replace("__QR__", qr_svg(party_url(token)))
        .replace("__CAP__", dong(v.party.cap))
        .replace("__CODE__", escape(v.promo.code))
        .replace("__NAME__", escape(v.party.event_name))
    )
    return HTMLResponse(html, headers=page.HEADERS)
