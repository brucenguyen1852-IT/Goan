from datetime import date

from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from pydantic import BaseModel, EmailStr, Field
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.database import get_db
from app.deps import get_current_driver, get_current_user, get_driver_profile, get_redis
from app.domains.auth import email_login
from app.domains.auth.schemas import VietnamPhone
from app.domains.fraud import selfie as selfie_service
from app.domains.users import service as users_service
from app.domains.users.models import DriverProfile, User
from app.domains.users.reminders import vietnam_today
from app.domains.users.schemas import (
    DriverProfileOut,
    EkycResult,
    EkycSubmit,
    GoOnlineResponse,
    LocationUpdate,
    SelfieChallenge,
    SelfieCheckResult,
    UserOut,
)

router = APIRouter(tags=["users"])


def _me_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        phone=user.phone,
        full_name=user.full_name,
        role=user.role,
        status=user.status,
        national_id_verified=user.national_id_verified,
        national_id_masked=users_service.masked_national_id(user),
        avatar_url=user.avatar_url,
        email=user.email,
        login_email=user.login_email,
        phone_verified=user.phone_verified,
        terms_accepted=user.terms_accepted_at is not None,
        vehicle_model=user.vehicle_model,
        vehicle_plate=user.vehicle_plate,
        vehicle_gearbox=user.vehicle_gearbox,
        inspection_due=user.inspection_due,
        emergency_name=user.emergency_name,
        emergency_phone=user.emergency_phone,
    )


@router.get("/users/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user)) -> UserOut:
    return _me_out(user)


INSPECTION_MAX_DAYS = 5 * 366


class ProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    email: EmailStr | None = None
    accept_terms: bool = False
    vehicle_model: str | None = Field(default=None, max_length=60)
    vehicle_plate: str | None = Field(default=None, max_length=20)
    vehicle_gearbox: str | None = Field(default=None, pattern="^(auto|manual)$")
    inspection_due: date | None = Field(
        default=None, description="Hạn đăng kiểm xe; gửi null để xoá và thôi nhắc"
    )
    emergency_name: str | None = Field(default=None, max_length=80)
    emergency_phone: str | None = Field(default=None, max_length=20)


@router.put("/users/me", response_model=UserOut)
async def update_me(
    payload: ProfileUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserOut:
    """Khách cập nhật họ tên, email; xác nhận điều khoản. Tài xế đã kích hoạt không tự đổi tên
    (tên theo CCCD đã đối chiếu tại văn phòng)."""
    from datetime import datetime, timezone

    from app.core.constants import UserRole

    if payload.full_name and not (user.role is UserRole.DRIVER and user.national_id_verified):
        user.full_name = payload.full_name.strip()
    if payload.email is not None:
        user.email = payload.email.lower()
    if payload.accept_terms and user.terms_accepted_at is None:
        user.terms_accepted_at = datetime.now(timezone.utc)
    for field in (
        "vehicle_model",
        "vehicle_plate",
        "vehicle_gearbox",
        "emergency_name",
        "emergency_phone",
    ):
        value = getattr(payload, field)
        if value is not None:
            setattr(user, field, value.strip() or None)
    if "inspection_due" in payload.model_fields_set and payload.inspection_due != (
        user.inspection_due
    ):
        if payload.inspection_due is not None and not (
            abs((payload.inspection_due - vietnam_today()).days) <= INSPECTION_MAX_DAYS
        ):
            raise AppError("Hạn đăng kiểm chưa đúng, xem lại năm trên giấy hoặc tem")
        user.inspection_due = payload.inspection_due
        user.inspection_reminded = None
    if user.vehicle_plate:
        user.vehicle_plate = user.vehicle_plate.upper()
    await db.commit()
    return _me_out(user)


class LoginEmailLink(BaseModel):
    email: EmailStr = Field(max_length=254)
    otp: str = Field(min_length=4, max_length=8)


class PhoneVerify(BaseModel):
    phone: VietnamPhone
    otp: str = Field(min_length=4, max_length=8)


@router.put("/users/me/login-email", response_model=UserOut)
async def link_login_email(
    payload: LoginEmailLink,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> UserOut:
    """Liên kết Gmail để đăng nhập. Mã lấy từ `/auth/email/request`."""
    return _me_out(await email_login.link(db, redis, user, email=payload.email, otp=payload.otp))


@router.delete("/users/me/login-email", response_model=UserOut)
async def unlink_login_email(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> UserOut:
    return _me_out(await email_login.unlink(db, user))


@router.post("/users/me/verify-phone", response_model=UserOut)
async def verify_my_phone(
    payload: PhoneVerify,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> UserOut:
    """Xác minh số khai lúc đăng ký bằng Gmail. Mã lấy từ `/auth/request-otp`."""
    return _me_out(
        await email_login.verify_phone(db, redis, user, phone=payload.phone, otp=payload.otp)
    )


@router.get("/drivers/me", response_model=DriverProfileOut)
async def my_driver_profile(
    profile: DriverProfile = Depends(get_driver_profile),
) -> DriverProfileOut:
    out = DriverProfileOut.model_validate(profile, from_attributes=True)
    out.selfie_required = profile.selfie_requested_at is not None
    return out


@router.post("/drivers/me/ekyc", response_model=EkycResult)
async def submit_ekyc(
    payload: EkycSubmit,
    user: User = Depends(get_current_driver),
    profile: DriverProfile = Depends(get_driver_profile),
    db: AsyncSession = Depends(get_db),
) -> EkycResult:
    user = await users_service.submit_ekyc(
        db, user, profile, payload.national_id_number, payload.selfie_reference_url
    )
    return EkycResult(
        national_id_verified=user.national_id_verified,
        national_id_masked=users_service.masked_national_id(user),
    )


@router.post("/drivers/me/online", response_model=GoOnlineResponse)
async def go_online(
    payload: LocationUpdate,
    profile: DriverProfile = Depends(get_driver_profile),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> GoOnlineResponse:
    """Bật nhận chuyến: sinh QR động mới cho phiên online này (SPEC 7.1)."""
    qr_token = await users_service.go_online(db, redis, profile, payload.lat, payload.lng)
    return GoOnlineResponse(online_status=profile.online_status, qr_token=qr_token)


@router.post("/drivers/me/offline", status_code=status.HTTP_204_NO_CONTENT)
async def go_offline(
    profile: DriverProfile = Depends(get_driver_profile),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> None:
    await users_service.go_offline(db, redis, profile)


@router.post("/drivers/me/location", status_code=status.HTTP_204_NO_CONTENT)
async def update_location(
    payload: LocationUpdate,
    profile: DriverProfile = Depends(get_driver_profile),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> None:
    await users_service.update_location(db, redis, profile, payload.lat, payload.lng)


@router.post("/drivers/me/selfie-challenge", response_model=SelfieChallenge)
async def selfie_challenge(
    profile: DriverProfile = Depends(get_driver_profile),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> SelfieChallenge:
    """Máy chủ chọn hướng quay đầu cho lần chụp này, để một tấm ảnh có sẵn không đủ qua."""
    turn = await selfie_service.challenge(db, redis, profile)
    return SelfieChallenge.model_validate({"turn": turn})


@router.post("/drivers/me/selfie-check", response_model=SelfieCheckResult)
async def selfie_check(
    file: UploadFile = File(...),
    turned: UploadFile | None = File(None),
    profile: DriverProfile = Depends(get_driver_profile),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> SelfieCheckResult:
    """Selfie ngẫu nhiên chống tráo tài xế. Không khớp thì nhân viên xem lại, máy không tự khoá."""
    outcome = await selfie_service.submit(db, redis, profile, file, turned)
    return SelfieCheckResult.model_validate(outcome, from_attributes=True)


@router.post("/drivers/me/documents", status_code=status.HTTP_201_CREATED)
async def upload_driver_document(
    kind: str = Form(...),
    file: UploadFile = File(...),
    user: User = Depends(get_current_driver),
) -> dict:
    """Ảnh hồ sơ tài xế (CCCD hai mặt, GPLX, chân dung) cho eKYC.

    Lưu vào thư mục riêng KHÔNG phục vụ công khai (giấy tờ tuỳ thân); trả về mã tham chiếu nội bộ
    để gửi kèm /drivers/me/ekyc. Vận hành thật: thay bằng kho S3 có mã hoá và presigned URL.
    """
    from app.core.exceptions import AppError as ValidationAppError
    from app.domains.onboarding import service as onboarding_service

    if kind not in onboarding_service.DOC_KINDS:
        raise ValidationAppError("Loại giấy tờ không hợp lệ")
    onboarding_service.assert_room(user.id, kind)
    save = onboarding_service.save_portrait if kind == "selfie" else onboarding_service.save_doc
    reference, size = await save(user.id, kind, file)
    return {"reference": reference, "kind": kind, "size_bytes": size}
