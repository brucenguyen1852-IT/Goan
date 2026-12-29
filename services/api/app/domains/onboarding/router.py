import re
import secrets
import uuid
from datetime import date, datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import ConflictError, NotFoundError
from app.core.pii import mask_phone
from app.database import get_db
from app.deps import get_current_driver, require_permission
from app.domains.iam import service as iam_service
from app.domains.iam.models import StaffUser
from app.domains.notifications import service as notifications
from app.domains.onboarding import service
from app.domains.onboarding.models import DriverActivationCode, DriverApplication
from app.domains.users.models import User
from app.domains.users.search import like_text, user_matches
from app.websocket.events import ServerEvent

router = APIRouter(prefix="/drivers/me", tags=["onboarding"])
ops_router = APIRouter(prefix="/ops/driver-applications", tags=["ops-onboarding"])
public_router = APIRouter(prefix="/public", tags=["public"])


def _clean_cccd(v: str) -> str:
    v = re.sub(r"\s", "", v)
    if not re.fullmatch(r"\d{12}", v):
        raise ValueError("CCCD gồm đúng 12 chữ số")
    return v


def _clean_class(v: str) -> str:
    v = v.upper().strip()
    if v not in service.LICENSE_CLASSES:
        raise ValueError("Hạng GPLX không hợp lệ")
    return v


class ScanIn(BaseModel):
    """Phần app đọc được từ ảnh giấy tờ, chỉ để nhân viên biết chỗ nào cần xem kỹ."""

    fields: list[
        Literal[
            "full_name",
            "national_id",
            "date_of_birth",
            "address",
            "license_class",
            "license_number",
            "license_expires_on",
        ]
    ] = Field(default=[], max_length=7)
    license_name: str | None = Field(
        default=None, max_length=60, pattern=r"^[^\W\d_]+( [^\W\d_]+)*$"
    )
    license_birth: date | None = None


class ApplicationIn(BaseModel):
    full_name: str = Field(min_length=4, max_length=120)
    email: EmailStr | None = None
    national_id: str | None = Field(
        default=None, description="12 số CCCD. Bỏ trống khi bổ sung hồ sơ: giữ số đã gửi lần trước"
    )
    date_of_birth: str | None = Field(default=None, max_length=10)
    address: str | None = Field(default=None, max_length=255)
    gender: Literal["Nam", "Nữ"] | None = None
    national_id_issued_on: date | None = None
    license_class: str
    license_number: str = Field(min_length=6, max_length=50)
    license_years: int = Field(ge=0, le=60)
    license_issued_on: date | None = None
    license_expires_on: date | None = None
    scan: ScanIn | None = None
    area: str = Field(min_length=2, max_length=80)
    docs: dict[str, str]
    docs_source: Literal["photo", "vneid"] = Field(
        default="photo",
        description="photo: chụp giấy tờ gốc. vneid: ảnh giấy tờ lấy từ ứng dụng VNeID, không cần mặt sau CCCD",
    )

    @field_validator("national_id")
    @classmethod
    def _cccd(cls, v: str | None) -> str | None:
        return _clean_cccd(v) if v else None

    @field_validator("license_class")
    @classmethod
    def _cls(cls, v: str) -> str:
        return _clean_class(v)


class ApplicationOut(BaseModel):
    status: str
    status_label: str
    full_name: str | None = None
    email: str | None = None
    license_class: str | None = None
    area: str | None = None
    license_number: str | None = None
    license_years: int | None = None
    license_expires_on: date | None = None
    date_of_birth: str | None = None
    address: str | None = None
    national_id_last4: str | None = None
    docs_done: list[str] = []
    docs_source: Literal["photo", "vneid"] = "photo"
    staff_note: str | None = None
    video_call_url: str | None = None
    appointment_at: datetime | None = None
    activated_at: datetime | None = None
    office_portrait: Literal["none", "waiting", "confirmed"] = "none"
    vneid_verified: bool = False
    office_address: str = "Văn phòng GoAn: 151 Phan Thanh, Thanh Khê, Đà Nẵng"


def _mine(app: DriverApplication | None) -> ApplicationOut:
    if app is None:
        return ApplicationOut(status="none", status_label="Chưa đăng ký")
    live = (
        app.video_requested_at
        and (
            datetime.now(timezone.utc)
            - app.video_requested_at.replace(tzinfo=app.video_requested_at.tzinfo or timezone.utc)
        ).total_seconds()
        < 1800
    )
    return ApplicationOut(
        status=app.status,
        status_label=service.STATUS_LABEL.get(app.status, app.status),
        full_name=app.full_name,
        email=app.email,
        license_class=app.license_class,
        area=app.area,
        license_number=app.license_number,
        license_years=app.license_years,
        license_expires_on=app.license_expires_on,
        date_of_birth=app.date_of_birth,
        address=app.address,
        national_id_last4=app.national_id_last4,
        docs_done=sorted(app.docs),
        docs_source="vneid" if app.docs_source == "vneid" else "photo",
        staff_note=app.staff_note,
        video_call_url=app.video_room_url if live and app.status == "submitted" else None,
        appointment_at=app.appointment_at,
        activated_at=app.activated_at,
        office_portrait="confirmed"
        if app.office_portrait_confirmed_at
        else "waiting"
        if app.office_portrait
        else "none",
        vneid_verified=app.vneid_verified_at is not None,
    )


@router.get("/application", response_model=ApplicationOut)
async def my_application(
    user: User = Depends(get_current_driver), db: AsyncSession = Depends(get_db)
) -> ApplicationOut:
    return _mine(await service.get_for_user(db, user.id))


class PublicPhotoOut(BaseModel):
    photo_url: str | None


@router.get("/photo", response_model=PublicPhotoOut)
async def my_public_photo(
    user: User = Depends(get_current_driver), db: AsyncSession = Depends(get_db)
) -> PublicPhotoOut:
    """Ảnh khách đang thấy trên thẻ tài xế. Trống khi chưa có ảnh văn phòng hoặc chưa ký hợp đồng."""
    return PublicPhotoOut(photo_url=await service.public_photo_url(db, user.id))


@router.post("/application", response_model=ApplicationOut)
async def submit_application(
    payload: ApplicationIn,
    user: User = Depends(get_current_driver),
    db: AsyncSession = Depends(get_db),
) -> ApplicationOut:
    """Gửi hồ sơ đăng ký: thông tin, ảnh chân dung, ảnh CCCD và GPLX chụp bản gốc hoặc lấy từ VNeID (tải trước qua /drivers/me/documents)."""
    data = payload.model_dump(exclude={"scan"})
    data["scan"] = payload.scan.model_dump(mode="json") if payload.scan else None
    return _mine(await service.submit(db, user, data))


@router.post("/office-portrait", response_model=ApplicationOut)
async def upload_office_portrait(
    file: UploadFile = File(...),
    user: User = Depends(get_current_driver),
    db: AsyncSession = Depends(get_db),
) -> ApplicationOut:
    """Chân dung tài xế chụp bằng máy mình khi đang ở văn phòng. Nhân viên xác nhận mới có hiệu lực."""
    app = await service.get_for_user(db, user.id)
    if app is None:
        raise ConflictError("Chưa có hồ sơ đăng ký")
    await service.set_portrait(db, app, file)
    return _mine(app)


class ActivateIn(BaseModel):
    code: str = Field(min_length=6, max_length=12)


@router.post("/activate", response_model=ApplicationOut)
async def activate_account(
    payload: ActivateIn,
    user: User = Depends(get_current_driver),
    db: AsyncSession = Depends(get_db),
) -> ApplicationOut:
    """Nhập mã kích hoạt nhân viên GoAn đưa tận tay tại văn phòng."""
    return _mine(await service.activate(db, user, payload.code))


class OpsApplicationOut(BaseModel):
    id: uuid.UUID
    status: str
    status_label: str
    phone: str | None
    full_name: str
    email: str
    national_id: str
    date_of_birth: str | None
    address: str | None
    gender: str | None
    national_id_issued_on: date | None
    license_class: str
    license_number: str
    license_years: int
    license_issued_on: date | None
    scanned: list[str]
    warnings: list[str]
    area: str
    docs: dict[str, str]
    docs_source: str
    staff_note: str | None
    video_room_url: str | None
    video_verified_at: datetime | None
    appointment_at: datetime | None
    office_portrait_url: str | None
    office_portrait_at: datetime | None
    office_portrait_confirmed_at: datetime | None
    vneid_verified_at: datetime | None
    license_expires_on: date | None
    missing_steps: list[str]
    checklist: dict[str, bool]
    checklist_items: dict[str, str]
    checklist_required: list[str]
    activated_at: datetime | None
    code_expires_at: datetime | None
    done_by: dict[str, str]
    created_at: datetime


async def _ops_out(db: AsyncSession, app: DriverApplication, staff: StaffUser) -> OpsApplicationOut:
    user = await db.get(User, app.user_id)
    full = iam_service.has_permission(staff, "pii:full:read")
    code = await db.scalar(
        select(DriverActivationCode)
        .where(
            DriverActivationCode.application_id == app.id, DriverActivationCode.revoked_at.is_(None)
        )
        .order_by(DriverActivationCode.created_at.desc())
        .limit(1)
    )
    who = {
        "video": app.video_verified_by,
        "checklist": app.checklist_by,
        "portrait": app.office_portrait_confirmed_by,
        "vneid": app.vneid_verified_by,
        "code": code.issued_by if code else None,
    }
    names = await iam_service.names(db, who.values())
    return OpsApplicationOut(
        id=app.id,
        status=app.status,
        status_label=service.STATUS_LABEL.get(app.status, app.status),
        phone=(user.phone if full else mask_phone(user.phone)) if user else None,
        full_name=app.full_name,
        email=app.email,
        national_id=service.national_id_full(app) if full else f"********{app.national_id_last4}",
        date_of_birth=app.date_of_birth,
        address=app.address,
        gender=app.gender,
        national_id_issued_on=app.national_id_issued_on,
        license_class=app.license_class,
        license_number=app.license_number,
        license_years=app.license_years,
        license_issued_on=app.license_issued_on,
        scanned=(app.scan or {}).get("fields", []),
        warnings=service.warnings(app),
        area=app.area,
        docs={k: service.doc_url(v) for k, v in (app.docs or {}).items()},
        docs_source=app.docs_source,
        staff_note=app.staff_note,
        video_room_url=app.video_room_url,
        video_verified_at=app.video_verified_at,
        appointment_at=app.appointment_at,
        office_portrait_url=service.doc_url(app.office_portrait) if app.office_portrait else None,
        office_portrait_at=app.office_portrait_at,
        office_portrait_confirmed_at=app.office_portrait_confirmed_at,
        vneid_verified_at=app.vneid_verified_at,
        license_expires_on=app.license_expires_on,
        missing_steps=service.missing_steps(app),
        checklist={k: bool(app.checklist.get(k)) for k in service.CHECKLIST},
        checklist_items=service.CHECKLIST,
        checklist_required=list(service.CHECKLIST_REQUIRED),
        activated_at=app.activated_at,
        code_expires_at=code.expires_at if code and code.used_at is None else None,
        done_by={k: names[v] for k, v in who.items() if v in names},
        created_at=app.created_at,
    )


async def _get(db: AsyncSession, app_id: uuid.UUID) -> DriverApplication:
    app = await db.get(DriverApplication, app_id)
    if app is None:
        raise NotFoundError("Không tìm thấy hồ sơ")
    return app


async def _notify(
    db: AsyncSession, app: DriverApplication, title: str, body: str, kind: str
) -> None:
    await notifications.notify_user(app.user_id, ServerEvent.SYSTEM_NOTICE, message=body, kind=kind)
    await notifications.send_push(db, app.user_id, title=title, body=body, data={"type": kind})


class ApplicationRow(BaseModel):
    id: uuid.UUID
    status: str
    full_name: str
    phone_masked: str | None
    area: str
    license_class: str
    docs_source: str
    appointment_at: datetime | None
    missing: int
    created_at: datetime
    updated_at: datetime


class ApplicationPage(BaseModel):
    counts: dict[str, int]
    items: list[ApplicationRow]


@ops_router.get("", response_model=ApplicationPage)
async def list_applications(
    status: str | None = Query(None, max_length=20),
    q: str | None = Query(None, max_length=60, description="Tên hoặc số điện thoại"),
    _: StaffUser = Depends(require_permission("driver:profile:read")),
    db: AsyncSession = Depends(get_db),
) -> ApplicationPage:
    """Hồ sơ theo từng bước, người chờ lâu nhất lên đầu. Có `q` thì tìm trong mọi bước."""
    stmt = select(DriverApplication, User).join(User, User.id == DriverApplication.user_id)
    if q and q.strip():
        stmt = stmt.where(or_(user_matches(q), DriverApplication.full_name.ilike(like_text(q))))
    elif status:
        stmt = stmt.where(DriverApplication.status == status)
    if status == "appointment":
        stmt = stmt.order_by(DriverApplication.appointment_at.asc())
    elif status in ("activated", "rejected") or not status:
        stmt = stmt.order_by(DriverApplication.updated_at.desc())
    else:
        stmt = stmt.order_by(DriverApplication.updated_at.asc())
    by_status = await db.execute(
        select(DriverApplication.status, func.count()).group_by(DriverApplication.status)
    )
    return ApplicationPage(
        counts=dict.fromkeys(service.STATUS_LABEL, 0) | {row[0]: row[1] for row in by_status},
        items=[
            ApplicationRow(
                id=a.id,
                status=a.status,
                full_name=a.full_name,
                phone_masked=mask_phone(u.phone),
                area=a.area,
                license_class=a.license_class,
                docs_source=a.docs_source,
                appointment_at=a.appointment_at,
                missing=len(service.missing_steps(a)),
                created_at=a.created_at,
                updated_at=a.updated_at,
            )
            for a, u in (await db.execute(stmt.limit(200))).all()
        ],
    )


@ops_router.get("/{app_id}", response_model=OpsApplicationOut)
async def get_application(
    app_id: uuid.UUID,
    staff: StaffUser = Depends(require_permission("driver:profile:read")),
    db: AsyncSession = Depends(get_db),
) -> OpsApplicationOut:
    return await _ops_out(db, await _get(db, app_id), staff)


@ops_router.post("/{app_id}/video-call", response_model=OpsApplicationOut)
async def start_video_call(
    app_id: uuid.UUID,
    staff: StaffUser = Depends(require_permission("driver:profile:approve")),
    db: AsyncSession = Depends(get_db),
) -> OpsApplicationOut:
    """Mở phòng gọi video xác minh và báo tài xế tham gia."""
    app = await _get(db, app_id)
    if app.status != "submitted":
        raise ConflictError("Chỉ gọi xác minh hồ sơ đang chờ xem")
    app.video_room_url = f"{settings.VIDEO_CALL_BASE_URL.rstrip('/')}/GoAn-XacMinh-{secrets.token_urlsafe(12).replace('-', '').replace('_', '')}"
    app.video_requested_at = datetime.now(timezone.utc)
    await db.commit()
    await _notify(
        db,
        app,
        "GoAn đang gọi video xác minh",
        "Mở app GoAn tài xế và bấm Tham gia cuộc gọi.",
        "video_call",
    )
    return await _ops_out(db, app, staff)


class NoteIn(BaseModel):
    note: str | None = Field(default=None, max_length=1000)


class ReasonIn(BaseModel):
    reason: str = Field(min_length=5, max_length=1000)


class AppointmentIn(BaseModel):
    at: datetime
    note: str | None = Field(default=None, max_length=500)


class ChecklistIn(BaseModel):
    items: dict[str, bool]


@ops_router.post("/{app_id}/video-verified", response_model=OpsApplicationOut)
async def mark_video_verified(
    app_id: uuid.UUID,
    payload: NoteIn,
    staff: StaffUser = Depends(require_permission("driver:profile:approve")),
    db: AsyncSession = Depends(get_db),
) -> OpsApplicationOut:
    app = await _get(db, app_id)
    if app.status != "submitted":
        raise ConflictError("Hồ sơ không ở bước chờ xác minh")
    app.status = "video_verified"
    app.video_verified_at = datetime.now(timezone.utc)
    app.video_verified_by = staff.id
    app.staff_note = payload.note
    await db.commit()
    await _notify(
        db,
        app,
        "Hồ sơ đã qua xác minh video",
        "GoAn sẽ hẹn lịch để bạn lên văn phòng hoàn tất thủ tục.",
        "application",
    )
    return await _ops_out(db, app, staff)


@ops_router.post("/{app_id}/appointment", response_model=OpsApplicationOut)
async def set_appointment(
    app_id: uuid.UUID,
    payload: AppointmentIn,
    staff: StaffUser = Depends(require_permission("driver:profile:approve")),
    db: AsyncSession = Depends(get_db),
) -> OpsApplicationOut:
    """Hẹn tài xế lên văn phòng. Hẹn được ngay sau khi xem hồ sơ, không bắt buộc gọi video trước."""
    app = await _get(db, app_id)
    if app.status not in service.BOOKABLE_STATUSES:
        raise ConflictError("Hồ sơ này chưa hẹn lịch được")
    app.status = "appointment"
    app.appointment_at = payload.at
    app.staff_note = payload.note
    await db.commit()
    await _notify(
        db,
        app,
        "Lịch hẹn lên văn phòng GoAn",
        "Mang CCCD và GPLX bản gốc. Xem giờ hẹn trong app.",
        "application",
    )
    return await _ops_out(db, app, staff)


@ops_router.post("/{app_id}/checklist", response_model=OpsApplicationOut)
async def save_checklist(
    app_id: uuid.UUID,
    payload: ChecklistIn,
    staff: StaffUser = Depends(require_permission("driver:profile:approve")),
    db: AsyncSession = Depends(get_db),
) -> OpsApplicationOut:
    app = await _get(db, app_id)
    if app.status not in ("video_verified", "appointment"):
        raise ConflictError("Hồ sơ chưa tới bước làm thủ tục")
    app.checklist = {k: bool(payload.items.get(k)) for k in service.CHECKLIST}
    app.checklist_by = staff.id
    await db.commit()
    return await _ops_out(db, app, staff)


@ops_router.post("/{app_id}/portrait", response_model=OpsApplicationOut)
async def ops_upload_portrait(
    app_id: uuid.UUID,
    file: UploadFile = File(...),
    staff: StaffUser = Depends(require_permission("driver:profile:approve")),
    db: AsyncSession = Depends(get_db),
) -> OpsApplicationOut:
    """Nhân viên chụp hộ bằng máy của văn phòng."""
    app = await _get(db, app_id)
    await service.set_portrait(db, app, file)
    return await _ops_out(db, app, staff)


class PortraitReviewIn(BaseModel):
    match: bool


@ops_router.post("/{app_id}/portrait/review", response_model=OpsApplicationOut)
async def ops_review_portrait(
    app_id: uuid.UUID,
    payload: PortraitReviewIn,
    staff: StaffUser = Depends(require_permission("driver:profile:approve")),
    db: AsyncSession = Depends(get_db),
) -> OpsApplicationOut:
    """Xác nhận ảnh đúng là người đang có mặt, hoặc bỏ ảnh để chụp lại."""
    app = await _get(db, app_id)
    await service.review_portrait(db, app, staff.id, payload.match)
    if not payload.match:
        await _notify(
            db,
            app,
            "Chụp lại ảnh chân dung",
            "Ảnh chưa dùng được. Mở app và chụp lại, nhìn thẳng, đủ sáng.",
            "application",
        )
    return await _ops_out(db, app, staff)


class VneidIn(BaseModel):
    """Thông tin nhân viên đọc từ VNeID đang mở trên máy tài xế."""

    qr_valid: Literal[True]
    national_id: str
    full_name: str = Field(min_length=4, max_length=120)
    date_of_birth: date
    license_number: str = Field(min_length=6, max_length=50)
    license_class: str
    license_expires_on: date | None = Field(default=None, description="Để trống nếu không thời hạn")

    @field_validator("national_id")
    @classmethod
    def _cccd(cls, v: str) -> str:
        return _clean_cccd(v)

    @field_validator("license_class")
    @classmethod
    def _cls(cls, v: str) -> str:
        return _clean_class(v)


@ops_router.post("/{app_id}/vneid", response_model=OpsApplicationOut)
async def ops_verify_vneid(
    app_id: uuid.UUID,
    payload: VneidIn,
    staff: StaffUser = Depends(require_permission("driver:profile:approve")),
    db: AsyncSession = Depends(get_db),
) -> OpsApplicationOut:
    """Đối chiếu hồ sơ với CCCD và GPLX trên VNeID của tài xế."""
    app = await _get(db, app_id)
    await service.verify_vneid(db, app, staff.id, **payload.model_dump(exclude={"qr_valid"}))
    return await _ops_out(db, app, staff)


class CodeOut(BaseModel):
    code: str
    expires_in_hours: int


@ops_router.post("/{app_id}/issue-code", response_model=CodeOut)
async def issue_activation_code(
    app_id: uuid.UUID,
    staff: StaffUser = Depends(require_permission("driver:profile:approve")),
    db: AsyncSession = Depends(get_db),
) -> CodeOut:
    """Cấp mã kích hoạt. Mã chỉ hiện một lần: đọc hoặc đưa tận tay tài xế đang có mặt."""
    code = await service.issue_code(db, await _get(db, app_id), staff.id)
    return CodeOut(code=code, expires_in_hours=settings.ACTIVATION_CODE_TTL_HOURS)


@ops_router.post("/{app_id}/request-changes", response_model=OpsApplicationOut)
async def request_changes(
    app_id: uuid.UUID,
    payload: ReasonIn,
    staff: StaffUser = Depends(require_permission("driver:profile:approve")),
    db: AsyncSession = Depends(get_db),
) -> OpsApplicationOut:
    app = await _get(db, app_id)
    if app.status == "activated":
        raise ConflictError("Tài xế đã kích hoạt")
    app.status = "needs_changes"
    app.staff_note = payload.reason
    await db.commit()
    await _notify(db, app, "Hồ sơ cần bổ sung", payload.reason, "application")
    return await _ops_out(db, app, staff)


@ops_router.post("/{app_id}/reject", response_model=OpsApplicationOut)
async def reject_application(
    app_id: uuid.UUID,
    payload: ReasonIn,
    staff: StaffUser = Depends(require_permission("driver:profile:approve")),
    db: AsyncSession = Depends(get_db),
) -> OpsApplicationOut:
    app = await _get(db, app_id)
    if app.status == "activated":
        raise ConflictError("Tài xế đã kích hoạt. Dùng chức năng khoá tài khoản")
    app.status = "rejected"
    app.staff_note = payload.reason
    await db.commit()
    await _notify(db, app, "Hồ sơ không được duyệt", payload.reason, "application")
    return await _ops_out(db, app, staff)


@public_router.get("/driver-doc/{user_id}/{name}", include_in_schema=False)
async def driver_doc(
    user_id: str, name: str, e: int = Query(...), s: str = Query(..., max_length=64)
) -> FileResponse:
    return FileResponse(
        service.resolve_doc(f"{user_id}/{name}", e, s),
        headers={"Cache-Control": "private, max-age=600"},
    )
