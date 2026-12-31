import contextlib
import logging
import random
import uuid
from datetime import datetime, timedelta, timezone

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import OnlineStatus
from app.core.exceptions import ConflictError, SelfieRequiredError
from app.core.logging import log_event
from app.core.security import encrypt_national_id, generate_qr_token, mask_national_id
from app.domains.fraud.models import DriverOnlineSession
from app.domains.ops import live
from app.domains.trips import repository as trips_repo
from app.domains.users import repository as users_repo
from app.domains.users.models import DriverProfile, User
from app.integrations.ekyc import get_ekyc_provider
from app.redis_client import DRIVER_GEO_KEY, DRIVER_SEEN_KEY, get_redis

logger = logging.getLogger("goan.users")


def next_selfie_check_at(now: datetime) -> datetime:
    minutes = random.randint(
        settings.SELFIE_CHECK_MIN_INTERVAL_MINUTES, settings.SELFIE_CHECK_MAX_INTERVAL_MINUTES
    )
    return now + timedelta(minutes=minutes)


async def submit_ekyc(
    db: AsyncSession,
    user: User,
    profile: DriverProfile,
    national_id: str,
    selfie_reference_url: str,
) -> User:
    from app.domains.onboarding import service as onboarding_service

    app = await onboarding_service.get_for_user(db, user.id)
    if app is not None and app.status == "activated":
        raise ConflictError("Hồ sơ đã xác minh tại văn phòng. Muốn đổi thông tin, liên hệ GoAn")
    result = await get_ekyc_provider().verify_national_id(national_id, user.full_name)
    user.national_id_number = encrypt_national_id(national_id)
    user.national_id_verified = result.verified
    profile.ekyc_selfie_reference_url = selfie_reference_url
    await db.commit()
    log_event(logger, "ekyc_submitted", user_id=str(user.id), verified=result.verified)
    return user


async def go_online(
    db: AsyncSession, redis: Redis, profile: DriverProfile, lat: float, lng: float
) -> str:
    await users_repo.lock_driver_profile(db, profile.user_id)
    if profile.online_status is OnlineStatus.ON_TRIP or await trips_repo.get_driving_trip(
        db, profile.user_id
    ):
        raise ConflictError("Tài xế đang trong chuyến")
    if settings.DRIVER_ACTIVATION_REQUIRED:
        from app.core.constants import DriverApprovalStatus

        if profile.approval_status is not DriverApprovalStatus.APPROVED:
            raise ConflictError(
                "Tài khoản chưa kích hoạt. Hoàn tất đăng ký, xác minh và nhập mã kích hoạt từ văn phòng GoAn"
            )
    if not profile.ekyc_selfie_reference_url:
        raise ConflictError("Cần hoàn tất eKYC trước khi nhận chuyến")
    if settings.DRIVER_APPROVAL_REQUIRED:
        from app.core.constants import DriverApprovalStatus

        if profile.approval_status is not DriverApprovalStatus.APPROVED:
            raise ConflictError(
                "Hồ sơ của bạn đang chờ GoAn duyệt. Bạn sẽ nhận chuyến được ngay khi hồ sơ được duyệt"
            )
    if settings.PAYMENT_MODE == "cash_to_driver":
        from app.domains.payments.service import driver_balance

        bal = await driver_balance(db, profile.user_id)
        if bal < -settings.DRIVER_CASH_DEBT_LIMIT:
            owed = f"{int(-bal):,}".replace(",", ".")
            raise ConflictError(
                f"Bạn đang nợ GoAn {owed}đ tiền hoa hồng. Vui lòng nộp tiền để tiếp tục nhận chuyến"
            )
    if settings.DRIVER_CONTRACT_REQUIRED:
        from app.domains.contracts.service import has_signed_current

        if not await has_signed_current(db, profile.user_id):
            raise ConflictError("Cần ký hợp đồng hợp tác trước khi nhận chuyến")
    from app.domains.fraud import selfie

    if await selfie.is_blocked(db, profile.user_id):
        raise ConflictError(
            "GoAn đang xem lại ảnh selfie của bạn. Bạn nhận chuyến lại được ngay khi có kết quả"
        )
    if profile.selfie_requested_at is not None:
        raise SelfieRequiredError("Cần chụp selfie xác minh trước khi nhận chuyến")

    now = datetime.now(timezone.utc)
    running = await _open_sessions(db, profile.user_id)
    if profile.online_status is not OnlineStatus.ONLINE or not running:
        for left_open in running:
            left_open.ended_at = left_open.started_at
        db.add(DriverOnlineSession(driver_id=profile.user_id, started_at=now))
    profile.active_qr_token = generate_qr_token()
    profile.online_status = OnlineStatus.ONLINE
    profile.current_lat, profile.current_lng = lat, lng
    if profile.next_selfie_check_at is None:
        profile.next_selfie_check_at = next_selfie_check_at(now)
    await db.commit()

    await redis.geoadd(DRIVER_GEO_KEY, (lng, lat, str(profile.user_id)))
    await mark_seen(redis, profile.user_id)
    await live.push_fix(redis, profile.user_id, lat, lng, now)
    log_event(logger, "driver_online", driver_id=str(profile.user_id))
    return profile.active_qr_token


async def _open_sessions(db: AsyncSession, driver_id: uuid.UUID) -> list[DriverOnlineSession]:
    rows = await db.scalars(
        select(DriverOnlineSession).where(
            DriverOnlineSession.driver_id == driver_id, DriverOnlineSession.ended_at.is_(None)
        )
    )
    return list(rows)


async def close_sessions(db: AsyncSession, driver_id: uuid.UUID) -> None:
    now = datetime.now(timezone.utc)
    for session in await _open_sessions(db, driver_id):
        session.ended_at = now
    await live.forget(get_redis(), driver_id)


async def go_offline(db: AsyncSession, redis: Redis, profile: DriverProfile) -> None:
    await users_repo.lock_driver_profile(db, profile.user_id)
    if profile.online_status is OnlineStatus.ON_TRIP:
        raise ConflictError("Không thể offline khi đang có chuyến")
    profile.online_status = OnlineStatus.OFFLINE
    profile.active_qr_token = None
    await close_sessions(db, profile.user_id)
    await db.commit()
    await live.forget(redis, profile.user_id)
    log_event(logger, "driver_offline", driver_id=str(profile.user_id))


async def mark_seen(redis: Redis, driver_id: uuid.UUID) -> None:
    import time

    with contextlib.suppress(Exception):
        await redis.hset(DRIVER_SEEN_KEY, str(driver_id), str(int(time.time())))  # type: ignore[misc]


async def offline_idle_drivers(db: AsyncSession, redis: Redis) -> int:
    import time

    from app.domains.notifications import service as notifications

    online = await db.scalars(
        select(DriverProfile.user_id).where(DriverProfile.online_status == OnlineStatus.ONLINE)
    )
    now = time.time()
    limit = settings.DRIVER_IDLE_OFFLINE_MINUTES * 60
    count = 0
    for driver_id in list(online):
        raw = await redis.hget(DRIVER_SEEN_KEY, str(driver_id))  # type: ignore[misc]
        if raw is None:
            await mark_seen(redis, driver_id)
            continue
        if now - int(raw) < limit:
            continue
        profile = await users_repo.lock_driver_profile(db, driver_id)
        if profile is None or profile.online_status is not OnlineStatus.ONLINE:
            await db.commit()
            continue
        await go_offline(db, redis, profile)
        count += 1
        await notifications.push_soon(
            db,
            profile.user_id,
            title="Đã tắt nhận chuyến",
            body="GoAn không nhận được tín hiệu từ máy của bạn. Mở app và bật lại khi sẵn sàng.",
            data={"type": "driver_offline"},
        )
    return count


LAST_FIX_KEY = "driver:lastfix:{driver_id}"


async def update_location(
    db: AsyncSession, redis: Redis, profile: DriverProfile, lat: float, lng: float
) -> None:
    import json
    import time
    from datetime import datetime as _dt
    from datetime import timezone as _tz

    from app.core.constants import FraudType
    from app.domains.fraud import guards as fraud_guards

    await mark_seen(redis, profile.user_id)
    key = LAST_FIX_KEY.format(driver_id=profile.user_id)
    now = time.time()
    try:
        raw = await redis.get(key)
        last = json.loads(raw) if raw else None
    except Exception:
        last = None
    if last:
        meters, speed = fraud_guards.implied_speed_kmh(
            last["lat"],
            last["lng"],
            _dt.fromtimestamp(last["t"], _tz.utc),
            lat,
            lng,
            _dt.fromtimestamp(now, _tz.utc),
        )
        if fraud_guards.is_teleport(meters, speed):
            item = await fraud_guards.open_review(
                db,
                driver_id=profile.user_id,
                kind=FraudType.GPS_SPOOFING,
                reason="Vị trí tài xế nhảy bất thường khi đang nhận chuyến",
                score=0.5,
                hold_payout=False,
                jump_m=int(meters),
                speed_kmh=int(speed),
            )
            if (
                item is not None
                and int(item.details.get("occurrences", 1)) >= settings.GPS_SPOOF_FLAGS_FOR_INCIDENT
            ):
                item.details = {**item.details, "hold_payout": True}
            await db.commit()
            log_event(
                logger,
                "driver_location_teleport",
                driver_id=str(profile.user_id),
                jump_m=str(int(meters)),
            )
            return
    with contextlib.suppress(Exception):
        await redis.set(key, json.dumps({"lat": lat, "lng": lng, "t": now}), ex=1800)
    moved = not last or (last["lat"], last["lng"]) != (lat, lng)
    if moved:
        profile.current_lat, profile.current_lng = lat, lng
    await db.commit()
    from app.domains.fraud import private_deals

    if await private_deals.check_position(db, redis, profile, lat, lng):
        await db.commit()
    if profile.online_status is not OnlineStatus.OFFLINE:
        await redis.geoadd(DRIVER_GEO_KEY, (lng, lat, str(profile.user_id)))
        if moved:
            await live.push_fix(
                redis, profile.user_id, lat, lng, datetime.fromtimestamp(now, timezone.utc)
            )


def masked_national_id(user: User) -> str | None:
    if not user.national_id_number:
        return None
    from app.core.security import decrypt_national_id

    try:
        return mask_national_id(decrypt_national_id(user.national_id_number))
    except Exception:
        return mask_national_id(user.national_id_number)
