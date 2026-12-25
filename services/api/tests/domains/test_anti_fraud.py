"""Chống gian lận khách & tài xế — mỗi bài là một cách gian lận cụ thể phải bị chặn.

Rà theo checklist ECC security-reviewer: broken auth (dò OTP), broken access control (nhận
chuyến không được mời, đọc chuyến người khác), race condition tiền (rút tiền hai lần), và
"không tin dữ liệu client" (GPS, thời gian, vị trí khi quét mã/kết thúc chuyến).
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.config import Settings, assert_production_safe, settings
from app.core.constants import FraudReviewStatus, TripStatus, UserRole
from app.core.exceptions import ConflictError, UnauthorizedError
from app.domains.auth import service as auth_service
from app.domains.fraud.models import FraudReviewQueue
from app.domains.incentives import service as incentives_service
from app.domains.payments import service as payments_service
from app.domains.payments.models import DriverWallet
from app.domains.promotions import service as promo_service
from app.domains.promotions.models import Promotion, ReferralReward
from app.domains.trips import repository as trips_repo
from app.domains.trips import service as trips_service
from app.domains.trips.schemas import TripCreate
from tests.conftest import create_driver, create_rider, create_trip

pytestmark = pytest.mark.security

# Toạ độ mẫu của conftest: điểm đón (10.776, 106.700), điểm đến (10.800, 106.660).
FAR = (10.900, 106.800)  # cách điểm đón ~17 km


async def _reviews(db, kind: str) -> list[FraudReviewQueue]:
    rows = (await db.execute(select(FraudReviewQueue))).scalars().all()
    return [r for r in rows if (r.details or {}).get("kind") == kind]


# --- Đăng nhập ---------------------------------------------------------------


async def test_do_otp_sai_qua_so_lan_thi_ma_bi_huy(db, fake_redis):
    """Dò mã 6 số: sai 5 lần là mã bị huỷ, đoán đúng sau đó cũng không vào được."""
    phone = "0911000111"
    otp = await auth_service.request_otp(fake_redis, phone)
    wrong = "000000" if otp != "000000" else "111111"
    for _ in range(settings.OTP_MAX_ATTEMPTS - 1):
        with pytest.raises(UnauthorizedError, match="không đúng"):
            await auth_service.verify_otp_and_login(
                db,
                fake_redis,
                phone=phone,
                otp=wrong,
                full_name="A",
                role=UserRole.RIDER,
                license_number=None,
            )
    with pytest.raises(UnauthorizedError, match="quá nhiều lần"):
        await auth_service.verify_otp_and_login(
            db,
            fake_redis,
            phone=phone,
            otp=wrong,
            full_name="A",
            role=UserRole.RIDER,
            license_number=None,
        )
    with pytest.raises(UnauthorizedError, match="hết hạn"):
        await auth_service.verify_otp_and_login(
            db,
            fake_redis,
            phone=phone,
            otp=otp,
            full_name="A",
            role=UserRole.RIDER,
            license_number=None,
        )


def test_khong_cho_chay_may_chu_that_voi_cau_hinh_dev():
    """DEBUG=True trả OTP trong response; JWT_SECRET mặc định cho tự ký token quản trị."""
    with pytest.raises(RuntimeError, match="DEBUG"):
        assert_production_safe(Settings(ENV="production", DEBUG=True))
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        assert_production_safe(Settings(ENV="production", DEBUG=False))
    assert_production_safe(
        Settings(
            ENV="production",
            DEBUG=False,
            JWT_SECRET="x" * 40,
            NATIONAL_ID_ENCRYPTION_KEY="k" * 32,
        )
    )
    assert_production_safe(Settings(ENV="dev"))  # máy dev vẫn chạy bình thường


# --- Đặt chuyến ---------------------------------------------------------------


def _payload(key: str | None = None) -> TripCreate:
    return TripCreate(
        pickup={"lat": 10.776, "lng": 106.700},
        dropoff={"lat": 10.800, "lng": 106.660},
        idempotency_key=key,
    )


async def test_khach_khong_mo_duoc_hai_chuyen_cung_luc(db):
    rider = await create_rider(db)
    await trips_service.create_trip(db, rider, _payload())
    with pytest.raises(ConflictError, match="chưa xong"):
        await trips_service.create_trip(db, rider, _payload())


async def test_khong_doc_duoc_chuyen_nguoi_khac_qua_ma_idempotency(db):
    a = await create_rider(db, phone="0911000001")
    b = await create_rider(db, phone="0911000002")
    await trips_service.create_trip(db, a, _payload("khoa-cua-a"))
    with pytest.raises(ConflictError):
        await trips_service.create_trip(db, b, _payload("khoa-cua-a"))


# --- GPS -----------------------------------------------------------------------


async def test_diem_gps_dich_chuyen_tuc_thoi_bi_bo_va_ghi_nghi_ngo(db):
    rider = await create_rider(db)
    driver, _ = await create_driver(db, qr_token="qr-token-test")
    trip = await create_trip(
        db,
        rider,
        driver,
        status=TripStatus.IN_PROGRESS,
        qr_verified=True,
        started_at=datetime.now(timezone.utc),
    )
    now = datetime.now(timezone.utc)
    await trips_service.record_gps_ping(db, trip, driver, 10.776, 106.700, now)
    # 17 km sau 5 giây = hơn 12.000 km/h.
    await trips_service.record_gps_ping(
        db, trip, driver, FAR[0], FAR[1], now + timedelta(seconds=5)
    )
    points = await trips_repo.list_gps_logs(db, trip.id)
    assert len(points) == 1
    assert len(await _reviews(db, "gps_spoofing")) == 1


async def test_gps_thoi_gian_tuong_lai_bi_ep_ve_gio_may_chu(db):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await create_trip(db, rider, driver, status=TripStatus.IN_PROGRESS, qr_verified=True)
    await trips_service.record_gps_ping(
        db, trip, driver, 10.776, 106.700, datetime.now(timezone.utc) + timedelta(days=2)
    )
    point = (await trips_repo.list_gps_logs(db, trip.id))[0]
    from app.core.timeutil import ensure_utc

    assert ensure_utc(point.recorded_at) <= datetime.now(timezone.utc) + timedelta(seconds=5)


async def test_quang_duong_di_don_khong_tinh_vao_cuoc_khach(db):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    t0 = datetime.now(timezone.utc) - timedelta(minutes=30)
    trip = await create_trip(
        db,
        rider,
        driver,
        status=TripStatus.IN_PROGRESS,
        started_at=t0 + timedelta(minutes=10),
        qr_verified=True,
    )
    trip.matched_at = t0
    trip.qr_verified_at = t0 + timedelta(minutes=10)
    # Đi đón: 17 km. Chở khách: điểm đón -> điểm đến (~5 km).
    await trips_repo.add_gps_log(db, trip.id, FAR[0], FAR[1], t0)
    await trips_repo.add_gps_log(db, trip.id, 10.776, 106.700, t0 + timedelta(minutes=9))
    await trips_repo.add_gps_log(db, trip.id, 10.776, 106.700, t0 + timedelta(minutes=11))
    await trips_repo.add_gps_log(db, trip.id, 10.800, 106.660, t0 + timedelta(minutes=29))
    await db.commit()
    result = await trips_service.complete_trip(db, trip, driver, lat=10.800, lng=106.660)
    assert result.trip.distance_km < Decimal("6")


async def test_ket_thuc_chuyen_bat_buoc_co_vi_tri(db, monkeypatch):
    monkeypatch.setattr(settings, "TRIP_COMPLETE_REQUIRE_POSITION", True)
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await create_trip(
        db,
        rider,
        driver,
        status=TripStatus.IN_PROGRESS,
        qr_verified=True,
        started_at=datetime.now(timezone.utc),
    )
    with pytest.raises(ConflictError, match="định vị"):
        await trips_service.complete_trip(db, trip, driver)
    # App nói đã tới nơi nhưng GPS cuối cùng máy chủ ghi vẫn ở xa: vẫn từ chối.
    await trips_repo.add_gps_log(db, trip.id, 10.776, 106.700, datetime.now(timezone.utc))
    await db.commit()
    with pytest.raises(ConflictError, match="cách điểm đến"):
        await trips_service.complete_trip(db, trip, driver, lat=10.800, lng=106.660)


async def test_phu_thu_don_xa_khai_khong_khop_gps_thi_khong_tra(db):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    t0 = datetime.now(timezone.utc) - timedelta(minutes=30)
    trip = await create_trip(
        db,
        rider,
        driver,
        status=TripStatus.IN_PROGRESS,
        started_at=t0 + timedelta(minutes=5),
        qr_verified=True,
    )
    trip.qr_verified_at = t0 + timedelta(minutes=5)
    trip.driver_to_pickup_distance_km = Decimal("12")  # khai đang ở xa 12 km lúc nhận
    trip.pickup_surcharge = settings.PICKUP_SURCHARGE_AMOUNT
    # Nhưng GPS đi đón cho thấy tài xế đứng ngay cạnh điểm đón.
    await trips_repo.add_gps_log(db, trip.id, 10.7765, 106.7005, t0)
    await trips_repo.add_gps_log(db, trip.id, 10.800, 106.660, t0 + timedelta(minutes=25))
    await db.commit()
    result = await trips_service.complete_trip(db, trip, driver, lat=10.800, lng=106.660)
    assert result.fare.pickup_surcharge == Decimal("0")
    assert len(await _reviews(db, "gps_spoofing")) == 1


# --- Quét mã QR -----------------------------------------------------------------


async def test_quet_qr_khi_tai_xe_o_xa_diem_don_bi_tu_choi(db):
    """Tài xế gửi ảnh mã QR cho người quen ở xa quét = chuyến ma. Tài xế phải ở điểm đón."""
    rider = await create_rider(db)
    driver, profile = await create_driver(db, qr_token="qr-token-test")
    profile.current_lat, profile.current_lng = FAR
    trip = await create_trip(db, rider, driver)
    with pytest.raises(ConflictError, match="cách điểm đón"):
        await trips_service.verify_qr(db, trip, rider, "qr-token-test")


async def test_khach_quet_qr_khi_o_xa_tai_xe_bi_tu_choi_va_ghi_nghi_ngo(db):
    rider = await create_rider(db)
    driver, _ = await create_driver(db, qr_token="qr-token-test")  # tài xế ở đúng điểm đón
    trip = await create_trip(db, rider, driver)
    with pytest.raises(ConflictError, match="xa nhau"):
        await trips_service.verify_qr(
            db, trip, rider, "qr-token-test", rider_lat=FAR[0], rider_lng=FAR[1]
        )
    assert len(await _reviews(db, "collusion")) == 1
    # Đứng cạnh nhau thì quét được.
    await trips_service.verify_qr(
        db, trip, rider, "qr-token-test", rider_lat=10.7761, rider_lng=106.7001
    )
    assert trip.status is TripStatus.IN_PROGRESS


# --- Huỷ chuyến -------------------------------------------------------------------


async def test_tai_xe_dung_yen_khong_an_phi_huy(db):
    """Nhận chuyến rồi đứng yên chờ khách sốt ruột huỷ: không có công thì không có phí."""
    rider = await create_rider(db)
    driver, profile = await create_driver(db)
    profile.current_lat, profile.current_lng = FAR
    trip = await create_trip(db, rider, driver)
    trip.matched_at = datetime.now(timezone.utc) - timedelta(minutes=20)
    trip.driver_to_pickup_distance_km = Decimal("17")
    await db.commit()
    await trips_service.cancel_trip(db, trip, rider, "đợi lâu quá")
    assert trip.cancellation_fee == Decimal("0")


async def test_tai_xe_da_toi_thi_khach_huy_muon_van_chiu_phi(db):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)  # đang ở điểm đón
    trip = await create_trip(db, rider, driver)
    trip.matched_at = datetime.now(timezone.utc) - timedelta(minutes=20)
    await db.commit()
    await trips_service.cancel_trip(db, trip, rider, "đổi ý")
    assert trip.cancellation_fee == settings.CANCELLATION_FEE


async def test_bao_da_toi_khi_con_o_xa_bi_tu_choi(db):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await create_trip(db, rider, driver)
    with pytest.raises(ConflictError, match="còn cách"):
        await trips_service.mark_driver_arrived(db, trip, driver, FAR[0], FAR[1])


async def test_tai_xe_huy_giua_chuyen_vao_hang_cho_nghi_thanh_toan_ngoai_app(db):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await create_trip(
        db,
        rider,
        driver,
        status=TripStatus.IN_PROGRESS,
        qr_verified=True,
        started_at=datetime.now(timezone.utc),
    )
    await trips_service.cancel_trip(db, trip, driver, "khách xuống giữa đường")
    items = await _reviews(db, "off_app_payment")
    assert len(items) == 1 and items[0].details["hold_payout"] is True


# --- Tiền ---------------------------------------------------------------------------


async def test_rut_tien_khong_vuot_so_du_va_bi_giu_khi_dang_bi_kiem_tra(db):
    driver, _ = await create_driver(db)
    db.add(
        DriverWallet(
            driver_id=driver.id, available_balance=Decimal("50000"), pending_balance=Decimal("0")
        )
    )
    await db.commit()
    await payments_service.withdraw(db, driver.id, Decimal("50000"))
    with pytest.raises(ConflictError, match="không đủ"):
        await payments_service.withdraw(db, driver.id, Decimal("50000"))

    wallet = await db.get(DriverWallet, driver.id)
    wallet.available_balance = Decimal("80000")
    db.add(
        FraudReviewQueue(
            driver_id=driver.id, reason="test", details={"kind": "collusion", "hold_payout": True}
        )
    )
    await db.commit()
    with pytest.raises(ConflictError, match="kiểm tra"):
        await payments_service.withdraw(db, driver.id, Decimal("10000"))

    item = (await db.execute(select(FraudReviewQueue))).scalar_one()
    item.status = FraudReviewStatus.CLEARED
    await db.commit()
    await payments_service.withdraw(db, driver.id, Decimal("10000"))


# --- Thưởng -------------------------------------------------------------------------


async def _settled(db, rider, driver, *, km="5", minutes=15):
    trip = await create_trip(db, rider, driver, status=TripStatus.COMPLETED)
    trip.completed_at = datetime.now(timezone.utc)
    trip.distance_km = Decimal(km)
    trip.duration_minutes = minutes
    trip.final_fare = Decimal("100000")
    await db.commit()
    return trip


async def test_thuong_khong_dem_chuyen_qua_ngan_va_gioi_han_moi_khach(db):
    driver, _ = await create_driver(db)
    quen = await create_rider(db, phone="0911000101")
    for _ in range(6):  # một khách quen đi 6 chuyến: chỉ góp 2
        await _settled(db, quen, driver)
    for i in range(3):  # 3 chuyến 300m của khách khác: không tính
        await _settled(
            db, await create_rider(db, phone=f"09110002{i:02d}"), driver, km="0.3", minutes=2
        )
    period = incentives_service.day_period(datetime.now(timezone.utc))
    assert (
        await incentives_service.count_trips(db, driver.id, period)
        == settings.INCENTIVE_MAX_TRIPS_PER_RIDER
    )
    assert await incentives_service.evaluate(db, driver.id) == []


async def test_cung_mot_cap_khach_tai_xe_chay_lien_tuc_bi_dua_vao_hang_cho(db):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    for _ in range(settings.COLLUSION_PAIR_TRIPS_PER_DAY - 1):
        await _settled(db, rider, driver)
    trip = await create_trip(
        db,
        rider,
        driver,
        status=TripStatus.IN_PROGRESS,
        qr_verified=True,
        started_at=datetime.now(timezone.utc) - timedelta(minutes=15),
    )
    await trips_service.complete_trip(db, trip, driver, lat=10.800, lng=106.660)
    assert len(await _reviews(db, "collusion")) == 1


# --- Khuyến mãi -----------------------------------------------------------------------


async def test_ma_chuyen_dau_khong_ap_cho_chuyen_ao_va_khong_thuong_gioi_thieu(db):
    ban_cu = await create_rider(db, phone="0911000301")
    ban_moi = await create_rider(db, phone="0911000302")
    driver, _ = await create_driver(db)
    ref = await promo_service.ensure_referral_promotion(db, ban_cu)
    await db.commit()
    trip = await create_trip(
        db,
        ban_moi,
        driver,
        status=TripStatus.IN_PROGRESS,
        qr_verified=True,
        started_at=datetime.now(timezone.utc) - timedelta(minutes=1),
    )
    trip.estimated_fare = Decimal("60000")
    await promo_service.reserve(db, ban_moi, trip, ref.code)
    await db.commit()
    # Chuyến 1 phút, không có GPS, quãng đường mặc định ngắn.
    trip.optimal_distance_km = Decimal("0.3")
    await db.commit()
    await trips_service.complete_trip(db, trip, driver)
    assert trip.discount_amount == Decimal("0")
    assert (await db.execute(select(ReferralReward))).first() is None


async def test_khong_giu_hai_ma_chuyen_dau_cung_luc(db):
    rider = await create_rider(db)
    db.add(Promotion(code="DAU1", title="a", amount_off=Decimal("10000"), first_trip_only=True))
    db.add(Promotion(code="DAU2", title="b", amount_off=Decimal("10000"), first_trip_only=True))
    await db.commit()
    t1 = await create_trip(db, rider, status=TripStatus.MATCHING)
    t1.estimated_fare = Decimal("90000")
    await promo_service.reserve(db, rider, t1, "DAU1")
    await db.commit()
    t2 = await create_trip(db, rider, status=TripStatus.MATCHING)
    t2.estimated_fare = Decimal("90000")
    from app.core.exceptions import AppError

    with pytest.raises(AppError, match="chuyến đầu"):
        await promo_service.reserve(db, rider, t2, "DAU2")


async def test_tai_xe_cho_nhieu_khach_moi_dung_ma_chuyen_dau_bi_dua_vao_hang_cho(db):
    driver, _ = await create_driver(db)
    db.add(Promotion(code="MOI", title="m", amount_off=Decimal("20000"), first_trip_only=True))
    await db.commit()
    for i in range(settings.FIRST_TRIP_PROMO_RIDERS_PER_DRIVER_DAY):
        rider = await create_rider(db, phone=f"09110004{i:02d}")
        trip = await create_trip(
            db,
            rider,
            driver,
            status=TripStatus.IN_PROGRESS,
            qr_verified=True,
            started_at=datetime.now(timezone.utc) - timedelta(minutes=15),
        )
        trip.estimated_fare = Decimal("150000")
        await promo_service.reserve(db, rider, trip, "MOI")
        await db.commit()
        await trips_service.complete_trip(db, trip, driver, lat=10.800, lng=106.660)
    assert len(await _reviews(db, "promo_abuse")) == 1


# --- Quyền riêng tư ---------------------------------------------------------------------


async def test_het_chuyen_khach_khong_xem_duoc_vi_tri_tai_xe(api_client, db):
    from app.core.security import create_access_token

    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await create_trip(db, rider, driver, status=TripStatus.COMPLETED)
    token = create_access_token(str(rider.id), rider.role.value)
    resp = await api_client.get(
        f"/api/v1/rider/trips/{trip.id}/driver-location",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"lat": None, "lng": None}
