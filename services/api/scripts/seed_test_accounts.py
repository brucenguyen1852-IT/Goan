"""Tạo 1 tài khoản khách + 1 tài khoản tài xế để chạy thử trọn vòng đặt – nhận. Chạy lại vẫn an toàn.

Tài xế được đánh dấu đã kích hoạt (hồ sơ, xác minh, mã kích hoạt), đã ký hợp đồng (dữ liệu giả, không phải CCCD thật).
Đăng nhập bằng số điện thoại; mã OTP xem trên Console > Mã đăng nhập (khi chưa có SMS thật).

Khi đã bật SMS thật (SMS_PROVIDER khác `log`) thì script làm việc ngược lại: gỡ hai tài khoản này. Hai số
điện thoại có thể là của người thật, để nguyên thì họ nhận được mã và vào thẳng tài khoản tài xế đã kích hoạt.

Chạy: python -m scripts.seed_test_accounts
"""

import asyncio
from datetime import datetime, timezone

from sqlalchemy import select

from app.config import settings
from app.core.constants import DriverApprovalStatus, OnlineStatus, UserRole, UserStatus
from app.core.security import encrypt_national_id
from app.database import SessionFactory
from app.domains.contracts import content as contract_content
from app.domains.contracts.models import DriverContractSignature
from app.domains.onboarding.models import DriverApplication
from app.domains.onboarding.service import CHECKLIST
from app.domains.places.models import SavedPlace
from app.domains.users.models import DriverProfile, User
from app.models_registry import Base  # noqa: F401

RIDER = ("0901000111", "Khách Thử Nghiệm")
# Tài xế mẫu của seed demo: không bao giờ bấm nhận, nếu còn "trực" sẽ giành lời mời của tài xế thử.
DEMO_DRIVERS = ("0902000001", "0902000002", "0902000003")
DRIVER = ("0902000111", "Tài Xế Thử Nghiệm")
TEST_PLATE = "43A-123.45"
TEST_LICENSE = "B2-TEST-0111"


async def _user(db, phone: str, name: str, role: UserRole) -> User:
    user = await db.scalar(select(User).where(User.phone == phone))
    if user is None:
        user = User(phone=phone, full_name=name, role=role)
        db.add(user)
        await db.flush()
    user.status = UserStatus.ACTIVE
    return user


async def retire(db) -> int:
    """Khoá tài khoản thử và trả lại số điện thoại, để chủ thật của số đó đăng ký được như người mới."""
    count = 0
    for phone, _ in (RIDER, DRIVER):
        user = await db.scalar(select(User).where(User.phone == phone))
        if user is None:
            continue
        profile = await db.scalar(select(DriverProfile).where(DriverProfile.user_id == user.id))
        # Tên sửa được trong app nên không đủ để nhận ra; số bằng lái và biển số là dấu của script này.
        ours = (
            user.full_name in (RIDER[1], DRIVER[1])
            or user.vehicle_plate == TEST_PLATE
            or (profile is not None and profile.license_number == TEST_LICENSE)
        )
        if not ours:
            continue  # gỡ từ trước rồi, số này nay là của người thật
        user.phone = f"thu-{user.id.hex[:12]}"
        user.login_email = None
        user.status = UserStatus.BANNED
        if profile is not None:
            profile.online_status = OnlineStatus.OFFLINE
            profile.approval_status = DriverApprovalStatus.REJECTED
        count += 1
    await db.commit()
    return count


async def main() -> None:
    if (settings.SMS_PROVIDER or "log").lower() != "log":
        async with SessionFactory() as db:
            print(f"Đang gửi SMS thật: không tạo tài khoản thử, đã gỡ {await retire(db)}")
        return
    async with SessionFactory() as db:
        rider = await _user(db, *RIDER, UserRole.RIDER)
        # Khách thử dùng được ngay: có xe, người liên hệ khẩn cấp, nhà và công ty, đã đồng ý điều khoản.
        rider.vehicle_model = rider.vehicle_model or "Mazda CX-5"
        rider.vehicle_plate = rider.vehicle_plate or TEST_PLATE
        rider.vehicle_gearbox = rider.vehicle_gearbox or "auto"
        rider.emergency_name = rider.emergency_name or "Người nhà"
        rider.terms_accepted_at = rider.terms_accepted_at or datetime.now(timezone.utc)
        kinds = set(
            (
                await db.execute(select(SavedPlace.kind).where(SavedPlace.user_id == rider.id))
            ).scalars()
        )
        for kind, label, addr, lat, lng in (
            ("home", "Nhà", "Mỹ Khê, Phước Mỹ, Sơn Trà, Đà Nẵng", 16.0680, 108.2470),
            ("work", "Công ty", "255 Hùng Vương, Hải Châu, Đà Nẵng", 16.0679, 108.2161),
        ):
            if kind not in kinds:
                db.add(
                    SavedPlace(
                        user_id=rider.id, kind=kind, label=label, address=addr, lat=lat, lng=lng
                    )
                )
        driver = await _user(db, *DRIVER, UserRole.DRIVER)
        if not driver.national_id_verified:
            driver.national_id_number = encrypt_national_id("048090000111")
            driver.national_id_verified = True
        profile = await db.scalar(select(DriverProfile).where(DriverProfile.user_id == driver.id))
        if profile is None:
            profile = DriverProfile(
                user_id=driver.id, license_number=TEST_LICENSE, license_years_experience=5
            )
            db.add(profile)
        profile.approval_status = DriverApprovalStatus.APPROVED
        profile.ekyc_selfie_reference_url = (
            profile.ekyc_selfie_reference_url or "private://driver-docs/test/0902000111-selfie.jpg"
        )
        profile.fraud_strikes = 0
        signed = await db.scalar(
            select(DriverContractSignature).where(
                DriverContractSignature.driver_id == driver.id,
                DriverContractSignature.version == contract_content.current_version(),
            )
        )
        if signed is None:
            db.add(
                DriverContractSignature(
                    driver_id=driver.id,
                    version=contract_content.current_version(),
                    content_sha256=contract_content.content_sha256(),
                    signer_name=driver.full_name,
                    ip_address="seed",
                    user_agent="seed_test_accounts",
                    signed_at=datetime.now(timezone.utc),
                )
            )
        # Hồ sơ đăng ký ở trạng thái đã kích hoạt, để app tài xế vào thẳng màn ca làm.
        application = await db.scalar(
            select(DriverApplication).where(DriverApplication.user_id == driver.id)
        )
        now = datetime.now(timezone.utc)
        if application is None:
            db.add(
                DriverApplication(
                    user_id=driver.id,
                    full_name=driver.full_name,
                    email="taixe.test@goan.vn",
                    national_id_enc=encrypt_national_id("048090000111"),
                    national_id_last4="0111",
                    license_class="B2",
                    license_number=TEST_LICENSE,
                    license_years=5,
                    area="Hải Châu",
                    docs={},
                    status="activated",
                    checklist=dict.fromkeys(CHECKLIST, True),
                    video_verified_at=now,
                    activated_at=now,
                )
            )
        else:
            application.status = "activated"
            application.activated_at = application.activated_at or now
        demo = (
            (
                await db.execute(
                    select(DriverProfile)
                    .join(User, User.id == DriverProfile.user_id)
                    .where(User.phone.in_(DEMO_DRIVERS))
                )
            )
            .scalars()
            .all()
        )
        for prof in demo:
            prof.online_status = OnlineStatus.OFFLINE
        await db.commit()
        try:
            from redis.asyncio import from_url

            from app.redis_client import DRIVER_GEO_KEY

            r = from_url(settings.REDIS_URL)
            for prof in demo:
                await r.zrem(DRIVER_GEO_KEY, str(prof.user_id))
            await r.aclose()
        except Exception as exc:  # Redis chưa chạy thì bỏ qua, tài xế mẫu đã offline trong DB
            print("Bỏ qua Redis:", exc)
        print(f"OK khach={RIDER[0]} taixe={DRIVER[0]}")


if __name__ == "__main__":
    asyncio.run(main())
