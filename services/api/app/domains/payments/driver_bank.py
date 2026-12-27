"""Tài khoản ngân hàng của tài xế và mã VietQR để khách trả cước.

Tiền đi thẳng từ khách sang tài xế, GoAn không giữ và không biết tiền đã về hay chưa: mã chỉ điền
sẵn số tiền cho khỏi gõ nhầm, tài xế vẫn là người nhìn điện thoại xác nhận.
"""

import logging
import re
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core import alerts
from app.core.constants import SETTLED_TRIP_STATUSES
from app.core.exceptions import AppError, ConflictError
from app.core.logging import log_event
from app.core.money import vnd
from app.core.timeutil import ensure_utc
from app.database import get_db
from app.deps import get_current_user, get_driver_profile
from app.domains.contracts.service import fold_name
from app.domains.payments.banks import BANKS, qr_png_data_uri, vietqr_payload
from app.domains.trips import service as trips_service
from app.domains.trips.models import Trip
from app.domains.users import repository as users_repo
from app.domains.users.models import DriverProfile, User

logger = logging.getLogger("goan.payments")

router = APIRouter(tags=["payments"])

# Mã trả cước chỉ mở trong lúc hai bên còn đứng cạnh nhau (dư ra cho lúc mất sóng). Để mãi thì khách
# giữ được số tài khoản và tên thật của mọi tài xế từng gặp.
TRANSFER_VISIBLE = timedelta(hours=12)


class Bank(BaseModel):
    bin: str
    name: str


class BankAccountOut(BaseModel):
    bank_bin: str | None = None
    bank_name: str | None = None
    account_no: str | None = None
    account_name: str | None = None
    # Tên chủ tài khoản có khớp tên tài xế không. Khác tên thì khách dễ ngại chuyển.
    name_matches: bool = True
    banks: list[Bank]


class BankAccountIn(BaseModel):
    bank_bin: str = Field(pattern=r"^\d{6}$")
    account_no: str = Field(min_length=5, max_length=30)
    account_name: str = Field(min_length=3, max_length=80)


class TripTransferOut(BaseModel):
    """`available=False`: tài xế chưa thêm tài khoản, hoặc chuyến không ở lúc trả tiền."""

    available: bool = False
    amount: Decimal | None = None
    bank_name: str | None = None
    account_no: str | None = None
    account_name: str | None = None
    note: str | None = None
    qr_image: str | None = None  # data URI, app hiện thẳng không cần tải thêm


def _out(profile: DriverProfile) -> BankAccountOut:
    name = profile.bank_account_name
    return BankAccountOut(
        bank_bin=profile.bank_bin,
        bank_name=BANKS.get(profile.bank_bin or ""),
        account_no=profile.bank_account_no,
        account_name=name,
        name_matches=name is None or fold_name(name) == fold_name(profile.user.full_name),
        banks=[Bank(bin=b, name=n) for b, n in BANKS.items()],
    )


def has_account(profile: DriverProfile) -> bool:
    return bool(profile.bank_bin and profile.bank_account_no and profile.bank_account_name)


@router.get("/drivers/me/bank-account", response_model=BankAccountOut)
async def my_bank_account(profile: DriverProfile = Depends(get_driver_profile)) -> BankAccountOut:
    return _out(profile)


@router.put("/drivers/me/bank-account", response_model=BankAccountOut)
async def set_bank_account(
    payload: BankAccountIn,
    profile: DriverProfile = Depends(get_driver_profile),
    db: AsyncSession = Depends(get_db),
) -> BankAccountOut:
    if payload.bank_bin not in BANKS:
        raise AppError("Ngân hàng này chưa nhận chuyển khoản qua VietQR")
    # Người gõ hay chép kèm khoảng trắng, dấu chấm. Tài khoản số đẹp, tài khoản ảo có chữ cái.
    account_no = re.sub(r"[\s.\-]", "", payload.account_no).upper()
    if not re.fullmatch(r"[0-9A-Z]{5,19}", account_no):
        raise AppError("Số tài khoản gồm 5 đến 19 chữ số hoặc chữ cái")
    # Tên trên tài khoản ngân hàng luôn viết hoa không dấu.
    account_name = fold_name(payload.account_name).upper()
    if not re.fullmatch(r"[A-Z][A-Z ]{2,}", account_name):
        raise AppError("Tên chủ tài khoản chỉ gồm chữ cái, như in trên app ngân hàng")
    changed = has_account(profile)
    profile.bank_bin = payload.bank_bin
    profile.bank_account_no = account_no
    profile.bank_account_name = account_name
    await db.commit()
    log_event(logger, "driver_bank_account_set", driver_id=str(profile.user_id), changed=changed)
    if changed:
        from app.domains.notifications import service as notifications

        await notifications.push_soon(
            db,
            profile.user_id,
            title="Đã đổi tài khoản nhận tiền",
            body="Không phải bạn đổi? Mở mục Tài khoản nhận tiền để kiểm tra ngay.",
            data={"type": "security"},
        )
    return _out(profile)


@router.delete("/drivers/me/bank-account", response_model=BankAccountOut)
async def delete_bank_account(
    profile: DriverProfile = Depends(get_driver_profile), db: AsyncSession = Depends(get_db)
) -> BankAccountOut:
    profile.bank_bin = profile.bank_account_no = profile.bank_account_name = None
    await db.commit()
    return _out(profile)


async def withdraw_to_bank(db: AsyncSession, user: User, amount: Decimal) -> None:
    """Rút tiền: trừ ví rồi mở phiếu cho kế toán chuyển khoản tay (chưa có cổng chi tự động).

    Trước đây lệnh rút chỉ trừ số dư, không màn hình nào trong Console báo có người cần được chuyển.
    """
    from app.domains.payments import service as payments_service
    from app.domains.support import service as support_service
    from app.domains.support.constants import TicketCategory

    profile = await users_repo.get_driver_profile_by_user(db, user.id)
    if profile is None or not has_account(profile):
        raise ConflictError("Thêm tài khoản nhận tiền trước khi rút")
    await payments_service.withdraw(db, user.id, amount)
    money = f"{int(vnd(amount)):,}".replace(",", ".")
    try:
        await support_service.create_ticket(
            db,
            user=user,
            subject=f"Rút tiền {money}đ",
            category=TicketCategory.PAYMENT,
            body=f"Chuyển {money}đ tới {BANKS.get(profile.bank_bin or '', profile.bank_bin)}, "
            f"số {profile.bank_account_no}, chủ tài khoản {profile.bank_account_name}.",
        )
        await db.commit()
    except (
        Exception
    ) as exc:  # pragma: no cover - phòng thủ: ví đã trừ, đừng báo lỗi để tài xế rút lần nữa
        await db.rollback()
        alerts.report(exc, "rút tiền: ví đã trừ nhưng chưa mở được phiếu chuyển khoản")
        logger.exception("withdraw_ticket_failed driver_id=%s", user.id)


def _still_paying(trip: Trip) -> bool:
    if trip.status not in SETTLED_TRIP_STATUSES or trip.completed_at is None:
        return False
    return datetime.now(timezone.utc) - ensure_utc(trip.completed_at) <= TRANSFER_VISIBLE


@router.get("/trips/{trip_id}/transfer", response_model=TripTransferOut)
async def trip_transfer(
    trip_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TripTransferOut:
    """Mã chuyển khoản trả cước cho tài xế, có sẵn số tiền. Khách và tài xế của chuyến thấy như nhau."""
    trip = await trips_service.get_trip_for_user(db, trip_id, user)
    if settings.PAYMENT_MODE != "cash_to_driver" or trip.driver_id is None:
        return TripTransferOut()
    if not _still_paying(trip) or trip.final_fare is None:
        return TripTransferOut()
    amount = vnd(trip.final_fare - (trip.discount_amount or Decimal("0")))
    profile = await users_repo.get_driver_profile_by_user(db, trip.driver_id)
    if profile is None or not has_account(profile) or amount <= 0:
        return TripTransferOut()
    assert profile.bank_bin and profile.bank_account_no
    note = f"GoAn chuyen {trip.id.hex[:6].upper()}"
    return TripTransferOut(
        available=True,
        amount=amount,
        bank_name=BANKS.get(profile.bank_bin, profile.bank_bin),
        account_no=profile.bank_account_no,
        account_name=profile.bank_account_name,
        note=note,
        qr_image=qr_png_data_uri(
            vietqr_payload(profile.bank_bin, profile.bank_account_no, amount, note)
        ),
    )
