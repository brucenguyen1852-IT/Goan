from decimal import Decimal
from typing import get_args

from fastapi import Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import SETTLED_TRIP_STATUSES, UserRole
from app.core.money import vnd
from app.database import get_db
from app.deps import require_permission
from app.domains.company import service
from app.domains.company.marketing.base import WRITE, HeardFrom, router
from app.domains.company.models import CompanyEntry, CompanyLead, MarketingHit, MarketingLink
from app.domains.company.schemas import PERIOD, Dong
from app.domains.iam.models import StaffUser
from app.domains.partners.models import Partner
from app.domains.promotions.models import Promotion, ReferralReward
from app.domains.trips.models import Trip
from app.domains.users.models import User

SKIPPED = "skip"


class VoucherResult(BaseModel):
    code: str
    trips: int
    fares: Dong
    discount: Dong
    commission: Dong


class PlaceResult(BaseModel):
    name: str
    trips: int
    scans: int = Field(description="Tổng lượt quét từ trước tới nay")


class ChannelResult(BaseModel):
    channel: str | None = Field(description="null là phần chưa rõ kênh")
    visits: int = Field(description="Lượt mở link trong tháng")
    downloads: int = Field(description="Lượt bấm nút tải app trên website")
    heard: int = Field(description="Khách mới tự chọn kênh này trong app")
    first_trips: int = Field(description="Khách chọn kênh này đi chuyến đầu trong tháng")
    spend: Dong
    cost_per_customer: Dong | None


class MarketingReport(BaseModel):
    period: str
    new_accounts: int
    first_trips: int = Field(description="Khách đi chuyến đầu tiên trong tháng")
    returning: int = Field(description="Khách đã đi từ trước và đi lại trong tháng")
    referred: int
    site_leads: int
    spend: Dong = Field(description="Khoản chi loại Quảng cáo trong sổ thu chi")
    discount: Dong
    cost_per_customer: Dong | None = Field(
        description="(Quảng cáo + voucher) chia cho số khách đi chuyến đầu"
    )
    channels: list[ChannelResult]
    vouchers: list[VoucherResult]
    places: list[PlaceResult]


async def top_places(db: AsyncSession, period: str) -> list[PlaceResult]:
    start, end = service.month_instants(period)
    rows = await db.execute(
        select(Partner.name, func.count(Trip.id), Partner.scan_count)
        .join(Trip, Trip.restaurant_partner_id == Partner.id)
        .where(
            Trip.status.in_(SETTLED_TRIP_STATUSES),
            Trip.completed_at >= start,
            Trip.completed_at < end,
        )
        .group_by(Partner.id)
        .order_by(func.count(Trip.id).desc())
        .limit(10)
    )
    return [PlaceResult(name=n, trips=t, scans=s) for n, t, s in rows.tuples()]


@router.get("/report", response_model=MarketingReport)
async def marketing_report(
    period: str = Query(pattern=PERIOD),
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(WRITE)),
) -> MarketingReport:
    """Hiệu quả marketing một tháng, ghép từ app, website và sổ thu chi."""
    start, end = service.month_instants(period)
    first_day, after = service.month_days(period)
    settled = Trip.status.in_(SETTLED_TRIP_STATUSES)
    in_month = (settled, Trip.completed_at >= start, Trip.completed_at < end)

    async def count(model: type, *where: object) -> int:
        return await db.scalar(select(func.count()).select_from(model).where(*where)) or 0  # type: ignore[arg-type]

    debut = (
        select(Trip.rider_id, func.min(Trip.completed_at).label("at"))
        .where(settled)
        .group_by(Trip.rider_id)
        .subquery()
    )
    first_trips = (
        await db.scalar(
            select(func.count()).select_from(debut).where(debut.c.at >= start, debut.c.at < end)
        )
        or 0
    )
    riders = await db.scalar(select(func.count(func.distinct(Trip.rider_id))).where(*in_month)) or 0
    paid: dict[str | None, Decimal] = {
        channel: vnd(amount)
        for channel, amount in (
            await db.execute(
                select(CompanyEntry.channel, func.sum(CompanyEntry.amount))
                .where(
                    CompanyEntry.category == "marketing",
                    CompanyEntry.voided_at.is_(None),
                    CompanyEntry.occurred_on >= first_day,
                    CompanyEntry.occurred_on < after,
                )
                .group_by(CompanyEntry.channel)
            )
        ).tuples()
    }
    spend = sum(paid.values(), Decimal(0))
    hits: dict[str | None, tuple[int, int]] = {
        channel: (visits, downloads)
        for channel, visits, downloads in (
            await db.execute(
                select(
                    MarketingLink.channel,
                    func.sum(MarketingHit.visits),
                    func.sum(MarketingHit.downloads),
                )
                .select_from(MarketingHit)
                .outerjoin(MarketingLink, MarketingLink.code == MarketingHit.code)
                .where(MarketingHit.day >= first_day, MarketingHit.day < after)
                .group_by(MarketingLink.channel)
            )
        ).tuples()
    }
    source = func.nullif(User.heard_from, SKIPPED)
    heard: dict[str | None, int] = dict(
        (
            await db.execute(
                select(source, func.count())
                .where(User.role == UserRole.RIDER, User.created_at >= start, User.created_at < end)
                .group_by(source)
            )
        )
        .tuples()
        .all()
    )
    debuts: dict[str | None, int] = dict(
        (
            await db.execute(
                select(source, func.count())
                .join(debut, debut.c.rider_id == User.id)
                .where(debut.c.at >= start, debut.c.at < end)
                .group_by(source)
            )
        )
        .tuples()
        .all()
    )
    channels = []
    for key in (*get_args(HeardFrom), None):
        visits, downloads = hits.get(key, (0, 0))
        came, cost = debuts.get(key, 0), paid.get(key, Decimal(0))
        channels.append(
            ChannelResult(
                channel=key,
                visits=visits,
                downloads=downloads,
                heard=heard.get(key, 0),
                first_trips=came,
                spend=cost,
                cost_per_customer=cost / came if came and key else None,
            )
        )
    ours = Trip.promo_code.not_in(select(Promotion.code).where(Promotion.budget.is_not(None)))
    discount = vnd(
        await db.scalar(
            select(func.coalesce(func.sum(Trip.discount_amount), 0)).where(
                *in_month, Trip.promo_code.is_not(None), ours
            )
        )
        or 0
    )
    used = await db.execute(
        select(
            Trip.promo_code,
            func.count(),
            func.coalesce(func.sum(Trip.final_fare), 0),
            func.coalesce(func.sum(Trip.discount_amount), 0),
            func.coalesce(func.sum(Trip.platform_commission), 0),
        )
        .where(*in_month, Trip.promo_code.is_not(None), ours)
        .group_by(Trip.promo_code)
        .order_by(func.count().desc())
        .limit(20)
    )
    return MarketingReport(
        period=period,
        new_accounts=await count(
            User, User.role == UserRole.RIDER, User.created_at >= start, User.created_at < end
        ),
        first_trips=first_trips,
        returning=riders - first_trips,
        referred=await count(
            ReferralReward, ReferralReward.created_at >= start, ReferralReward.created_at < end
        ),
        site_leads=await count(
            CompanyLead,
            CompanyLead.source == "site",
            CompanyLead.created_at >= start,
            CompanyLead.created_at < end,
        ),
        spend=spend,
        discount=discount,
        cost_per_customer=(spend + discount) / Decimal(first_trips) if first_trips else None,
        channels=channels,
        vouchers=[
            VoucherResult(code=c or "", trips=n, fares=f, discount=d, commission=k)
            for c, n, f, d, k in used.tuples()
        ],
        places=await top_places(db, period),
    )
