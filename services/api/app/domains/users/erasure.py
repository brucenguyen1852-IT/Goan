"""Xoá tài khoản theo yêu cầu của chủ tài khoản: gỡ danh tính, giữ sổ sách.

Không xoá dòng `users`: chuyến đi, thanh toán và ký quỹ trỏ tới nó và phải giữ theo luật kế toán. Mọi
thứ cho biết người đó là ai thì xoá hẳn, nên không khôi phục được.
"""

import logging
import shutil
from datetime import datetime, timezone

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import (
    TERMINAL_TRIP_STATUSES,
    FraudReviewStatus,
    OnlineStatus,
    UserRole,
    UserStatus,
)
from app.core.exceptions import ConflictError
from app.core.logging import log_event
from app.domains.fraud.models import FraudReviewQueue
from app.domains.notifications.models import PushToken
from app.domains.onboarding.models import DriverActivationCode, DriverApplication
from app.domains.partners.models import Partner
from app.domains.places.models import SavedPlace
from app.domains.promotions.models import Promotion
from app.domains.trips.models import Trip
from app.domains.users.models import DriverProfile, User
from app.domains.wallets.models import WalletLink

logger = logging.getLogger("goan.users.erasure")

ERASED_NAME = "Tài khoản đã xoá"
ERASED_PHONE = "xoa-"


def is_erased(user: User) -> bool:
    return user.phone.startswith(ERASED_PHONE)


async def _profile(db: AsyncSession, user: User) -> DriverProfile | None:
    return await db.scalar(select(DriverProfile).where(DriverProfile.user_id == user.id))


async def blockers(db: AsyncSession, user: User) -> list[str]:
    """Việc phải xong trước. Xoá khi còn nợ nần là không ai biết trả tiền cho ai nữa."""
    found = []
    running = await db.scalar(
        select(func.count())
        .select_from(Trip)
        .where(
            (Trip.rider_id == user.id) | (Trip.driver_id == user.id),
            Trip.status.not_in(TERMINAL_TRIP_STATUSES),
        )
    )
    if running:
        found.append("còn chuyến chưa kết thúc")
    profile = await _profile(db, user)
    if user.role is UserRole.DRIVER and profile is not None:
        from app.domains.payments.service import driver_balance

        balance = await driver_balance(db, user.id)
        if balance > 0:
            found.append("ví tài xế còn tiền chưa trả")
        elif balance < 0:
            found.append("tài xế còn nợ hoa hồng")
        if profile.escrow_balance > 0:
            found.append("chưa hoàn ký quỹ")
    reviewing = await db.scalar(
        select(func.count())
        .select_from(FraudReviewQueue)
        .where(
            FraudReviewQueue.driver_id == user.id,
            FraudReviewQueue.status == FraudReviewStatus.PENDING,
        )
    )
    if reviewing:
        found.append("còn mục kiểm soát gian lận đang chờ xem")
    return found


async def erase(db: AsyncSession, user: User) -> None:
    if is_erased(user):
        raise ConflictError("Tài khoản này đã xoá trước đó")
    left = await blockers(db, user)
    if left:
        raise ConflictError("Chưa xoá được: " + "; ".join(left))

    user.phone = f"{ERASED_PHONE}{user.id.hex[:16]}"
    user.full_name = ERASED_NAME
    user.status = UserStatus.BANNED  # token còn sống cũng không dùng được nữa
    user.phone_verified = False
    user.national_id_verified = False
    for field in (
        "national_id_number",
        "email",
        "login_email",
        "avatar_url",
        "vehicle_model",
        "vehicle_plate",
        "vehicle_gearbox",
        "emergency_name",
        "emergency_phone",
    ):
        setattr(user, field, None)

    profile = await _profile(db, user)
    if profile is not None:
        profile.license_number = ""
        profile.online_status = OnlineStatus.OFFLINE
        profile.active_qr_token = None
        for field in (
            "ekyc_selfie_reference_url",
            "current_lat",
            "current_lng",
            "bank_bin",
            "bank_account_no",
            "bank_account_name",
        ):
            setattr(profile, field, None)
    application = await db.scalar(
        select(DriverApplication.id).where(DriverApplication.user_id == user.id)
    )
    if application is not None:
        await db.execute(
            delete(DriverActivationCode).where(DriverActivationCode.application_id == application)
        )
        await db.execute(delete(DriverApplication).where(DriverApplication.id == application))
    for model in (PushToken, SavedPlace, WalletLink):
        await db.execute(delete(model).where(model.user_id == user.id))
    await db.execute(
        update(Partner).where(Partner.created_by_driver_id == user.id).values(active=False)
    )
    # Mã giới thiệu và voucher còn đứng tên người đã xoá thì không ai được dùng nữa.
    await db.execute(
        update(Promotion).where(Promotion.owner_user_id == user.id).values(is_active=False)
    )
    await db.execute(
        update(Trip)
        .where(Trip.rider_id == user.id)
        .values(passenger_name=None, passenger_phone=None, passenger_pin=None)
    )
    await db.commit()

    from app.domains.onboarding.service import DOC_ROOT

    # Sau commit: xoá ảnh trước mà ghi DB hỏng thì hồ sơ còn sống lại mất giấy tờ.
    shutil.rmtree(DOC_ROOT / str(user.id), ignore_errors=True)
    log_event(
        logger, "account_erased", user_id=str(user.id), at=datetime.now(timezone.utc).isoformat()
    )
