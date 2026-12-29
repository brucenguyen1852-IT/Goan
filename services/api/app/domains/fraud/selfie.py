import contextlib
import logging
import secrets
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import UploadFile
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import FraudReviewStatus, FraudType, OnlineStatus
from app.core.exceptions import AppError, ConflictError
from app.core.logging import log_event
from app.core.timeutil import ensure_utc
from app.domains.fraud.models import FraudReviewQueue
from app.domains.notifications import service as notifications
from app.domains.users import repository as users_repo
from app.domains.users.models import DriverProfile
from app.integrations.face import UNAVAILABLE, FaceResult, get_face_matcher
from app.websocket.events import ServerEvent

logger = logging.getLogger("goan.fraud.selfie")

DOC_KIND = "selfie-check"
TURN_KIND = "selfie-turn"
CHALLENGE_KEY = "selfie:turn:{driver_id}"
DOUBT_KEY = "selfie:doubt:{driver_id}"
DOUBT_TTL = 3600
STRAY_PHOTO_HOURS = 24
PHOTO_KEYS = ("selfie", "selfie_turned")


@dataclass(frozen=True)
class SelfieOutcome:
    status: str
    reason: str | None = None
    attempts_left: int | None = None


def _path(ref: str | None, driver_id: uuid.UUID) -> Path | None:
    from app.domains.onboarding.service import DOC_ROOT

    prefix = f"private://driver-docs/{driver_id}/"
    if not ref or not ref.startswith(prefix):
        return None
    name = ref.removeprefix(prefix)
    if "/" in name or ".." in name:
        return None
    path = DOC_ROOT / str(driver_id) / name
    return path if path.is_file() else None


def _delete(ref: str | None, driver_id: uuid.UUID) -> None:
    path = _path(ref, driver_id)
    if path is not None:
        with contextlib.suppress(OSError):
            path.unlink()


def is_due(profile: DriverProfile, now: datetime | None = None) -> bool:
    if profile.selfie_requested_at is not None:
        return True
    due = profile.next_selfie_check_at
    return due is not None and ensure_utc(due) <= (now or datetime.now(timezone.utc))


async def _pending(db: AsyncSession, driver_id: uuid.UUID | None = None) -> list[FraudReviewQueue]:
    stmt = select(FraudReviewQueue).where(FraudReviewQueue.status == FraudReviewStatus.PENDING)
    if driver_id is not None:
        stmt = stmt.where(FraudReviewQueue.driver_id == driver_id)
    stmt = stmt.execution_options(populate_existing=True)
    rows = (await db.execute(stmt)).scalars().all()
    return [r for r in rows if (r.details or {}).get("kind") == FraudType.DRIVER_SWAP.value]


async def is_blocked(db: AsyncSession, driver_id: uuid.UUID) -> bool:
    return any((r.details or {}).get("block_online") for r in await _pending(db, driver_id))


async def _assert_open(db: AsyncSession, profile: DriverProfile) -> None:
    if await is_blocked(db, profile.user_id):
        raise ConflictError("GoAn đang xem lại ảnh của bạn, chưa cần chụp thêm")
    if not is_due(profile):
        raise ConflictError("Hiện chưa tới lượt chụp selfie")


async def challenge(db: AsyncSession, redis: Redis, profile: DriverProfile) -> str:
    await _assert_open(db, profile)
    key = CHALLENGE_KEY.format(driver_id=profile.user_id)
    ttl = settings.SELFIE_CHALLENGE_SECONDS
    await redis.set(key, secrets.choice(("left", "right")), nx=True, ex=ttl)
    await redis.expire(key, ttl)
    turn = await redis.get(key)
    return turn.decode() if isinstance(turn, bytes) else str(turn)


def _judge(result: FaceResult) -> str:
    if result.score is None or result.same is None or result.live is None:
        return UNAVAILABLE
    if (
        result.score < settings.FACE_MATCH_THRESHOLD
        or result.same < settings.FACE_SAME_PERSON_THRESHOLD
    ):
        return "mismatch"
    if result.live < settings.FACE_LIVE_THRESHOLD:
        return "not_live"
    return "passed" if result.right_way else "wrong_way"


async def submit(
    db: AsyncSession,
    redis: Redis,
    profile: DriverProfile,
    file: UploadFile,
    turned: UploadFile | None,
) -> SelfieOutcome:
    from app.domains.onboarding.service import save_doc

    driver_id = profile.user_id
    await _assert_open(db, profile)
    if turned is None:
        raise AppError("App đang là bản cũ. Đóng hẳn app rồi mở lại để cập nhật, sau đó chụp lại")
    turn = await redis.getdel(CHALLENGE_KEY.format(driver_id=driver_id))
    if turn is None:
        raise ConflictError("Lượt chụp đã quá giờ, bấm chụp lại nhé")
    turn = turn.decode() if isinstance(turn, bytes) else str(turn)

    ref, _ = await save_doc(driver_id, DOC_KIND, file)
    try:
        side_ref, _ = await save_doc(driver_id, TURN_KIND, turned)
    except BaseException:
        _delete(ref, driver_id)
        raise
    photos = (ref, side_ref)
    selfie = _path(ref, driver_id)
    side = _path(side_ref, driver_id)
    reference = _path(profile.ekyc_selfie_reference_url, driver_id)
    try:
        if selfie is None or side is None or reference is None:
            outcome = await _to_staff(db, profile, photos, "no_reference")
        else:
            result = await get_face_matcher().compare(reference, selfie, side, turn)
            profile = await users_repo.lock_driver_profile(db, driver_id) or profile
            await _assert_open(db, profile)
            verdict = _judge(result)
            if verdict == "passed":
                outcome = SelfieOutcome("passed")
            elif verdict != UNAVAILABLE:
                outcome = await _strike(db, redis, profile, photos, verdict, result)
            elif result.on in ("selfie", "turned") and result.problem:
                outcome = SelfieOutcome("retry", result.problem)
            else:
                outcome = await _to_staff(
                    db, profile, photos, "bad_reference" if result.on else UNAVAILABLE
                )
    except BaseException:
        for photo in photos:
            _delete(photo, driver_id)
        raise

    if outcome.status in ("passed", "manual"):
        _reschedule(profile)
    if outcome.status == "passed":
        profile.selfie_attempts = 0
    await db.commit()
    if outcome.status != "retry":
        await redis.delete(DOUBT_KEY.format(driver_id=driver_id))
    if outcome.status in ("passed", "retry"):
        for photo in photos:
            _delete(photo, driver_id)
    if outcome.status == "review":
        await _stop_shift(db, redis, profile)
    log_event(
        logger,
        "selfie_check",
        driver_id=str(driver_id),
        status=outcome.status,
        reason=outcome.reason,
    )
    return outcome


def _reschedule(profile: DriverProfile, *, after: timedelta | None = None) -> None:
    from app.domains.users.service import next_selfie_check_at

    now = datetime.now(timezone.utc)
    profile.last_selfie_check_at = now
    profile.next_selfie_check_at = now + after if after else next_selfie_check_at(now)
    profile.selfie_requested_at = None


async def _strike(
    db: AsyncSession,
    redis: Redis,
    profile: DriverProfile,
    photos: tuple[str, str],
    why: str,
    result: FaceResult,
) -> SelfieOutcome:
    if why == "mismatch":
        profile.selfie_attempts += 1
        used = profile.selfie_attempts
    else:
        key = DOUBT_KEY.format(driver_id=profile.user_id)
        used = await redis.incr(key)
        await redis.expire(key, DOUBT_TTL)
    left = settings.SELFIE_MAX_ATTEMPTS - used
    if left > 0:
        return SelfieOutcome("retry", why, left)
    if why != "mismatch":
        return await _to_staff(
            db,
            profile,
            photos,
            why,
            live_score=round(result.live or 0, 3),
            mismatches=profile.selfie_attempts,
        )
    await _queue(
        db,
        profile,
        photos,
        reason=f"Selfie không khớp ảnh chân dung tại văn phòng sau {profile.selfie_attempts} lần chụp",
        score=0.9,
        block=True,
        match_score=round(result.score or 0, 3),
        threshold=settings.FACE_MATCH_THRESHOLD,
        same_score=round(result.same or 0, 3),
        live_score=round(result.live or 0, 3),
    )
    profile.last_selfie_check_at = datetime.now(timezone.utc)
    profile.selfie_requested_at = None
    profile.selfie_attempts = 0
    return SelfieOutcome("review", why)


_STAFF_REASON = {
    "not_live": "Selfie giống ảnh chụp lại từ giấy hoặc màn hình, cần xem kỹ hai ảnh",
    "wrong_way": "Tài xế khớp mặt nhưng quay đầu ngược hướng app yêu cầu",
    "no_reference": "Tài xế chưa có ảnh chân dung gốc, máy không so được selfie",
    "bad_reference": "Ảnh chân dung gốc không rõ mặt, máy không so được selfie",
    UNAVAILABLE: "Bộ so khuôn mặt không chạy, cần xem selfie bằng mắt",
}


async def _to_staff(
    db: AsyncSession, profile: DriverProfile, photos: tuple[str, str], why: str, **evidence: float
) -> SelfieOutcome:
    await _queue(
        db,
        profile,
        photos,
        reason=_STAFF_REASON[why],
        score=0.7 if why == "not_live" else 0.3,
        block=False,
        **evidence,
    )
    return SelfieOutcome("manual", why)


async def _queue(
    db: AsyncSession,
    profile: DriverProfile,
    photos: tuple[str, str],
    *,
    reason: str,
    score: float,
    block: bool,
    **evidence: float,
) -> None:
    rows = await _pending(db, profile.user_id)
    item = rows[0] if rows else None
    old = dict(item.details or {}) if item else {}
    details: dict = {
        "kind": FraudType.DRIVER_SWAP.value,
        "trip_id": None,
        "trip_ids": [],
        "occurrences": int(old.get("occurrences", 0)) + 1,
        "hold_payout": block,
        "block_online": block,
        **dict(zip(PHOTO_KEYS, photos, strict=True)),
        "reference": profile.ekyc_selfie_reference_url,
        **evidence,
    }
    if item is None:
        db.add(
            FraudReviewQueue(
                driver_id=profile.user_id, reason=reason, signal_score=score, details=details
            )
        )
    else:
        item.reason, item.signal_score, item.details = reason, score, details
    await db.flush()
    for key in PHOTO_KEYS:
        _delete(old.get(key), profile.user_id)


async def _stop_shift(db: AsyncSession, redis: Redis, profile: DriverProfile) -> None:
    from app.domains.users.service import go_offline

    await db.flush()
    await users_repo.lock_driver_profile(db, profile.user_id)
    if profile.online_status is OnlineStatus.ONLINE:
        await go_offline(db, redis, profile)
    else:
        await db.commit()


async def lock_item(db: AsyncSession, item_id: uuid.UUID) -> FraudReviewQueue | None:
    item = await db.get(FraudReviewQueue, item_id)
    if item is None:
        return None
    await users_repo.lock_driver_profile(db, item.driver_id)
    return await db.get(FraudReviewQueue, item_id, with_for_update=True, populate_existing=True)


async def settle(db: AsyncSession, item: FraudReviewQueue, *, confirmed: bool) -> None:
    details = dict(item.details or {})
    if details.get("kind") != FraudType.DRIVER_SWAP.value:
        return
    details["block_online"] = False
    if not confirmed:
        for key in PHOTO_KEYS:
            _delete(details.pop(key, None), item.driver_id)
        details.pop("reference", None)
        profile = await db.scalar(
            select(DriverProfile).where(DriverProfile.user_id == item.driver_id)
        )
        if profile is not None:
            _reschedule(profile, after=timedelta(hours=settings.SELFIE_AFTER_CLEAR_HOURS))
            profile.selfie_attempts = 0
    item.details = details


async def tell_cleared(db: AsyncSession, driver_id: uuid.UUID) -> None:
    await notifications.push_soon(
        db,
        driver_id,
        title="Đã xem xong ảnh của bạn",
        body="GoAn xác nhận đúng là bạn. Mở app và bật nhận chuyến lại nhé.",
        data={"type": "selfie_cleared"},
    )


async def sweep(db: AsyncSession, redis: Redis) -> int:
    now = datetime.now(timezone.utc)
    deadline = timedelta(minutes=settings.SELFIE_RESPONSE_MINUTES)
    blocked = {r.driver_id for r in await _pending(db) if (r.details or {}).get("block_online")}
    rows = (
        (
            await db.execute(
                select(DriverProfile).where(
                    DriverProfile.online_status.in_((OnlineStatus.ONLINE, OnlineStatus.ON_TRIP))
                )
            )
        )
        .scalars()
        .all()
    )
    count = 0
    for profile in rows:
        if profile.user_id not in blocked and not is_due(profile, now):
            continue
        await db.refresh(profile)
        requested = profile.selfie_requested_at
        if profile.online_status is OnlineStatus.ON_TRIP:
            if requested is not None:
                profile.selfie_requested_at = None
                await db.commit()
            continue
        if profile.online_status is not OnlineStatus.ONLINE:
            continue
        if profile.user_id in blocked:
            await _stop_shift(db, redis, profile)
        elif requested is None:
            if not is_due(profile, now):
                continue
            profile.selfie_requested_at = now
            await db.commit()
            await notifications.notify_user(profile.user_id, ServerEvent.SELFIE_CHECK_REQUIRED)
            await notifications.push_soon(
                db,
                profile.user_id,
                title="Chụp selfie xác minh",
                body=f"Mở app và chụp trong {settings.SELFIE_RESPONSE_MINUTES} phút để tiếp tục nhận chuyến.",
                data={"type": "selfie_check"},
            )
        elif now - ensure_utc(requested) >= deadline:
            await _stop_shift(db, redis, profile)
            await notifications.push_soon(
                db,
                profile.user_id,
                title="Đã tắt nhận chuyến",
                body="Bạn chưa chụp selfie xác minh. Chụp xong là bật lại được ngay.",
                data={"type": "selfie_check"},
            )
        else:
            continue
        count += 1
    return count


async def _drop_strays(db: AsyncSession) -> int:
    from app.domains.onboarding.service import DOC_ROOT

    kept: set[str] = set()
    for details in (await db.scalars(select(FraudReviewQueue.details))).all():
        kept |= {str((details or {}).get(key)).rsplit("/", 1)[-1] for key in PHOTO_KEYS}
    limit = time.time() - STRAY_PHOTO_HOURS * 3600
    count = 0
    for kind in (DOC_KIND, TURN_KIND):
        for path in DOC_ROOT.glob(f"*/{kind}-*"):
            with contextlib.suppress(OSError):
                if path.name not in kept and path.stat().st_mtime < limit:
                    path.unlink()
                    count += 1
    return count


async def purge_evidence(db: AsyncSession) -> int:
    before = datetime.now(timezone.utc) - timedelta(days=settings.SELFIE_EVIDENCE_DAYS)
    rows = (
        (
            await db.execute(
                select(FraudReviewQueue).where(
                    FraudReviewQueue.status != FraudReviewStatus.PENDING,
                    FraudReviewQueue.reviewed_at < before,
                )
            )
        )
        .scalars()
        .all()
    )
    count = await _drop_strays(db)
    for item in rows:
        details = dict(item.details or {})
        if not details.get("selfie"):
            continue
        for key in PHOTO_KEYS:
            _delete(details.pop(key, None), item.driver_id)
        details.pop("reference", None)
        item.details = details
        count += 1
    await db.commit()
    return count
