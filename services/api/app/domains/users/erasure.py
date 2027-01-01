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
from app.domains.loyalty.models import RiderOrder
from app.domains.loyalty.service import PARTY
from app.domains.notifications.models import PushToken
from app.domains.onboarding.models import DriverActivationCode, DriverApplication
from app.domains.ops import live
from app.domains.parties.models import Party, digits_of
from app.domains.partners.models import Partner
from app.domains.places.models import SavedPlace
from app.domains.promotions.models import Promotion
from app.domains.trips.models import Trip
from app.domains.users import service as users_service
from app.domains.users.models import DriverProfile, User
from app.domains.wallets.models import WalletLink
from app.redis_client import DRIVER_SEEN_KEY, get_redis

logger = logging.getLogger("goan.users.erasure")

ERASED_NAME = "Tài khoản đã xoá"
ERASED_PHONE = "xoa-"
ERASED_PARTY = "Tiệc"


def is_erased(user: User) -> bool:
    return user.phone.startswith(ERASED_PHONE)


async def _profile(db: AsyncSession, user: User) -> DriverProfile | None:
    return await db.scalar(select(DriverProfile).where(DriverProfile.user_id == user.id))


async def blockers(db: AsyncSession, user: User) -> list[str]:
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

    old_phone = user.phone
    user.phone = f"{ERASED_PHONE}{user.id.hex[:16]}"
    user.full_name = ERASED_NAME
    user.status = UserStatus.BANNED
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
        "inspection_due",
        "inspection_reminded",
        "emergency_name",
        "emergency_phone",
    ):
        setattr(user, field, None)
    from app.domains.company.marketing import consent

    for via in ("push", "email"):
        if getattr(user, f"offers_{via}"):
            consent.record(db, user, via, False, "erase", "Xoá tài khoản")

    profile = await _profile(db, user)
    if profile is not None:
        profile.license_number = ""
        profile.online_status = OnlineStatus.OFFLINE
        profile.active_qr_token = None
        redis = get_redis()
        await live.forget(redis, user.id)
        await redis.delete(users_service.LAST_FIX_KEY.format(driver_id=user.id))
        await redis.hdel(DRIVER_SEEN_KEY, str(user.id))  # type: ignore[misc]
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
    from app.domains.company.models import MarketingInbox, NoticeRead

    for model in (PushToken, SavedPlace, WalletLink, MarketingInbox, NoticeRead):
        await db.execute(delete(model).where(model.user_id == user.id))
    await db.execute(
        update(Partner).where(Partner.created_by_driver_id == user.id).values(active=False)
    )
    await db.execute(
        update(Promotion).where(Promotion.owner_user_id == user.id).values(is_active=False)
    )
    await db.execute(
        update(Trip)
        .where(Trip.rider_id == user.id)
        .values(
            passenger_name=None,
            passenger_phone=None,
            passenger_pin=None,
            key_spot=None,
            errand_note=None,
        )
    )
    parties = (
        select(Party.id)
        .join(RiderOrder, RiderOrder.id == Party.order_id)
        .where(RiderOrder.user_id == user.id)
    )
    await db.execute(
        update(Promotion)
        .where(
            Promotion.id.in_(
                select(RiderOrder.promotion_id).where(
                    RiderOrder.user_id == user.id, RiderOrder.kind == PARTY
                )
            )
        )
        .values(title=ERASED_PARTY)
        .execution_options(synchronize_session=False)
    )
    await db.execute(
        update(Party)
        .where(Party.id.in_(parties))
        .values(
            event_name=ERASED_PARTY,
            company_name=None,
            tax_code=None,
            address=None,
            contact=None,
            phone=None,
            email=None,
        )
        .execution_options(synchronize_session=False)
    )
    await db.execute(
        update(Party)
        .where(digits_of(Party.phone).in_((old_phone, f"84{old_phone[1:]}")))
        .values(contact=None, phone=None, email=None)
        .execution_options(synchronize_session=False)
    )
    from app.domains.company import files as company_files
    from app.domains.company.models import CompanyInvoice, CompanyLead

    leads = list(
        await db.scalars(
            select(CompanyLead).where(
                CompanyLead.source == "app",
                (CompanyLead.user_id == user.id) | (CompanyLead.phone == old_phone),
            )
        )
    )
    left_files = await company_files.drop_all(db, "driver", user.id)
    for lead in leads:
        lead.name = ERASED_NAME
        lead.contact = lead.phone = lead.address = lead.note = lead.user_id = None
        left_files += await company_files.drop_all(db, "lead", lead.id)

    mine = CompanyInvoice.buyer_user_id == user.id
    await db.execute(
        delete(CompanyInvoice).where(
            mine,
            CompanyInvoice.status.in_(("draft", "failed")),
            CompanyInvoice.maybe_sent.is_(False),
        )
    )
    await db.execute(update(CompanyInvoice).where(mine).values(buyer_email=None, buyer_phone=None))
    await db.commit()
    for path in left_files:
        path.unlink(missing_ok=True)

    from app.domains.onboarding.service import DOC_ROOT

    shutil.rmtree(DOC_ROOT / str(user.id), ignore_errors=True)
    log_event(
        logger, "account_erased", user_id=str(user.id), at=datetime.now(timezone.utc).isoformat()
    )
