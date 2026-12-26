"""Selfie ngẫu nhiên trong ca: đúng người đã đăng ký đang cầm máy hay không (SPEC 7.4).

- Chỉ gọi khi tài xế rảnh, KHÔNG BAO GIỜ gọi giữa chuyến: lúc đó họ đang cầm lái xe của khách.
- Máy chấm không khớp không tự khoá ai. Ảnh nhoè cũng làm tụt điểm dù đúng người. Quá số lần chụp
  lại thì ngừng nhận chuyến và nhân viên nhìn hai ảnh để quyết định.
- Máy không chấm được thì không tính là đạt: ảnh vẫn vào hàng chờ cho người xem.
- Ảnh khớp xoá ngay. Chỉ giữ ảnh đang chờ xem hoặc đã xác nhận gian lận.
"""

import contextlib
import logging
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
from app.core.exceptions import ConflictError
from app.core.logging import log_event
from app.core.timeutil import ensure_utc
from app.domains.fraud.models import FraudReviewQueue
from app.domains.notifications import service as notifications
from app.domains.users.models import DriverProfile
from app.integrations.face import UNAVAILABLE, get_face_matcher
from app.websocket.events import ServerEvent

logger = logging.getLogger("goan.fraud.selfie")

DOC_KIND = "selfie-check"


@dataclass(frozen=True)
class SelfieOutcome:
    status: str  # passed | retry | review (ngừng nhận chuyến) | manual (vẫn nhận chuyến)
    reason: str | None = None
    attempts_left: int | None = None


def _path(ref: str | None, driver_id: uuid.UUID) -> Path | None:
    """File thật của mã tham chiếu, chỉ trong thư mục của chính tài xế đó."""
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
    rows = (await db.execute(stmt)).scalars().all()
    return [r for r in rows if (r.details or {}).get("kind") == FraudType.DRIVER_SWAP.value]


async def is_blocked(db: AsyncSession, driver_id: uuid.UUID) -> bool:
    return any((r.details or {}).get("block_online") for r in await _pending(db, driver_id))


async def submit(
    db: AsyncSession, redis: Redis, profile: DriverProfile, file: UploadFile
) -> SelfieOutcome:
    from app.domains.onboarding.service import save_doc

    driver_id = profile.user_id
    if await is_blocked(db, driver_id):
        raise ConflictError("GoAn đang xem lại ảnh của bạn, chưa cần chụp thêm")
    if not is_due(profile):
        raise ConflictError("Hiện chưa tới lượt chụp selfie")

    ref, _ = await save_doc(driver_id, DOC_KIND, file)
    selfie = _path(ref, driver_id)
    reference = _path(profile.ekyc_selfie_reference_url, driver_id)
    try:
        if selfie is None or reference is None:
            outcome = await _to_staff(db, profile, ref, "no_reference")
        else:
            result = await get_face_matcher().compare(reference, selfie)
            if result.score is not None and result.score >= settings.FACE_MATCH_THRESHOLD:
                outcome = SelfieOutcome("passed")
            elif result.score is not None:
                outcome = await _mismatch(db, redis, profile, ref, result.score)
            elif result.on == "selfie" and result.problem:
                outcome = SelfieOutcome("retry", result.problem)
            else:
                outcome = await _to_staff(
                    db, profile, ref, "bad_reference" if result.on else UNAVAILABLE
                )
    except BaseException:
        _delete(ref, driver_id)
        raise

    if outcome.status in ("passed", "manual"):
        _reschedule(profile)
    await db.commit()
    if outcome.status in ("passed", "retry"):
        _delete(ref, driver_id)
    if outcome.status == "review":
        await _stop_shift(db, redis, profile)
    log_event(logger, "selfie_check", driver_id=str(driver_id), status=outcome.status)
    return outcome


def _reschedule(profile: DriverProfile, *, after: timedelta | None = None) -> None:
    from app.domains.users.service import next_selfie_check_at

    now = datetime.now(timezone.utc)
    profile.last_selfie_check_at = now
    profile.next_selfie_check_at = now + after if after else next_selfie_check_at(now)
    profile.selfie_requested_at = None
    profile.selfie_attempts = 0


async def _mismatch(
    db: AsyncSession, redis: Redis, profile: DriverProfile, ref: str, score: float
) -> SelfieOutcome:
    profile.selfie_attempts += 1
    left = settings.SELFIE_MAX_ATTEMPTS - profile.selfie_attempts
    if left > 0:
        return SelfieOutcome("retry", "mismatch", left)
    await _queue(
        db,
        profile,
        ref,
        reason=f"Selfie không khớp ảnh chân dung tại văn phòng sau {profile.selfie_attempts} lần chụp",
        score=0.9,
        block=True,
        match_score=round(score, 3),
        threshold=settings.FACE_MATCH_THRESHOLD,
    )
    profile.last_selfie_check_at = datetime.now(timezone.utc)
    profile.selfie_requested_at = None
    profile.selfie_attempts = 0
    return SelfieOutcome("review", "mismatch")


_STAFF_REASON = {
    "no_reference": "Tài xế chưa có ảnh chân dung gốc, máy không so được selfie",
    "bad_reference": "Ảnh chân dung gốc không rõ mặt, máy không so được selfie",
    UNAVAILABLE: "Bộ so khuôn mặt không chạy, cần xem selfie bằng mắt",
}


async def _to_staff(db: AsyncSession, profile: DriverProfile, ref: str, why: str) -> SelfieOutcome:
    """Lỗi phía GoAn chứ không phải tài xế: vẫn cho chạy, nhưng phải có người nhìn ảnh."""
    await _queue(db, profile, ref, reason=_STAFF_REASON[why], score=0.3, block=False)
    return SelfieOutcome("manual", why)


async def _queue(
    db: AsyncSession,
    profile: DriverProfile,
    ref: str,
    *,
    reason: str,
    score: float,
    block: bool,
    **evidence: float,
) -> None:
    """Mỗi tài xế chỉ có một mục đang chờ; lần sau thay ảnh mới hơn vào mục đó."""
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
        "selfie": ref,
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
    _delete(old.get("selfie"), profile.user_id)


async def _stop_shift(db: AsyncSession, redis: Redis, profile: DriverProfile) -> None:
    from app.domains.users.service import go_offline

    await db.refresh(profile)
    if profile.online_status is OnlineStatus.ONLINE:
        await go_offline(db, redis, profile)


async def settle(db: AsyncSession, item: FraudReviewQueue, *, confirmed: bool) -> None:
    """Dọn phần selfie sau khi nhân viên quyết định. Người gọi tự commit."""
    details = dict(item.details or {})
    if details.get("kind") != FraudType.DRIVER_SWAP.value:
        return
    details["block_online"] = False
    if not confirmed:
        _delete(details.pop("selfie", None), item.driver_id)
        details.pop("reference", None)
        profile = await db.scalar(
            select(DriverProfile).where(DriverProfile.user_id == item.driver_id)
        )
        if profile is not None:
            # Người có nét mặt máy hay chấm nhầm mà cứ nửa tiếng lại bị dừng thì không chạy nổi.
            _reschedule(profile, after=timedelta(hours=settings.SELFIE_AFTER_CLEAR_HOURS))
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
    """Gọi selfie khi tới giờ, tắt ca người không trả lời. Trả số tài xế vừa được xử lý."""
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
        await db.refresh(profile)  # vừa nhận chuyến trong lúc quét thì phải thấy
        requested = profile.selfie_requested_at
        if profile.online_status is OnlineStatus.ON_TRIP:
            if requested is not None:
                # Nhận chuyến trước khi kịp chụp: tính giờ lại từ lúc trả khách xong.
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


async def purge_evidence(db: AsyncSession) -> int:
    """Xoá ảnh của vụ đã xác nhận quá hạn lưu; giữ lại dòng quyết định."""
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
    count = 0
    for item in rows:
        details = dict(item.details or {})
        if not details.get("selfie"):
            continue
        _delete(details.pop("selfie"), item.driver_id)
        details.pop("reference", None)
        item.details = details
        count += 1
    await db.commit()
    return count
