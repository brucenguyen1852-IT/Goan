"""Khuyến mãi: khách trả ít hơn, tài xế KHÔNG bị trừ, đối soát vẫn cân; huỷ chuyến trả lại lượt."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.core.constants import TripStatus
from app.core.exceptions import AppError
from app.domains.payments import service as payments_service
from app.domains.payments.models import Payment
from app.domains.promotions import service as promo_service
from app.domains.promotions.models import Promotion, PromotionRedemption, ReferralReward
from app.domains.trips import repository as trips_repo
from app.domains.trips import service as trips_service
from tests.conftest import create_driver, create_rider, create_trip


async def _promo(db, **kw) -> Promotion:
    p = Promotion(code=kw.pop("code", "TEST20"), title="Test", **kw)
    db.add(p)
    await db.commit()
    return p


def test_tinh_giam_theo_phan_tram_co_tran_va_khong_vuot_cuoc():
    p = Promotion(code="X", title="x", percent_off=50, max_discount=Decimal("50000"))
    assert promo_service.compute_discount(p, Decimal("80000")) == Decimal("40000")
    assert promo_service.compute_discount(p, Decimal("300000")) == Decimal("50000")
    q = Promotion(code="Y", title="y", amount_off=Decimal("30000"))
    assert promo_service.compute_discount(q, Decimal("20000")) == Decimal("20000")


async def test_dieu_kien_dung_ma(db):
    rider = await create_rider(db)
    await _promo(db, code="MIN100", amount_off=Decimal("20000"), min_fare=Decimal("100000"))
    with pytest.raises(AppError, match="100.000đ"):
        await promo_service.quote(db, rider, "min100", Decimal("90000"))
    q = await promo_service.quote(db, rider, " min 100 ", Decimal("120000"))
    assert q.discount == Decimal("20000")
    with pytest.raises(AppError, match="không đúng"):
        await promo_service.quote(db, rider, "KHONGCO", Decimal("120000"))
    await _promo(
        db,
        code="HETHAN",
        amount_off=Decimal("1"),
        ends_at=datetime.now(timezone.utc) - timedelta(days=1),
    )
    with pytest.raises(AppError, match="hết hạn"):
        await promo_service.quote(db, rider, "HETHAN", Decimal("120000"))


async def _in_progress(db, rider, driver):
    trip = await create_trip(
        db,
        rider,
        driver,
        status=TripStatus.IN_PROGRESS,
        started_at=datetime.now(timezone.utc) - timedelta(minutes=20),
        qr_verified=True,
    )
    trip.estimated_fare = Decimal("150000")
    now = datetime.now(timezone.utc)
    await trips_repo.add_gps_log(db, trip.id, 10.776, 106.700, now)
    await trips_repo.add_gps_log(db, trip.id, 10.800, 106.660, now)
    await db.commit()
    return trip


async def test_chot_chuyen_khach_tra_sau_giam_tai_xe_nhan_du(db):
    rider = await create_rider(db)
    driver, _ = await create_driver(db, qr_token="qr")
    await _promo(db, code="GIAM30", amount_off=Decimal("30000"))
    trip = await _in_progress(db, rider, driver)
    await promo_service.reserve(db, rider, trip, "GIAM30")
    await db.commit()

    result = await trips_service.complete_trip(db, trip, driver)
    payment = (await db.execute(select(Payment))).scalar_one()
    assert trip.discount_amount == Decimal("30000")
    assert payment.amount == result.fare.final_fare - Decimal("30000")
    # Phần tài xế tính trên cước gộp, không bị khuyến mãi kéo xuống.
    assert result.fare.driver_payout == trip.driver_payout
    red = (await db.execute(select(PromotionRedemption))).scalar_one()
    assert red.status == "applied" and red.discount_amount == Decimal("30000")

    trip.completed_at = datetime.now(timezone.utc)
    await db.commit()
    report = await payments_service.run_daily_reconciliation(
        db, report_date=trip.completed_at.date()
    )
    assert report.fare_payment_diff == Decimal("0"), report.details


async def test_huy_chuyen_tra_lai_luot_dung_ma(db):
    rider = await create_rider(db)
    await _promo(db, code="MOTLAN", amount_off=Decimal("10000"), per_user_limit=1)
    trip = await create_trip(db, rider, None, status=TripStatus.MATCHING)
    trip.estimated_fare = Decimal("120000")
    await promo_service.reserve(db, rider, trip, "MOTLAN")
    await db.commit()
    with pytest.raises(AppError, match="hết lượt"):
        await promo_service.quote(db, rider, "MOTLAN", Decimal("120000"))

    await trips_service.cancel_trip(db, trip, rider, "đổi ý")
    assert trip.discount_amount == Decimal("0")
    q = await promo_service.quote(db, rider, "MOTLAN", Decimal("120000"))
    assert q.discount == Decimal("10000")


async def test_gioi_thieu_ban_ban_moi_giam_nguoi_gioi_thieu_nhan_voucher(db):
    referrer = await create_rider(db, phone="0900000011")
    friend = await create_rider(db, phone="0900000012")
    driver, _ = await create_driver(db, qr_token="qr")
    ref = await promo_service.ensure_referral_promotion(db, referrer)
    await db.commit()

    with pytest.raises(AppError, match="chính bạn"):
        await promo_service.quote(db, referrer, ref.code, Decimal("150000"))

    trip = await _in_progress(db, friend, driver)
    await promo_service.reserve(db, friend, trip, ref.code)
    await db.commit()
    await trips_service.complete_trip(db, trip, driver)

    reward = (await db.execute(select(ReferralReward))).scalar_one()
    assert reward.referrer_user_id == referrer.id
    voucher = await db.get(Promotion, reward.reward_promotion_id)
    assert voucher.kind == "reward" and voucher.owner_user_id == referrer.id
    # Voucher chỉ chủ nhân dùng được; người bạn không dùng được, và mã giới thiệu chỉ cho chuyến đầu.
    assert (await promo_service.quote(db, referrer, voucher.code, Decimal("100000"))).discount > 0
    with pytest.raises(AppError):
        await promo_service.quote(db, friend, voucher.code, Decimal("100000"))
    with pytest.raises(AppError, match="chuyến đầu"):
        await promo_service.quote(db, friend, ref.code, Decimal("150000"))


async def test_voucher_hom_nay_chi_hien_ma_duoc_chon_dang_trong_gio(db):
    rider = await create_rider(db)
    now = datetime.now(timezone.utc)
    await _promo(
        db,
        code="HOMNAY",
        percent_off=20,
        featured=True,
        starts_at=now - timedelta(hours=1),
        ends_at=now + timedelta(hours=5),
        total_limit=100,
    )
    await _promo(
        db,
        code="MAINAY",
        percent_off=20,
        featured=True,
        starts_at=now + timedelta(days=1),
        ends_at=now + timedelta(days=2),
    )
    await _promo(db, code="THUONG", percent_off=10)  # không gắn trang chủ
    await _promo(
        db, code="HETHAN", percent_off=10, featured=True, ends_at=now - timedelta(minutes=1)
    )
    rows = await promo_service.today_for(db, rider)
    assert [(p.code, reason, remaining) for p, reason, remaining in rows] == [("HOMNAY", None, 100)]


async def test_nhan_ban_voucher_sang_ngay_mai(db, api_client):
    from tests.domains.test_iam import staff_headers

    now = datetime.now(timezone.utc)
    await _promo(
        db,
        code="DEM1912",
        percent_off=30,
        max_discount=Decimal("40000"),
        featured=True,
        starts_at=now,
        ends_at=now + timedelta(hours=8),
    )
    h = await staff_headers(db, api_client, roles=["super_admin"])
    r = await api_client.post(
        "/api/v1/ops/promotions/DEM1912/copy",
        json={
            "code": "dem2012",
            "starts_at": (now + timedelta(days=1)).isoformat(),
            "ends_at": (now + timedelta(days=1, hours=8)).isoformat(),
        },
        headers=h,
    )
    assert r.status_code == 201, r.text
    assert (
        r.json()["code"] == "DEM2012"
        and r.json()["featured"] is True
        and r.json()["percent_off"] == 30
    )
    off = await api_client.post(
        "/api/v1/ops/promotions/DEM2012/featured", json={"featured": False}, headers=h
    )
    assert off.json()["featured"] is False
