"""Bề mặt tài xế của chống gian lận: xem quyết định xử lý và khiếu nại (PRD 2.2 "Hỗ trợ")."""

import uuid
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import ConflictError, NotFoundError
from app.database import get_db
from app.deps import get_current_driver, get_driver_profile
from app.domains.fraud.models import FraudIncident
from app.domains.users.models import DriverProfile, User

router = APIRouter(prefix="/violations", tags=["violations"])

TYPE_LABEL = {
    "ghost_trip": "Kết thúc chuyến khi khách chưa quét QR",
    "route_deviation": "Chạy vòng xa hơn lộ trình hợp lý",
    "off_app_payment": "Đưa khách đi riêng hoặc thu tiền ngoài ứng dụng",
    "driver_swap": "Ảnh chân dung không khớp hồ sơ (người khác lái)",
    "gps_spoofing": "Dùng phần mềm giả lập vị trí",
    "collusion": "Tạo chuyến giả cùng khách quen để nhận thưởng",
    "cancel_abuse": "Nhận chuyến rồi huỷ nhiều lần",
    "promo_abuse": "Lạm dụng mã khuyến mãi, mã giới thiệu",
}
SEVERITY_LABEL = {"warning": "Cảnh cáo", "account_locked": "Khoá tài khoản"}


class ViolationOut(BaseModel):
    id: uuid.UUID
    trip_id: uuid.UUID | None
    type: str
    title: str
    severity: str
    severity_label: str
    penalty_amount: Decimal
    created_at: datetime
    appeal_status: str | None  # None | "submitted"
    appeal_ticket_code: str | None


class ViolationsOut(BaseModel):
    strikes: int
    lock_threshold: int
    items: list[ViolationOut]


class AppealRequest(BaseModel):
    reason: str = Field(min_length=10, max_length=2000)


def _out(i: FraudIncident) -> ViolationOut:
    appeal = (i.details or {}).get("appeal") or {}
    return ViolationOut(
        id=i.id,
        trip_id=i.trip_id,
        type=i.fraud_type.value,
        title=TYPE_LABEL.get(i.fraud_type.value, i.fraud_type.value),
        severity=i.severity.value,
        severity_label=SEVERITY_LABEL.get(i.severity.value, i.severity.value),
        penalty_amount=i.penalty_amount,
        created_at=i.created_at,
        appeal_status="submitted" if appeal else None,
        appeal_ticket_code=appeal.get("ticket_code"),
    )


@router.get("/me", response_model=ViolationsOut)
async def my_violations(
    driver: User = Depends(get_current_driver),
    profile: DriverProfile = Depends(get_driver_profile),
    db: AsyncSession = Depends(get_db),
) -> ViolationsOut:
    """Vi phạm đã ghi nhận của tài xế: loại, mức xử lý, tiền phạt, trạng thái khiếu nại."""
    stmt = (
        select(FraudIncident)
        .where(FraudIncident.driver_id == driver.id)
        .order_by(FraudIncident.created_at.desc())
        .limit(100)
    )
    rows = (await db.execute(stmt)).scalars().all()
    return ViolationsOut(
        strikes=profile.fraud_strikes,
        lock_threshold=settings.FRAUD_STRIKE_LOCK_THRESHOLD,
        items=[_out(r) for r in rows],
    )


@router.post("/{incident_id}/appeal", response_model=ViolationOut)
async def appeal_violation(
    incident_id: uuid.UUID,
    payload: AppealRequest,
    driver: User = Depends(get_current_driver),
    db: AsyncSession = Depends(get_db),
) -> ViolationOut:
    """Khiếu nại một quyết định: mở ticket CSKH nhóm rủi ro, ưu tiên cao, gắn chuyến liên quan."""
    from app.domains.support import service as support_service
    from app.domains.support.constants import TicketCategory, TicketPriority

    incident = await db.get(FraudIncident, incident_id)
    if incident is None or incident.driver_id != driver.id:
        raise NotFoundError("Không tìm thấy vi phạm")
    if (incident.details or {}).get("appeal"):
        raise ConflictError("Vi phạm này đã được khiếu nại, CSKH đang xử lý")

    title = TYPE_LABEL.get(incident.fraud_type.value, incident.fraud_type.value)
    ticket = await support_service.create_ticket(
        db,
        user=driver,
        subject=f"Khiếu nại vi phạm: {title}",
        category=TicketCategory.FRAUD,
        priority=TicketPriority.HIGH,
        trip_id=incident.trip_id,
        body=payload.reason.strip(),
    )
    # Gán dict mới (không sửa tại chỗ) để SQLAlchemy nhận ra cột JSON đã đổi.
    incident.details = {
        **(incident.details or {}),
        "appeal": {
            "ticket_id": str(ticket.id),
            "ticket_code": ticket.code,
            "reason": payload.reason.strip(),
            "submitted_at": datetime.now(timezone.utc).isoformat(),
        },
    }
    await db.commit()
    await db.refresh(incident)
    return _out(incident)
