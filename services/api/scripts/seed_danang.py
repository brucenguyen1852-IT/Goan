"""Đưa dữ liệu mẫu về Đà Nẵng (thị trường đầu tiên). Chạy lại nhiều lần vẫn an toàn.

Chạy: python -m scripts.seed_danang
"""

import asyncio
from decimal import Decimal

from sqlalchemy import select

from app.core.constants import OnlineStatus, PartnerType
from app.database import SessionFactory
from app.domains.contracts import content as contract_content
from app.domains.contracts.models import DriverContractSignature
from app.domains.partners.models import Partner, SatelliteZone
from app.domains.promotions.models import Promotion
from app.domains.users.models import DriverProfile, User
from app.models_registry import Base  # noqa: F401

# Tài xế mẫu trực quanh trung tâm Hải Châu (tài xế 0902000001 tự gửi vị trí khi bật nhận chuyến).
DRIVER_POS = {
    "0902000001": (16.0583, 108.2235),  # Công viên APEC
    "0902000002": (16.0750, 108.2230),  # Bạch Đằng — Nhà hát Trưng Vương
    "0902000003": (16.0612, 108.2290),  # Đầu cầu Rồng phía Sơn Trà
}
PROMOS = [
    # code, tiêu đề, mô tả, % giảm, số tiền giảm, trần, cước tối thiểu, lượt/khách, chỉ chuyến đầu
    (
        "GOAN50",
        "Giảm 50% chuyến đầu tiên",
        "Tối đa 50.000đ cho chuyến lái hộ đầu tiên của bạn.",
        50,
        None,
        50000,
        0,
        1,
        True,
    ),
    (
        "DANANG20",
        "Đà Nẵng giảm 20.000đ",
        "Cho chuyến từ 100.000đ, mỗi tài khoản dùng 3 lần.",
        None,
        20000,
        None,
        100000,
        3,
        False,
    ),
    (
        "CUOITUAN",
        "Cuối tuần về nhà an toàn",
        "Giảm 15%, tối đa 30.000đ.",
        15,
        None,
        30000,
        0,
        2,
        False,
    ),
]
ZONES = [
    ("Phố An Thượng (Mỹ An)", 16.0498, 108.2452, 900),
    ("Cầu Rồng – Bạch Đằng", 16.0640, 108.2262, 1000),
    ("Nguyễn Văn Thoại – Võ Văn Kiệt", 16.0560, 108.2385, 800),
]


async def main() -> None:
    async with SessionFactory() as db:
        for phone, (lat, lng) in DRIVER_POS.items():
            row = (
                await db.execute(
                    select(DriverProfile)
                    .join(User, User.id == DriverProfile.user_id)
                    .where(User.phone == phone)
                )
            ).scalar_one_or_none()
            if row is not None:
                row.current_lat, row.current_lng = lat, lng
                # Tài xế mẫu coi như đã qua eKYC để chạy thử được ngay (dữ liệu giả, không phải CCCD thật).
                user = await db.get(User, row.user_id)
                if user is not None and not user.national_id_verified:
                    from app.core.security import encrypt_national_id

                    user.national_id_number = encrypt_national_id("0480900" + phone[-5:])
                    user.national_id_verified = True
                if user is not None:
                    signed = (
                        await db.execute(
                            select(DriverContractSignature).where(
                                DriverContractSignature.driver_id == user.id,
                                DriverContractSignature.version
                                == contract_content.current_version(),
                            )
                        )
                    ).scalar_one_or_none()
                    if signed is None:
                        from datetime import datetime, timezone

                        db.add(
                            DriverContractSignature(
                                driver_id=user.id,
                                version=contract_content.current_version(),
                                content_sha256=contract_content.content_sha256(),
                                signer_name=user.full_name,
                                ip_address="seed",
                                user_agent="seed_danang",
                                signed_at=datetime.now(timezone.utc),
                            )
                        )
                from app.core.constants import DriverApprovalStatus

                row.approval_status = DriverApprovalStatus.APPROVED  # tài xế mẫu: coi như đã duyệt
                if not row.ekyc_selfie_reference_url:
                    row.ekyc_selfie_reference_url = f"private://driver-docs/demo/{phone}-selfie.jpg"

        partner = (
            await db.execute(select(Partner).where(Partner.qr_code_token == "goan-danang-demo"))
        ).scalar_one_or_none()
        if partner is None:
            partner = Partner(
                type=PartnerType.RESTAURANT,
                name="Quán nhậu Bến Sông Hàn (mẫu)",
                commission_rate=Decimal("5.00"),
                qr_code_token="goan-danang-demo",
                lat=16.0702,
                lng=108.2246,
                address="Bạch Đằng, Hải Châu, Đà Nẵng",
                contact_info={"phone": "02363000000"},
            )
            db.add(partner)
            await db.flush()

        codes = {p.code for p in (await db.execute(select(Promotion))).scalars().all()}
        for code, title, desc, pct, amt, cap, min_fare, per_user, first in PROMOS:
            if code not in codes:
                db.add(
                    Promotion(
                        code=code,
                        kind="public",
                        title=title,
                        description=desc,
                        percent_off=pct,
                        amount_off=Decimal(amt) if amt else None,
                        max_discount=Decimal(cap) if cap else None,
                        min_fare=Decimal(min_fare),
                        per_user_limit=per_user,
                        first_trip_only=first,
                    )
                )

        existing = {z.name for z in (await db.execute(select(SatelliteZone))).scalars().all()}
        for name, lat, lng, radius in ZONES:
            if name not in existing:
                db.add(
                    SatelliteZone(
                        partner_id=partner.id,
                        name=name,
                        lat=lat,
                        lng=lng,
                        radius_m=radius,
                        is_new_zone=False,
                        active_hours={"start": "18:00", "end": "02:00"},
                    )
                )
        await db.commit()

        from app.redis_client import DRIVER_GEO_KEY, get_redis

        redis = get_redis()
        profiles = (
            (
                await db.execute(
                    select(DriverProfile).where(DriverProfile.online_status != OnlineStatus.OFFLINE)
                )
            )
            .scalars()
            .all()
        )
        for p in profiles:
            if p.current_lat is not None and p.current_lng is not None:
                await redis.geoadd(DRIVER_GEO_KEY, (p.current_lng, p.current_lat, str(p.user_id)))
        print(
            f"Đà Nẵng: {len(DRIVER_POS)} tài xế mẫu (đã ký hợp đồng), {len(ZONES)} vùng trực, {len(PROMOS)} mã khuyến mãi"
        )


if __name__ == "__main__":
    asyncio.run(main())
