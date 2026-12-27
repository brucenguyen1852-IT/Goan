"""Pricing service (SPEC 4) — toàn bộ logic tính tiền nằm ở đây, không ở router.

Mọi phép tính dùng Decimal, làm tròn ROUND_HALF_UP về VNĐ nguyên; riêng tổng khách trả làm tròn tới
`FARE_ROUND_TO`.
"""

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import TimeBand
from app.core.geo import haversine_km
from app.core.money import round_to, vnd
from app.domains.pricing.constants import (
    DEFAULT_FARE_RULES,
    NORMAL_BAND_END_HOUR,
    NORMAL_BAND_START_HOUR,
    FareRule,
    Tariff,
)
from app.domains.pricing.models import FareTable, PeakPeriod, PricingRule
from app.domains.pricing.schemas import FareBreakdown

if TYPE_CHECKING:
    from app.domains.trips.models import Trip

LOCAL_TZ = ZoneInfo(settings.LOCAL_TZ)

# Hệ số quy đổi đường chim bay -> quãng đường thực tế và tốc độ trung bình nội đô,
# chỉ dùng cho bước ƯỚC TÍNH trước chuyến. Cước cuối luôn tính theo số liệu thực tế.
ROAD_DISTANCE_FACTOR = Decimal("1.30")
AVG_CITY_SPEED_KMH = Decimal("25")


def _to_local(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(LOCAL_TZ)


def local_hour(at: datetime) -> int:
    return _to_local(at).hour


def resolve_time_band(requested_at: datetime, *, is_peak: bool = False) -> TimeBand:
    """Khung giờ chốt tại thời điểm request, tính theo giờ Việt Nam (SPEC 4.1, 13)."""
    if is_peak:
        return TimeBand.PEAK
    hour = _to_local(requested_at).hour
    if NORMAL_BAND_START_HOUR <= hour < NORMAL_BAND_END_HOUR:
        return TimeBand.NORMAL
    return TimeBand.NIGHT


async def is_peak_period(db: AsyncSession, at: datetime) -> bool:
    """Cao điểm đặc biệt: kiểm tra overlap với bảng peak_periods."""
    at_utc = at if at.tzinfo else at.replace(tzinfo=timezone.utc)
    stmt = select(PeakPeriod.id).where(
        PeakPeriod.active.is_(True),
        PeakPeriod.start_at <= at_utc,
        PeakPeriod.end_at >= at_utc,
    )
    return (await db.execute(stmt)).first() is not None


async def resolve_time_band_db(db: AsyncSession, requested_at: datetime) -> TimeBand:
    return resolve_time_band(requested_at, is_peak=await is_peak_period(db, requested_at))


def band_factor(time_band: TimeBand) -> Decimal:
    """Hệ số khung giờ cho bảng giá hai phần (giờ thường = 1)."""
    if time_band is TimeBand.NIGHT:
        return settings.FARE_NIGHT_FACTOR
    if time_band is TimeBand.PEAK:
        return settings.FARE_PEAK_FACTOR
    return Decimal("1")


def tariff_of(table: FareTable) -> Tariff:
    return Tariff(
        a_km=Decimal(table.a_km),
        a_price=Decimal(table.a_price),
        b_price_per_km=Decimal(table.b_price_per_km),
        b_until_km=Decimal(table.b_until_km) if table.b_until_km is not None else None,
        b_factor=Decimal(table.b_factor),
    )


def tariff_parts(t: Tariff, distance_km: Decimal) -> tuple[Decimal, Decimal]:
    """(tiền phần A, tiền phần B) cho quãng đường, CHƯA nhân hệ số khung giờ, chưa làm tròn.

    Phần A trọn gói: đi 0,5 km hay đủ `a_km` đều trả `a_price`. Phần B tính theo km lẻ (2 số
    thập phân như đồng hồ), từ `b_until_km` trở đi nhân `b_factor`.
    """
    d = max(Decimal(distance_km), Decimal("0"))
    over_a = max(d - t.a_km, Decimal("0"))
    if t.b_until_km is None:
        return t.a_price, t.b_price_per_km * over_a
    normal = min(over_a, max(t.b_until_km - t.a_km, Decimal("0")))
    beyond = over_a - normal
    return t.a_price, t.b_price_per_km * normal + t.b_price_per_km * t.b_factor * beyond


def tariff_fare(t: Tariff, distance_km: Decimal, time_band: TimeBand) -> Decimal:
    """Cước theo bảng giá hai phần (đã nhân hệ số khung giờ, đã làm tròn), chưa phụ thu."""
    a, b = tariff_parts(t, distance_km)
    f = band_factor(time_band)
    return vnd(a * f) + vnd(b * f)


def _rule_from_table(table: FareTable, time_band: TimeBand) -> FareRule:
    t = tariff_of(table)
    f = band_factor(time_band)
    return FareRule(
        base_fee=vnd(t.a_price * f),
        per_km=vnd(t.b_price_per_km * f),  # chống chạy vòng ước tiền km thừa theo đơn giá này
        per_minute=Decimal("0"),
        min_fare=vnd(t.a_price * f),
        tariff=t,
        table_id=table.id,
        table_kind=table.kind,
    )


async def active_table(db: AsyncSession, kind: str, at: datetime) -> FareTable | None:
    """Bảng đang chạy tại thời điểm `at`. Giá 1 (promo) theo khung thời gian; Giá 2 (standard)
    lấy bảng xuất bản gần nhất còn hiệu lực."""
    at = at if at.tzinfo else at.replace(tzinfo=timezone.utc)
    stmt = select(FareTable).where(FareTable.kind == kind, FareTable.status == "active")
    if kind == "promo":
        stmt = stmt.where(FareTable.starts_at <= at, FareTable.ends_at > at)
    stmt = stmt.order_by(FareTable.published_at.desc()).limit(1)
    return (await db.execute(stmt)).scalar_one_or_none()


async def current_table(db: AsyncSession, at: datetime) -> FareTable | None:
    """Giá 1 nếu đang trong thời gian chạy, không thì Giá 2. None = chưa xuất bản bảng nào
    (hệ thống vẫn tính theo biểu giá cũ)."""
    return await active_table(db, "promo", at) or await active_table(db, "standard", at)


async def get_fare_rule(
    db: AsyncSession,
    time_band: TimeBand,
    *,
    at: datetime | None = None,
    table_id: uuid.UUID | None = None,
) -> FareRule:
    """Biểu giá để tính một chuyến.

    - `table_id`: chuyến đã chốt bảng giá lúc đặt → luôn tính lại theo đúng bảng đó.
    - `at`: chuyến mới → bảng đang chạy tại thời điểm đi (Giá 1 nếu có, không thì Giá 2).
    - Không có bảng nào: biểu giá cũ đọc từ `pricing_rules`, fallback hằng số mặc định.
    """
    if table_id is not None:
        table = await db.get(FareTable, table_id)
        if table is not None:
            return _rule_from_table(table, time_band)
    elif at is not None:
        table = await current_table(db, at)
        if table is not None:
            return _rule_from_table(table, time_band)
    stmt = (
        select(PricingRule)
        .where(PricingRule.time_band == time_band, PricingRule.active.is_(True))
        .order_by(PricingRule.effective_from.desc())
        .limit(1)
    )
    row = (await db.execute(stmt)).scalar_one_or_none()
    if row is None:
        return DEFAULT_FARE_RULES[time_band]
    return FareRule(
        base_fee=Decimal(row.base_fee),
        per_km=Decimal(row.per_km),
        per_minute=Decimal(row.per_minute),
        min_fare=Decimal(row.min_fare),
    )


def errand_rule(tariff: dict) -> FareRule:
    """Biểu giá trọn gói của dịch vụ đưa xe đi việc, dựng từ bản chụp lưu trong chuyến."""
    t = Tariff(
        a_km=Decimal(tariff["a_km"]),
        a_price=Decimal(tariff["a_price"]),
        b_price_per_km=Decimal(tariff["b_price_per_km"]),
    )
    return FareRule(
        base_fee=t.a_price,
        per_km=t.b_price_per_km,
        per_minute=Decimal("0"),
        min_fare=t.a_price,
        tariff=t,
    )


async def rule_for_trip(db: AsyncSession, trip: "Trip") -> FareRule:
    """Biểu giá đã chốt cho chuyến lúc đặt."""
    if trip.errand_tariff:
        return errand_rule(trip.errand_tariff)
    return await get_fare_rule(db, trip.time_band, table_id=trip.fare_table_id)


def calculate_pickup_surcharge(driver_to_pickup_distance_km: Decimal | None) -> Decimal:
    """<= 5km: không phụ thu. > 5km: +20.000đ, 100% chuyển thẳng cho tài xế (SPEC 4.3)."""
    if driver_to_pickup_distance_km is None:
        return Decimal("0")
    if Decimal(driver_to_pickup_distance_km) > settings.PICKUP_FREE_RADIUS_KM:
        return vnd(settings.PICKUP_SURCHARGE_AMOUNT)
    return Decimal("0")


def calculate_fare(
    *,
    distance_km: Decimal,
    duration_minutes: int,
    time_band: TimeBand,
    driver_to_pickup_distance_km: Decimal | None = None,
    rule: FareRule | None = None,
    driver_share_rate: Decimal | None = None,
    waiting_fee: Decimal | None = None,
) -> FareBreakdown:
    """Biểu giá cũ: cước = phí nền + đơn giá/km × km + đơn giá/phút × phút + phụ thu đón xa.
    Bảng giá hai phần: cước = (phần A + phần B) × hệ số khung giờ + phụ thu đón xa.
    Cả hai: cước cuối = MAX(cước, cước tối thiểu) + phí chờ."""
    rule = rule or DEFAULT_FARE_RULES[time_band]
    driver_share_rate = (
        settings.DRIVER_FARE_SHARE if driver_share_rate is None else driver_share_rate
    )

    distance_km = Decimal(distance_km)
    if rule.tariff is not None:
        # Bảng giá hai phần: phần A ghi vào base_fee, phần B vào distance_fee, không tính phút.
        a, b = tariff_parts(rule.tariff, distance_km)
        f = band_factor(time_band)
        base_fee = vnd(a * f)
        distance_fee = vnd(b * f)
        time_fee = Decimal("0")
    else:
        base_fee = vnd(rule.base_fee)
        distance_fee = vnd(rule.per_km * distance_km)
        time_fee = vnd(rule.per_minute * Decimal(duration_minutes))
    pickup_surcharge = calculate_pickup_surcharge(driver_to_pickup_distance_km)

    waiting_fee = vnd(waiting_fee or Decimal("0"))

    subtotal = vnd(base_fee + distance_fee + time_fee + pickup_surcharge)
    # Phí chờ cộng SAU cước tối thiểu: chờ lâu thì khách trả thêm kể cả chuyến ngắn.
    exact = vnd(max(subtotal, rule.min_fare) + waiting_fee)
    # Phần lẻ do làm tròn nằm trong phần chia, nên tài xế và nền tảng cùng hưởng hoặc cùng chịu.
    final_fare = round_to(exact, settings.FARE_ROUND_TO)

    # Phụ thu đón xa và phí chờ không nằm trong phần chia: 100% về tài xế,
    # vì đó là thời gian/quãng đường tài xế bỏ ra mà không chở khách.
    fare_ex_surcharge = final_fare - pickup_surcharge - waiting_fee
    driver_payout = vnd(fare_ex_surcharge * driver_share_rate + pickup_surcharge + waiting_fee)
    # Lấy phần còn lại, không nhân tỉ lệ riêng: hai phần luôn cộng đúng bằng cước khách trả.
    platform_commission = final_fare - driver_payout
    insurance_fee = vnd(final_fare * settings.INSURANCE_FEE_RATE)
    payment_gateway_fee = vnd(final_fare * settings.PAYMENT_GATEWAY_FEE_RATE)

    return FareBreakdown(
        base_fee=base_fee,
        distance_fee=distance_fee,
        time_fee=time_fee,
        pickup_surcharge=pickup_surcharge,
        waiting_fee=waiting_fee,
        subtotal=subtotal,
        rounding=final_fare - exact,
        final_fare=final_fare,
        driver_payout=driver_payout,
        platform_commission=platform_commission,
        insurance_fee=insurance_fee,
        payment_gateway_fee=payment_gateway_fee,
    )


def estimate_distance_and_duration(
    pickup_lat: float, pickup_lng: float, dropoff_lat: float, dropoff_lng: float
) -> tuple[Decimal, int]:
    """Ước tính trước chuyến khi chưa có Directions API (MVP fallback)."""
    straight = haversine_km(pickup_lat, pickup_lng, dropoff_lat, dropoff_lng)
    distance = (straight * ROAD_DISTANCE_FACTOR).quantize(Decimal("0.01"))
    minutes = int((distance / AVG_CITY_SPEED_KMH * Decimal("60")).to_integral_value())
    return distance, max(minutes, 1)
