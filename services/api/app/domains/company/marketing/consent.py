import uuid
from datetime import timedelta
from typing import Literal, cast

from fastapi import Depends, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import SETTLED_TRIP_STATUSES
from app.core.exceptions import AppError
from app.core.timeutil import ensure_utc
from app.database import get_db
from app.deps import get_current_rider
from app.domains.company.marketing import channels
from app.domains.company.marketing.base import HeardFrom, now, page_router, rider_router
from app.domains.company.marketing.links import robot
from app.domains.company.models import MarketingCampaign, MarketingConsent, MarketingSend
from app.domains.site.layout import page
from app.domains.trips.models import Trip
from app.domains.users.models import User

Via = Literal["push", "email"]
Lang = Literal["vi", "en"]
ASK_SOURCE_DAYS = 14
WORDING: dict[str, dict[str, str]] = {
    "vi": {
        "push": "Tôi đồng ý nhận ưu đãi, mã giảm giá và tin dịch vụ lái hộ của GoAn bằng thông báo trên app, "
        "nhiều nhất 1 tin mỗi tuần. Tắt được bất cứ lúc nào ở mục Tài khoản.",
        "email": "Tôi đồng ý nhận ưu đãi, mã giảm giá và tin dịch vụ lái hộ của GoAn qua Gmail đã liên kết, "
        "nhiều nhất 1 thư mỗi tuần. Tắt được ở mục Tài khoản hoặc bằng link cuối mỗi thư.",
    },
    "en": {
        "push": "I agree to receive GoAn offers, discount codes and service news as app notifications, "
        "at most 1 message a week. I can turn this off any time in Account.",
        "email": "I agree to receive GoAn offers, discount codes and service news at my linked Gmail, "
        "at most 1 email a week. I can turn this off in Account or with the link at the end of each email.",
    },
}


class OffersOut(BaseModel):
    push: bool
    email: bool
    email_ready: bool = Field(description="Đã liên kết Gmail nên bật được nhận qua email")
    wording: dict[Via, str] = Field(description="Câu đồng ý phải hiện nguyên văn cạnh nút bật")
    invite: bool = Field(description="Đã đi chuyến đầu và chưa từng trả lời, hiện thẻ mời")
    ask_source: bool = Field(description="Tài khoản mới, hỏi biết GoAn từ đâu")
    review_url: str | None = Field(description="Link đánh giá GoAn trên Google")


class OfferIn(BaseModel):
    via: Via
    granted: bool
    source: Literal["settings", "home"] = "settings"
    lang: Lang = Field(description="Ngôn ngữ của câu đồng ý khách đang xem")


class HeardIn(BaseModel):
    source: HeardFrom | Literal["skip"]


async def _state(db: AsyncSession, user: User, lang: Lang) -> OffersOut:
    answered = await db.scalar(
        select(func.count())
        .select_from(MarketingConsent)
        .where(MarketingConsent.user_id == user.id)
    )
    rode = answered or await db.scalar(
        select(func.count())
        .select_from(Trip)
        .where(Trip.rider_id == user.id, Trip.status.in_(SETTLED_TRIP_STATUSES))
    )
    return OffersOut(
        push=user.offers_push,
        email=user.offers_email,
        email_ready=bool(user.login_email),
        wording=cast(dict[Via, str], WORDING[lang]),
        invite=bool(rode) and not answered,
        ask_source=user.heard_from is None
        and ensure_utc(user.created_at) > now() - timedelta(days=ASK_SOURCE_DAYS),
        review_url=await channels.review_url(db),
    )


def record(db: AsyncSession, user: User, via: str, granted: bool, source: str, words: str) -> None:
    setattr(user, f"offers_{via}", granted)
    db.add(
        MarketingConsent(
            user_id=user.id,
            via=via,
            granted=granted,
            source=source,
            wording=words,
            created_at=now(),
        )
    )


@rider_router.get("", response_model=OffersOut)
async def my_offers(
    lang: Lang = Query(default="vi"),
    user: User = Depends(get_current_rider),
    db: AsyncSession = Depends(get_db),
) -> OffersOut:
    """Khách đang nhận ưu đãi qua đâu, câu xin đồng ý và những gì app nên hỏi."""
    return await _state(db, user, lang)


@rider_router.put("", response_model=OffersOut)
async def set_offer(
    body: OfferIn,
    user: User = Depends(get_current_rider),
    db: AsyncSession = Depends(get_db),
) -> OffersOut:
    """Bật hoặc tắt nhận ưu đãi. Mỗi lần đổi ghi lại thời điểm và câu chữ khách đã xem."""
    if body.granted and body.via == "email" and not user.login_email:
        raise AppError("Liên kết Gmail trước rồi mới nhận ưu đãi qua email được")
    if getattr(user, f"offers_{body.via}") != body.granted or not body.granted:
        record(db, user, body.via, body.granted, body.source, WORDING[body.lang][body.via])
        await db.commit()
        await db.refresh(user)
    return await _state(db, user, body.lang)


@rider_router.post("/source", status_code=status.HTTP_204_NO_CONTENT)
async def set_heard_from(
    body: HeardIn,
    user: User = Depends(get_current_rider),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Khách cho biết biết GoAn từ đâu. Chỉ ghi câu trả lời đầu tiên."""
    if user.heard_from is None:
        user.heard_from = body.source
        await db.commit()


async def _opened(db: AsyncSession, *where: object) -> None:
    await db.execute(
        update(MarketingSend)
        .where(MarketingSend.opened_at.is_(None), *where)  # type: ignore[arg-type]
        .values(opened_at=now())
    )
    await db.commit()


@rider_router.post("/{send_id}/opened", status_code=status.HTTP_204_NO_CONTENT)
async def open_offer(
    send_id: uuid.UUID,
    user: User = Depends(get_current_rider),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Khách bấm vào thông báo ưu đãi. Tin của người khác thì bỏ qua."""
    await _opened(db, MarketingSend.id == send_id, MarketingSend.user_id == user.id)


@page_router.get("/t/m/{send_id}")
async def open_offer_mail(
    send_id: uuid.UUID, request: Request, db: AsyncSession = Depends(get_db)
) -> RedirectResponse:
    campaign = await db.scalar(
        select(MarketingCampaign)
        .join(MarketingSend, MarketingSend.campaign_id == MarketingCampaign.id)
        .where(MarketingSend.id == send_id)
    )
    if campaign is not None and not robot(request):
        await _opened(db, MarketingSend.id == send_id)
    to = "/gioi-thieu"
    if campaign is not None and campaign.audience == "inspection":
        to = "/dich-vu/dua-xe-di-viec"
    if campaign is not None and campaign.promo_code:
        to += f"?ma={campaign.promo_code}"
    return RedirectResponse(
        to, status_code=302, headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex"}
    )


def _page(title: str, body: str) -> HTMLResponse:
    return page(title, f"<h1>{title}</h1>{body}", private=True, form=True)


async def _receiver(db: AsyncSession, send_id: str) -> User | None:
    try:
        found = uuid.UUID(send_id)
    except ValueError:
        return None
    return await db.scalar(
        select(User)
        .join(MarketingSend, MarketingSend.user_id == User.id)
        .where(MarketingSend.id == found)
    )


def _stopped(user: User | None) -> HTMLResponse:
    if user is None:
        return _page(
            "Link này không đúng",
            "<p>Có thể link bị cắt mất một đoạn, bạn bấm lại từ cuối thư. "
            "Hoặc tắt ngay trong app: mục Tài khoản, Nhận ưu đãi.</p>",
        )
    return _page(
        "Bạn đã ngừng nhận thư ưu đãi",
        "<p>GoAn đã ghi nhận và không gửi thư ưu đãi tới bạn nữa. "
        "Muốn nhận lại thì mở app, mục Tài khoản, Nhận ưu đãi.</p>",
    )


@page_router.get("/t/ngung/{send_id}", response_class=HTMLResponse)
async def stop_offers_page(send_id: str, db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    user = await _receiver(db, send_id)
    if user is None or not user.offers_email:
        return _stopped(user)
    return _page(
        "Ngừng nhận thư ưu đãi",
        "<p>Bấm nút dưới là GoAn thôi gửi thư ưu đãi tới Gmail của bạn. "
        "Mã đăng nhập và nhắc hạn đăng kiểm bạn tự đặt vẫn gửi như thường.</p>"
        '<form method="post"><button>Ngừng nhận thư ưu đãi</button></form>',
    )


@page_router.post("/t/ngung/{send_id}", response_class=HTMLResponse)
async def stop_offers(send_id: str, db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    user = await _receiver(db, send_id)
    if user is not None and user.offers_email:
        record(db, user, "email", False, "email", "Bấm link ngừng nhận ở cuối thư")
        await db.commit()
    return _stopped(user)
