"""Matching service (SPEC 6) — stateless per-worker, mọi state chia sẻ nằm ở Redis.

- Vị trí tài xế: Redis GEO `driver_locations` (mọi worker query được).
- Chống race 2 tài xế cùng accept: `SETNX trip:{id}:lock`.
- Mời theo từng đợt: N tài xế gần nhất trước, chưa ai nhận thì tới N người kế tiếp, cho tới khi
  hết giờ tìm. Ai nhận trước thắng. Vòng quét ở `sweeper.py` đẩy các đợt tiếp theo.
"""

import hashlib
import hmac
import logging
import math
import time
import uuid
from collections.abc import Awaitable, Collection
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import cast

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import (
    OnlineStatus,
    TripActorType,
    TripEventType,
    TripStatus,
    UserStatus,
)
from app.core.exceptions import AppError, ConflictError, NotFoundError, PermissionDeniedError
from app.core.geo import haversine_km, haversine_m
from app.core.logging import log_event
from app.core.money import vnd
from app.core.timeutil import ensure_utc
from app.domains.chat import service as chat_service
from app.domains.notifications import service as notifications
from app.domains.partners import service as partners_service
from app.domains.pricing import service as pricing_service
from app.domains.trips import events as trip_events
from app.domains.trips import repository as trips_repo
from app.domains.trips.errands import ERRAND_NAMES
from app.domains.trips.models import Trip
from app.domains.trips.state_machine import assert_transition
from app.domains.users import repository as users_repo
from app.domains.users.models import DriverProfile
from app.redis_client import (
    DRIVER_GEO_KEY,
    TRIP_DECLINED_KEY,
    TRIP_LOCK_KEY,
    TRIP_OFFER_KEY,
    TRIP_WAVE_KEY,
)
from app.websocket.events import ServerEvent

logger = logging.getLogger("goan.matching")


@dataclass
class NearbyDriver:
    driver_id: uuid.UUID
    distance_km: Decimal


async def find_nearby_drivers(
    db: AsyncSession,
    redis: Redis,
    *,
    lat: float,
    lng: float,
    limit: int | None = None,
    dropoff_lat: float | None = None,
    dropoff_lng: float | None = None,
    exclude: Collection[str] = (),
    only: uuid.UUID | None = None,
) -> list[NearbyDriver]:
    """Nới dần bán kính 5 -> 8 -> 12 -> 20 km cho tới khi có ứng viên hợp lệ.

    Ai cũng chỉ bị gọi trong phạm vi họ tự chọn (`pickup_radius_km`, chưa chọn = 12 km).

    `exclude`: tài xế đã được mời (hoặc đã từ chối) trong lượt tìm này.
    `only`: chỉ hỏi đúng một người, vẫn phải qua mọi điều kiện như người khác.
    """
    limit = limit or settings.MATCHING_OFFER_FANOUT
    for radius in settings.MATCHING_RADIUS_STEPS_KM:
        raw = await redis.geosearch(
            DRIVER_GEO_KEY,
            longitude=lng,
            latitude=lat,
            radius=radius,
            unit="km",
            sort="ASC",
            # Lấy dư nhiều: tài xế đang chở khách vẫn nằm trong bản đồ vị trí. Chỉ lấy vài người
            # gần nhất thì giờ cao điểm toàn gặp người bận và bỏ sót người rảnh ngay phía sau.
            count=max(limit * 3, settings.MATCHING_CANDIDATE_POOL),
            withdist=True,
        )
        if not raw:
            continue
        candidates = {
            uuid.UUID(item[0]): Decimal(str(round(item[1], 2)))
            for item in raw
            if item[0] not in exclude and (only is None or item[0] == str(only))
        }
        profiles = await users_repo.get_driver_profiles_by_user_ids(db, list(candidates))
        eligible = [
            NearbyDriver(driver_id=p.user_id, distance_km=candidates[p.user_id])
            for p in profiles
            if _is_eligible(p)
            and candidates[p.user_id] <= (p.pickup_radius_km or settings.PICKUP_RANGE_DEFAULT_KM)
            and fits_home_mode(p, dropoff_lat, dropoff_lng)
        ]
        if eligible:
            eligible.sort(key=lambda d: d.distance_km)
            return eligible[:limit]
    return []


async def drivers_on_map(
    db: AsyncSession, redis: Redis, *, lat: float, lng: float
) -> tuple[int, list[tuple[float, float]]]:
    """Số tài xế đang rảnh quanh một điểm, và chỗ gần đúng của họ để vẽ lên bản đồ của khách.

    Ai có tài khoản khách cũng hỏi được, nên không trả mã tài xế và không trả đúng toạ độ: không thì
    đứng một chỗ là theo dõi được từng người, hoặc tìm tới tận nơi rủ đi riêng.
    """
    limit_m = settings.DRIVER_MAP_RADIUS_KM * 1000
    raw = await redis.geosearch(
        DRIVER_GEO_KEY,
        longitude=lng,
        latitude=lat,
        radius=(limit_m + 2 * settings.DRIVER_MAP_CELL_M) / 1000,
        unit="km",
        sort="ASC",
        withdist=True,
    )
    ids = [uuid.UUID(item[0]) for item in raw]
    if not ids:
        return 0, []
    spots = [
        _blurred(p.user_id, p.current_lat, p.current_lng)
        for p in await users_repo.get_driver_profiles_by_user_ids(db, ids)
        if _is_eligible(p) and p.current_lat is not None and p.current_lng is not None
    ]
    # Lọc và xếp theo chỗ ĐÃ LÀM MỜ. Lọc theo chỗ thật thì dịch điểm hỏi từng chút, xem lúc nào con
    # số đổi, là dò ra đúng chỗ tài xế.
    away = sorted((haversine_m(lat, lng, *spot), spot) for spot in spots)
    inside = [spot for meters, spot in away if meters <= limit_m]
    return len(inside), inside[: settings.DRIVER_MAP_MAX_PINS]


def _blurred(driver_id: uuid.UUID, lat: float, lng: float) -> tuple[float, float]:
    """Dời về một chỗ giả trong ô vuông chứa tài xế.

    Chỗ giả cố định khi tài xế còn trong ô: rải ngẫu nhiên mỗi lần hỏi thì hỏi nhiều lần rồi lấy
    trung bình là ra chỗ thật, mà ghim trên bản đồ cũng nhảy loạn.
    """
    step_lat = settings.DRIVER_MAP_CELL_M / 111_320
    row = math.floor(lat / step_lat)
    step_lng = step_lat / max(math.cos(math.radians(row * step_lat)), 0.1)
    col = math.floor(lng / step_lng)
    seed = hmac.new(
        settings.JWT_SECRET.encode(), f"map:{driver_id}:{row}:{col}".encode(), hashlib.sha256
    ).digest()
    a, b = seed[0] / 256, seed[1] / 256
    return round((row + a) * step_lat, 5), round((col + b) * step_lng, 5)


def fits_home_mode(
    profile: DriverProfile, dropoff_lat: float | None, dropoff_lng: float | None
) -> bool:
    """Tài xế bật "về nhà" chỉ nhận cuốc có điểm đến trong bán kính quanh nhà."""
    if not profile.home_mode_radius_km or profile.home_lat is None or profile.home_lng is None:
        return True
    if dropoff_lat is None or dropoff_lng is None:
        return False
    return haversine_km(dropoff_lat, dropoff_lng, profile.home_lat, profile.home_lng) <= Decimal(
        profile.home_mode_radius_km
    )


def _is_eligible(profile: DriverProfile) -> bool:
    """Chỉ tài xế đang online (không đang chuyến khác) và chưa quá ngưỡng cảnh cáo."""
    if profile.online_status is not OnlineStatus.ONLINE:
        return False
    if profile.fraud_strikes >= settings.FRAUD_STRIKE_LOCK_THRESHOLD:
        return False
    return profile.user is None or profile.user.status is UserStatus.ACTIVE


async def start_matching(db: AsyncSession, redis: Redis, trip: Trip) -> list[NearbyDriver]:
    """requested -> matching, rồi broadcast offer cho N tài xế gần nhất."""
    if trip.status is TripStatus.REQUESTED:
        assert_transition(trip.status, TripStatus.MATCHING)
        await trip_events.record(
            db,
            trip.id,
            TripEventType.MATCHING_STARTED,
            from_status=trip.status,
            to_status=TripStatus.MATCHING,
        )
        trip.status = TripStatus.MATCHING
        await db.commit()

    # Lượt tìm mới: quên danh sách mời cũ. Danh sách TỪ CHỐI thì giữ (tài xế vừa nhả chuyến này
    # không được mời lại ngay).
    await redis.delete(TRIP_OFFER_KEY.format(trip_id=trip.id))
    return await send_wave(db, redis, trip)


def search_deadline(trip: Trip) -> datetime:
    """Thời điểm ngừng tìm. Chuyến hẹn giờ tìm ít nhất tới đúng giờ hẹn: báo "không có tài xế"
    trước giờ hẹn 15 phút trong khi vẫn còn thời gian là bỏ cuộc sớm thay khách."""
    base = ensure_utc(trip.requested_at) if trip.requested_at else datetime.now(timezone.utc)
    deadline = base + timedelta(seconds=settings.MATCHING_TIMEOUT_SECONDS)
    if trip.scheduled_at is not None:
        deadline = max(deadline, ensure_utc(trip.scheduled_at))
    return deadline


async def _members(redis: Redis, key: str) -> set[str]:
    return set(await cast(Awaitable[set[str]], redis.smembers(key)))


def offer_details(trip: Trip) -> dict:
    """Phần chung của lời mời qua WebSocket và HTTP: loại dịch vụ, và tiền tài xế được hưởng."""
    share = trip.driver_share_rate or settings.DRIVER_FARE_SHARE
    return {
        "driver_payout": str(vnd((trip.estimated_fare or Decimal("0")) * share)),
        "service": trip.service,
        "errand_type": trip.errand_type,
        "errand_note": trip.errand_note,
        "stop": {"lat": trip.stop_lat, "lng": trip.stop_lng, "address": trip.stop_address}
        if trip.stop_lat is not None
        else None,
    }


async def _qr_owner(db: AsyncSession, trip: Trip) -> uuid.UUID | None:
    """Tài xế đã đưa mã QR cho quán, gara mà khách vừa quét để đặt chuyến này."""
    if trip.restaurant_partner_id is None:
        return None
    from app.domains.fraud import private_deals
    from app.domains.partners.models import Partner

    partner = await db.get(Partner, trip.restaurant_partner_id)
    owner = partner.created_by_driver_id if partner is not None else None
    if owner is not None and await private_deals.is_sidelined(db, owner):
        return None
    return owner


async def _first_choices(db: AsyncSession, trip: Trip) -> list[uuid.UUID]:
    """Ai được mời riêng trước mọi người: tài xế khách gọi lại, rồi tới người đã đưa mã cho quán."""
    ordered = [trip.preferred_driver_id, await _qr_owner(db, trip)]
    return list(dict.fromkeys(d for d in ordered if d is not None))


async def send_wave(db: AsyncSession, redis: Redis, trip: Trip) -> list[NearbyDriver]:
    """Mời một đợt tài xế chưa được mời. Không có ai mới thì chuyến vẫn tiếp tục tìm."""
    offer_key = TRIP_OFFER_KEY.format(trip_id=trip.id)
    ttl = max(int((search_deadline(trip) - datetime.now(timezone.utc)).total_seconds()), 0) + 60
    already = await _members(redis, offer_key)
    declined = await _members(redis, TRIP_DECLINED_KEY.format(trip_id=trip.id))

    async def nearby(only: uuid.UUID | None = None) -> list[NearbyDriver]:
        return await find_nearby_drivers(
            db,
            redis,
            lat=trip.pickup_lat,
            lng=trip.pickup_lng,
            dropoff_lat=trip.dropoff_lat,
            dropoff_lng=trip.dropoff_lng,
            exclude=already | declined,
            only=only,
        )

    # Mời riêng người được ưu tiên nếu họ đang rảnh và ở gần, mỗi người một lượt trả lời. Bận thì bỏ
    # qua ngay, và đã mời tới người ngoài rồi thì không quay lại mời riêng nữa.
    drivers: list[NearbyDriver] = []
    firsts = await _first_choices(db, trip)
    if already <= {str(first) for first in firsts}:
        for first in firsts:
            drivers = await nearby(first)
            if drivers:
                break
    drivers = drivers or await nearby()
    await redis.set(TRIP_WAVE_KEY.format(trip_id=trip.id), str(time.time()), ex=ttl)
    if not drivers:
        return []

    await cast(Awaitable[int], redis.sadd(offer_key, *[str(d.driver_id) for d in drivers]))
    await redis.expire(offer_key, ttl)

    await notifications.notify_users(
        [d.driver_id for d in drivers],
        ServerEvent.TRIP_OFFER,
        trip_id=str(trip.id),
        pickup={"lat": trip.pickup_lat, "lng": trip.pickup_lng, "address": trip.pickup_address},
        dropoff={"lat": trip.dropoff_lat, "lng": trip.dropoff_lng, "address": trip.dropoff_address},
        estimated_fare=str(trip.estimated_fare or 0),
        expires_in_sec=settings.MATCHING_OFFER_TTL_SECONDS,
        vehicle_model=trip.vehicle_model,
        vehicle_gearbox=trip.vehicle_gearbox,
        **offer_details(trip),
    )
    # Push: tài xế đang khoá màn hình/đóng app vẫn biết có chuyến (WebSocket chỉ tới app đang mở).
    fare = f"{int(trip.estimated_fare or 0):,}".replace(",", ".")
    what = ERRAND_NAMES.get(trip.errand_type or "")
    title = f"Có việc đưa xe đi {what}" if what else "Có chuyến lái hộ mới"
    for d in drivers:
        km = f"{d.distance_km}".replace(".", ",")
        await notifications.push_soon(
            db,
            d.driver_id,
            title="Khách quen gọi lại bạn" if d.driver_id == trip.preferred_driver_id else title,
            body=f"Cách bạn {km} km, cước khoảng {fare}đ. Mở app để nhận.",
            data={"type": "trip_offer", "trip_id": str(trip.id)},
        )
    await trip_events.record(
        db,
        trip.id,
        TripEventType.OFFER_SENT,
        driver_count=len(drivers),
        nearest_km=str(drivers[0].distance_km),
    )
    await db.commit()
    log_event(logger, "trip_offers_sent", trip_id=str(trip.id), drivers=len(drivers))
    return drivers


async def decline_offer(redis: Redis, trip_id: uuid.UUID, driver_user_id: uuid.UUID) -> None:
    key = TRIP_DECLINED_KEY.format(trip_id=trip_id)
    await cast(Awaitable[int], redis.sadd(key, str(driver_user_id)))
    await redis.expire(key, 3600)


async def advance_searches(db: AsyncSession, redis: Redis) -> int:
    """Một nhịp của vòng quét: đóng chuyến hết giờ tìm, mời đợt kế tiếp cho chuyến còn lại.

    Đợt mới gửi khi đợt trước đã quá hạn trả lời, hoặc khi mọi người được mời đều đã bỏ qua —
    chờ thêm lúc đó chỉ làm khách sốt ruột.
    """
    trips = (
        (await db.execute(select(Trip).where(Trip.status == TripStatus.MATCHING))).scalars().all()
    )
    now = datetime.now(timezone.utc)
    acted = 0
    for trip in trips:
        if now >= search_deadline(trip):
            await mark_no_driver_found(db, trip)
            acted += 1
            continue
        raw = await redis.get(TRIP_WAVE_KEY.format(trip_id=trip.id))
        waited = time.time() - float(raw) if raw else float("inf")
        offered = await _members(redis, TRIP_OFFER_KEY.format(trip_id=trip.id))
        declined = await _members(redis, TRIP_DECLINED_KEY.format(trip_id=trip.id))
        everyone_passed = bool(offered) and offered <= declined
        # Chưa mời được ai: hỏi lại dày hơn, tài xế vừa bật ca là có chuyến ngay.
        due = settings.MATCHING_OFFER_TTL_SECONDS if offered else 5
        if everyone_passed or waited >= due:
            if everyone_passed and waited < settings.MATCHING_SWEEP_SECONDS:
                continue
            await send_wave(db, redis, trip)
            acted += 1
    return acted


async def release_by_driver(
    db: AsyncSession, redis: Redis, trip: Trip, driver_user_id: uuid.UUID, reason: str | None
) -> Trip:
    """Tài xế nhận rồi huỷ khi CHƯA tới điểm đón: trả chuyến về hàng tìm, mời người khác.

    Trước đây chuyến chết ở `cancelled_by_driver` và khách phải đặt lại từ đầu, mất mã giảm giá
    đang giữ — khách chịu thiệt vì việc của tài xế. Đã tới nơi rồi mới huỷ (khách không có mặt,
    xe hỏng) thì vẫn là huỷ thật, xem `trips.service.cancel_trip`.
    """
    from app.domains.trips import service as trips_service

    if not (reason or "").strip():
        raise AppError("Tài xế huỷ chuyến bắt buộc phải có lý do")
    await trips_repo.lock_trip(db, trip)
    if trip.driver_id != driver_user_id:
        raise PermissionDeniedError("Không có quyền huỷ chuyến này")
    previous = trip.status
    assert_transition(previous, TripStatus.MATCHING)
    met = await trips_service.driver_made_real_progress(db, trip)

    profile = await users_repo.get_driver_profile_by_user(db, driver_user_id)
    if profile is not None and profile.online_status is OnlineStatus.ON_TRIP:
        profile.online_status = OnlineStatus.ONLINE
    await trip_events.record(
        db,
        trip.id,
        TripEventType.MATCHING_RETRIED,
        from_status=previous,
        to_status=TripStatus.MATCHING,
        actor_type=TripActorType.DRIVER,
        actor_id=driver_user_id,
        reason=reason or "",
    )
    await trips_service.watch_driver_cancellation(db, trip, previous)
    trip.status = TripStatus.MATCHING
    trip.driver_id = None
    trip.matched_at = None
    trip.driver_to_pickup_distance_km = None
    trip.pickup_surcharge = Decimal("0")
    trip.pickup_surcharge_subsidized = Decimal("0")
    await partners_service.void_marketing_subsidy(db, trip.id)
    trip.requested_at = datetime.now(timezone.utc)
    rule = await pricing_service.rule_for_trip(db, trip)
    trip.estimated_fare = pricing_service.calculate_fare(
        distance_km=trip.distance_km or Decimal("0"),
        duration_minutes=trip.duration_minutes or 0,
        time_band=trip.time_band,
        rule=rule,
        driver_share_rate=trip.driver_share_rate,
    ).final_fare
    await chat_service.leave_trip_conversation(db, trip_id=trip.id, user_id=driver_user_id)
    await db.commit()

    await redis.delete(TRIP_LOCK_KEY.format(trip_id=trip.id))
    await decline_offer(redis, trip.id, driver_user_id)
    if met:
        from app.domains.fraud import private_deals

        await private_deals.watch_called_off(redis, trip, driver_user_id)
    await notifications.notify_user(
        trip.rider_id,
        ServerEvent.TRIP_STATUS_CHANGED,
        trip_id=str(trip.id),
        status=trip.status.value,
        driver_released=True,
    )
    await notifications.push_soon(
        db,
        trip.rider_id,
        title="Đang tìm tài xế khác cho bạn",
        body="Tài xế vừa nhận không tới được. GoAn đang tìm người khác, bạn không cần đặt lại.",
        data={"type": "trip_status", "trip_id": str(trip.id)},
    )
    log_event(logger, "trip_released_by_driver", trip_id=str(trip.id))
    await start_matching(db, redis, trip)
    return trip


async def accept_offer(
    db: AsyncSession, redis: Redis, trip: Trip, driver_user_id: uuid.UUID
) -> Trip:
    """Ai accept trước thắng — SETNX chặn sớm, khoá dòng chuyến và dòng tài xế trong DB chốt lại.

    Khoá dòng chuyến: khách bấm huỷ đúng lúc tài xế nhận thì chỉ một bên thắng. Khoá dòng tài
    xế: một người bấm nhận hai lời mời cùng lúc không ôm được hai chuyến.
    """
    await trips_repo.lock_trip(db, trip)
    # Bấm nhận rồi mất sóng, bấm lại: chuyến đã là của mình thì trả lại, đừng báo "không còn".
    if trip.driver_id == driver_user_id and trip.status is TripStatus.DRIVER_ARRIVING:
        return trip
    if trip.status is not TripStatus.MATCHING:
        raise ConflictError("Chuyến không còn ở trạng thái đang tìm tài xế")

    offer_key = TRIP_OFFER_KEY.format(trip_id=trip.id)
    is_invited = await cast(Awaitable[bool], redis.sismember(offer_key, str(driver_user_id)))
    # Fail closed: lời mời hết hạn hoặc không tồn tại = không ai được nhận. Trước đây thiếu
    # danh sách mời thì BẤT KỲ tài xế nào cũng nhận được — kể cả tài xế cố tình lựa cuốc ngon
    # mà hệ thống không mời mình.
    if not is_invited:
        raise PermissionDeniedError("Tài xế không nằm trong danh sách được mời chuyến này")

    lock_key = TRIP_LOCK_KEY.format(trip_id=trip.id)
    acquired = await redis.set(
        lock_key, str(driver_user_id), nx=True, ex=settings.MATCHING_TIMEOUT_SECONDS
    )
    if not acquired:
        raise ConflictError("Chuyến đã được tài xế khác nhận")

    profile = await users_repo.lock_driver_profile(db, driver_user_id)
    if profile is None:
        await redis.delete(lock_key)
        raise NotFoundError("Không tìm thấy hồ sơ tài xế")
    if not _is_eligible(profile):
        await redis.delete(lock_key)
        raise PermissionDeniedError("Tài xế không đủ điều kiện nhận chuyến")

    assert_transition(trip.status, TripStatus.MATCHED)
    # Một lần bật "về nhà" dùng cho đúng một cuốc: nhận xong thì tắt.
    if profile.home_mode_radius_km:
        profile.home_mode_radius_km = None
    trip.driver_id = driver_user_id
    trip.status = TripStatus.MATCHED
    trip.matched_at = datetime.now(timezone.utc)

    if profile.current_lat is not None and profile.current_lng is not None:
        trip.driver_to_pickup_distance_km = haversine_km(
            profile.current_lat, profile.current_lng, trip.pickup_lat, trip.pickup_lng
        )
        trip.pickup_surcharge = pricing_service.calculate_pickup_surcharge(
            trip.driver_to_pickup_distance_km
        )
        # Cập nhật lại ước tính đã gồm phụ thu đón xa để rider thấy trước khi lên xe.
        rule = await pricing_service.rule_for_trip(db, trip)
        estimate = pricing_service.calculate_fare(
            distance_km=trip.distance_km or Decimal("0"),
            duration_minutes=trip.duration_minutes or 0,
            time_band=trip.time_band,
            driver_to_pickup_distance_km=trip.driver_to_pickup_distance_km,
            rule=rule,
            driver_share_rate=trip.driver_share_rate,
        )
        trip.estimated_fare = estimate.final_fare

    # Trợ cấp vùng mới: hạch toán riêng, KHÔNG trừ payout/commission (SPEC 6.4).
    zone = await partners_service.find_new_zone_for_pickup(db, trip.pickup_lat, trip.pickup_lng)
    if zone is not None:
        subsidy = vnd(settings.NEW_ZONE_SUBSIDY_AMOUNT)
        trip.pickup_surcharge_subsidized = subsidy
        await partners_service.record_marketing_subsidy(db, trip, zone, subsidy)

    profile.online_status = OnlineStatus.ON_TRIP
    await db.flush()

    # matched -> driver_arriving là bước tự động (SPEC 5.1).
    assert_transition(trip.status, TripStatus.DRIVER_ARRIVING)
    await trip_events.record(
        db,
        trip.id,
        TripEventType.DRIVER_ACCEPTED,
        from_status=TripStatus.MATCHED,
        to_status=TripStatus.DRIVER_ARRIVING,
        actor_type=TripActorType.DRIVER,
        actor_id=driver_user_id,
        driver_to_pickup_km=str(trip.driver_to_pickup_distance_km or ""),
    )
    trip.status = TripStatus.DRIVER_ARRIVING
    await db.commit()
    await redis.delete(offer_key)

    eta_minutes = _eta_minutes(trip.driver_to_pickup_distance_km)
    await notifications.notify_user(
        trip.rider_id,
        ServerEvent.TRIP_MATCHED,
        trip_id=str(trip.id),
        driver={
            "id": str(profile.user_id),
            "name": profile.user.full_name if profile.user else None,
            "phone": profile.user.phone if profile.user else None,
            "rating": str(profile.rating_avg),
            "avatar": profile.user.avatar_url if profile.user else None,
        },
        eta_minutes=eta_minutes,
    )
    # Mở hội thoại chuyến ngay khi ghép xong (P2-07): khách vừa được ghép là lúc họ cần hỏi
    # "anh đang ở đâu", bắt họ đi tìm nút mở chat trước là hỏng đúng khoảnh khắc quan trọng nhất.
    await chat_service.get_or_create_trip_conversation(
        db, trip_id=trip.id, rider_id=trip.rider_id, driver_id=driver_user_id
    )
    name = profile.user.full_name if profile.user else "Tài xế"
    await notifications.push_soon(
        db,
        trip.rider_id,
        title="Đã có tài xế nhận chuyến",
        body=f"{name} đang tới điểm đón, khoảng {eta_minutes} phút nữa.",
        data={"type": "trip_status", "trip_id": str(trip.id)},
    )
    log_event(logger, "trip_matched", trip_id=str(trip.id), driver_id=str(driver_user_id))
    return trip


def _eta_minutes(distance_km: Decimal | None) -> int:
    if not distance_km:
        return 5
    return max(int(Decimal(distance_km) / Decimal("25") * Decimal("60")), 1)


async def mark_no_driver_found(db: AsyncSession, trip: Trip) -> Trip:
    """Hết giờ tìm mà không ai nhận -> no_driver_found (khách bấm tìm lại được)."""
    await trips_repo.lock_trip(db, trip)
    if trip.status is TripStatus.MATCHING:
        assert_transition(trip.status, TripStatus.NO_DRIVER_FOUND)
        await trip_events.record(
            db,
            trip.id,
            TripEventType.NO_DRIVER_FOUND,
            from_status=trip.status,
            to_status=TripStatus.NO_DRIVER_FOUND,
            radius_steps_km=settings.MATCHING_RADIUS_STEPS_KM,
        )
        trip.status = TripStatus.NO_DRIVER_FOUND
        await db.commit()
        await notifications.notify_user(
            trip.rider_id,
            ServerEvent.TRIP_STATUS_CHANGED,
            trip_id=str(trip.id),
            status=trip.status.value,
        )
        log_event(logger, "trip_no_driver_found", trip_id=str(trip.id))
    return trip


async def expire_stale_matching_trips(db: AsyncSession) -> int:
    """Celery beat: lưới an toàn cho vòng quét trong API (xem `sweeper.py`) khi API đang khởi động."""
    now = datetime.now(timezone.utc)
    rows = (await db.execute(select(Trip).where(Trip.status == TripStatus.MATCHING))).scalars()
    trips = [t for t in rows if now >= search_deadline(t)]
    for trip in trips:
        await mark_no_driver_found(db, trip)
    return len(trips)


async def retry_matching(db: AsyncSession, redis: Redis, trip: Trip, rider_id: uuid.UUID) -> Trip:
    """Tìm lại tài xế cho chuyến đã `no_driver_found`.

    Không bắt khách đặt lại từ đầu: đặt lại sẽ tạo chuyến mới, mất lịch sử và mất cả liên
    kết với đối tác (QR nhà hàng) của lần đặt đầu.
    """
    if trip.rider_id != rider_id:
        raise PermissionDeniedError("Chỉ khách của chuyến mới được tìm lại tài xế")
    if trip.status is not TripStatus.NO_DRIVER_FOUND:
        raise ConflictError("Chỉ tìm lại được khi chuyến đang ở trạng thái không tìm thấy tài xế")

    # Khách chủ động tìm lại: cho cả người đã bỏ qua lúc nãy cơ hội nhận.
    await redis.delete(TRIP_DECLINED_KEY.format(trip_id=trip.id))
    await trip_events.record(
        db,
        trip.id,
        TripEventType.MATCHING_RETRIED,
        from_status=trip.status,
        to_status=TripStatus.MATCHING,
        actor_type=TripActorType.RIDER,
        actor_id=rider_id,
    )
    assert_transition(trip.status, TripStatus.MATCHING)
    trip.status = TripStatus.MATCHING
    trip.requested_at = datetime.now(timezone.utc)  # tính lại hạn 90 giây từ lúc thử lại
    await db.commit()

    await start_matching(db, redis, trip)
    return trip


async def assign_driver_manually(
    db: AsyncSession,
    redis: Redis,
    trip: Trip,
    driver_user_id: uuid.UUID,
    admin_id: uuid.UUID,
    reason: str,
) -> Trip:
    """Điều phối viên gán tài xế thủ công (Live Ops).

    Dùng khi matching tự động không ra kết quả nhưng tổng đài biết có tài xế nhận được —
    khu vực thưa, giờ thấp điểm, hoặc khách gọi điện đặt hộ. Bỏ qua bước offer nhưng VẪN đi
    qua đúng state machine và vẫn ghi dấu vết, kèm người thao tác và lý do.
    """
    await trips_repo.lock_trip(db, trip)
    if trip.status not in {TripStatus.MATCHING, TripStatus.NO_DRIVER_FOUND}:
        raise ConflictError("Chỉ gán tài xế khi chuyến đang tìm hoặc không tìm được tài xế")

    profile = await users_repo.lock_driver_profile(db, driver_user_id)
    if profile is None:
        raise NotFoundError("Không tìm thấy hồ sơ tài xế")
    if not _is_eligible(profile):
        raise ConflictError(
            "Tài xế không đủ điều kiện nhận chuyến (đang bận, đã tắt ca, hoặc bị hạn chế)"
        )

    if trip.status is TripStatus.NO_DRIVER_FOUND:
        assert_transition(trip.status, TripStatus.MATCHING)
        trip.status = TripStatus.MATCHING

    await redis.set(
        TRIP_LOCK_KEY.format(trip_id=trip.id),
        str(driver_user_id),
        ex=settings.MATCHING_TIMEOUT_SECONDS,
    )
    assert_transition(trip.status, TripStatus.MATCHED)
    trip.driver_id = driver_user_id
    trip.status = TripStatus.MATCHED
    trip.matched_at = datetime.now(timezone.utc)
    profile.online_status = OnlineStatus.ON_TRIP
    await db.flush()

    await trip_events.record(
        db,
        trip.id,
        TripEventType.DRIVER_ASSIGNED_MANUALLY,
        from_status=TripStatus.MATCHING,
        to_status=TripStatus.DRIVER_ARRIVING,
        actor_type=TripActorType.ADMIN,
        actor_id=admin_id,
        driver_id=str(driver_user_id),
        reason=reason,
    )
    assert_transition(trip.status, TripStatus.DRIVER_ARRIVING)
    trip.status = TripStatus.DRIVER_ARRIVING
    await db.commit()

    # Gán tay cũng phải mở chat: thiếu bước này thì khách và tài xế không nhắn được cho nhau.
    await chat_service.get_or_create_trip_conversation(
        db, trip_id=trip.id, rider_id=trip.rider_id, driver_id=driver_user_id
    )
    await notifications.notify_users(
        [trip.rider_id, driver_user_id],
        ServerEvent.TRIP_MATCHED,
        trip_id=str(trip.id),
        driver={
            "id": str(driver_user_id),
            "name": profile.user.full_name if profile.user else None,
        },
        assigned_by_ops=True,
    )
    log_event(
        logger,
        "trip_driver_assigned_manually",
        trip_id=str(trip.id),
        driver_id=str(driver_user_id),
        admin_id=str(admin_id),
        reason=reason,
    )
    return trip
