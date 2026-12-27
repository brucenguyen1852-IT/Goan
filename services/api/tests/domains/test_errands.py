"""Đưa xe đi việc: đặt, chờ, trả xe, tính tiền. Và mức chia mới giữa tài xế với nền tảng."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from app.config import settings
from app.core.constants import TimeBand, TripStatus
from app.core.exceptions import AppError, ConflictError, PermissionDeniedError
from app.core.security import create_access_token
from app.core.timeutil import ensure_utc
from app.domains.contracts import content
from app.domains.matching import service as matching_service
from app.domains.pricing.service import calculate_fare
from app.domains.promotions import service as promo_service
from app.domains.trips import errands
from app.domains.trips import service as trips_service
from app.domains.trips.models import TripGpsLog
from app.domains.trips.schemas import TripCreate
from tests.conftest import create_driver, create_rider, create_trip

HOME = {"lat": 10.776, "lng": 106.700}
GARAGE = {"lat": 10.800, "lng": 106.660}


def _tomorrow(hour: int) -> datetime:
    local = datetime.now(ZoneInfo(settings.LOCAL_TZ)) + timedelta(days=1)
    return local.replace(hour=hour, minute=0, second=0, microsecond=0)


def _order(hour: int = 9, **extra) -> TripCreate:
    return TripCreate(
        pickup=HOME,
        pickup_address="12 Lê Lợi",
        dropoff=HOME,
        scheduled_at=_tomorrow(hour),
        errand={"type": "inspection", "stop": GARAGE, "stop_address": "Trạm đăng kiểm"},
        **extra,
    )


async def _running(db, rider, driver, *, km: str = "14.00", minutes_ago: int = 120):
    """Chuyến đưa xe đi việc đã nhận xe, đang trên đường tới gara."""
    start = datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)
    trip = await create_trip(
        db,
        rider,
        driver,
        status=TripStatus.IN_PROGRESS,
        optimal_distance_km=Decimal(km),
        started_at=start,
        qr_verified=True,
    )
    trip.matched_at = trip.qr_verified_at = start
    trip.service, trip.errand_type = errands.ERRAND, "maintenance"
    trip.errand_tariff = errands.current_tariff()
    trip.driver_share_rate = settings.DRIVER_FARE_SHARE
    trip.dropoff_lat, trip.dropoff_lng = trip.pickup_lat, trip.pickup_lng
    trip.stop_lat, trip.stop_lng = GARAGE["lat"], GARAGE["lng"]
    await db.commit()
    return trip


@pytest.mark.money
async def test_gia_bao_luc_dat_la_tron_goi_ca_di_lan_ve(db):
    """Đỏ khi chỉ tính một lượt, hoặc khi giờ đêm/cao điểm lọt vào giá trọn gói."""
    rider = await create_rider(db)
    trip, fare = await trips_service.create_trip(db, rider, _order())
    assert (trip.service, trip.errand_type) == ("errand", "inspection")
    assert (trip.dropoff_lat, trip.dropoff_lng) == (trip.pickup_lat, trip.pickup_lng)
    assert trip.dropoff_address == "12 Lê Lợi"
    over = trip.distance_km - settings.ERRAND_INCLUDED_KM
    assert over > 0
    exact = settings.ERRAND_BASE_PRICE + over * settings.ERRAND_PRICE_PER_KM
    assert abs(fare.final_fare - exact) <= settings.FARE_ROUND_TO / 2
    assert trip.time_band is TimeBand.NORMAL


async def test_ngoai_gio_gara_mo_cua_thi_khong_nhan_viec(db):
    rider = await create_rider(db)
    for hour in (settings.ERRAND_START_HOUR - 1, settings.ERRAND_END_HOUR):
        with pytest.raises(AppError, match="nhận từ"):
            await trips_service.create_trip(db, rider, _order(hour))


@pytest.mark.money
async def test_khong_ap_ma_uu_dai_cho_viec_dua_xe(db):
    rider = await create_rider(db)
    with pytest.raises(AppError, match="Mã ưu đãi"):
        await trips_service.create_trip(db, rider, _order(promo_code="GIAM30"))


async def test_noi_lam_viec_trung_cho_nhan_xe_thi_tu_choi(db):
    rider = await create_rider(db)
    order = _order()
    order.errand.stop.lat, order.errand.stop.lng = HOME["lat"], HOME["lng"]
    with pytest.raises(AppError, match="trùng"):
        await trips_service.create_trip(db, rider, order)


@pytest.mark.security
async def test_vua_nhan_xe_khong_ket_thuc_ngay_duoc(db):
    """Điểm trả trùng điểm nhận: thiếu chặng giữa là ăn cước mà xe chưa lăn bánh."""
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await _running(db, rider, driver)
    with pytest.raises(ConflictError, match="nơi làm việc"):
        await trips_service.complete_trip(db, trip, driver, **HOME)


@pytest.mark.security
async def test_bao_da_toi_phai_o_gan_noi_lam_viec(db):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    other, _ = await create_driver(db, phone="0900000009", qr_token="qr-khac")
    trip = await _running(db, rider, driver)
    with pytest.raises(ConflictError, match="còn cách"):
        await errands.mark_arrived(db, trip, driver, **HOME)
    with pytest.raises(PermissionDeniedError):
        await errands.mark_arrived(db, trip, other, **GARAGE)
    with pytest.raises(ConflictError, match="đã tới"):
        await errands.mark_done(db, trip, driver, **GARAGE)
    ride = await create_trip(db, rider, driver, status=TripStatus.IN_PROGRESS)
    with pytest.raises(ConflictError, match="không phải"):
        await errands.mark_arrived(db, ride, driver, **GARAGE)


@pytest.mark.money
async def test_tien_tinh_theo_gia_da_bao_cong_phut_cho_vuot(db):
    """GPS rung ở gara hay thợ chạy thử xe không được thành tiền; phí chờ về hết tài xế."""
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await _running(db, rider, driver)
    await errands.mark_arrived(db, trip, driver, **GARAGE)
    now = datetime.now(timezone.utc)
    trip.errand_arrived_at = now - timedelta(minutes=settings.ERRAND_FREE_WAIT_MINUTES + 20)
    # Thợ chạy thử xe một vòng xa trong lúc chờ.
    for i, lat in enumerate((10.800, 10.900, 10.800)):
        when = now - timedelta(minutes=30 - i * 10)
        db.add(TripGpsLog(trip_id=trip.id, lat=lat, lng=106.660, recorded_at=when))
    await db.commit()
    await errands.mark_done(db, trip, driver, **GARAGE)
    assert trip.errand_wait_minutes == 20
    for at, when in (
        (HOME, now - timedelta(minutes=110)),
        (GARAGE, now - timedelta(minutes=95)),
        (HOME, datetime.now(timezone.utc)),
    ):
        db.add(TripGpsLog(trip_id=trip.id, recorded_at=when, **at))
    await db.commit()

    result = await trips_service.complete_trip(db, trip, driver, **HOME)
    wait = settings.ERRAND_WAIT_FEE_PER_MINUTE * 20
    package = Decimal("190000")  # 150.000 + 4 km vượt x 10.000
    assert result.fare.final_fare == package + wait
    assert result.fare.driver_payout == package * settings.DRIVER_FARE_SHARE + wait
    assert result.route_deviation_detected is False
    assert 0 < trip.distance_km < 14  # vòng chạy thử 22 km không lẫn vào

    again = await trips_service.complete_trip(db, trip, driver, **HOME)
    assert again.fare.final_fare == result.fare.final_fare


@pytest.mark.money
async def test_quen_bam_xong_viec_thi_khach_khong_tra_tien_doan_duong_ve(db):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await _running(db, rider, driver, minutes_ago=200)
    now = datetime.now(timezone.utc)
    trip.errand_arrived_at = now - timedelta(minutes=150)
    db.add(TripGpsLog(trip_id=trip.id, recorded_at=now - timedelta(minutes=80), **GARAGE))
    db.add(TripGpsLog(trip_id=trip.id, recorded_at=now, **HOME))
    await db.commit()
    await errands.mark_done(db, trip, driver, **HOME)
    assert trip.errand_wait_minutes == 70 - settings.ERRAND_FREE_WAIT_MINUTES


@pytest.mark.money
async def test_phi_cho_co_tran_va_bam_lai_khong_doi(db):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await _running(db, rider, driver, minutes_ago=600)
    trip.errand_arrived_at = datetime.now(timezone.utc) - timedelta(minutes=500)
    await db.commit()
    await errands.mark_done(db, trip, driver, **GARAGE)
    assert trip.errand_wait_minutes == settings.ERRAND_WAIT_MAX_BILLABLE_MINUTES
    left = ensure_utc(trip.errand_left_at)
    await errands.mark_done(db, trip, driver, **GARAGE)
    assert ensure_utc(trip.errand_left_at) == left


@pytest.mark.money
async def test_doi_gia_sau_khi_dat_khong_doi_chuyen_da_dat(db, monkeypatch):
    """Khách hẹn trước vài ngày: tăng giá trong lúc đó mà tính giá mới là sai lời đã báo."""
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await _running(db, rider, driver)
    monkeypatch.setattr(settings, "ERRAND_BASE_PRICE", Decimal("500000"))
    monkeypatch.setattr(settings, "DRIVER_FARE_SHARE", Decimal("0.10"))
    await errands.mark_arrived(db, trip, driver, **GARAGE)
    await errands.mark_done(db, trip, driver, **GARAGE)
    result = await trips_service.complete_trip(db, trip, driver, **HOME)
    assert result.fare.final_fare == Decimal("190000")
    assert result.fare.driver_payout == Decimal("152000")


async def test_loi_moi_noi_ro_viec_va_tien_tai_xe_huong(db):
    rider = await create_rider(db)
    trip = await _running(db, rider, None)
    trip.estimated_fare = Decimal("190000")
    details = matching_service.offer_details(trip)
    assert details["service"] == "errand" and details["stop"]["lat"] == GARAGE["lat"]
    assert details["driver_payout"] == "152000"


async def test_khach_xem_gia_va_tai_xe_bam_qua_dung_chuoi_api(db, api_client):
    """Đỏ khi quên khai AUDIENCES hoặc khách gọi được nút của tài xế."""
    rider = await create_rider(db)
    driver, _ = await create_driver(db)

    def auth(u):
        return {"Authorization": f"Bearer {create_access_token(str(u.id), u.role.value)}"}

    body = {"pickup": HOME, "stop": GARAGE, "requested_at": _tomorrow(20).isoformat()}
    quote = (
        await api_client.post(
            "/api/v1/rider/pricing/errand-estimate", json=body, headers=auth(rider)
        )
    ).json()
    assert quote["available"] is False
    assert Decimal(quote["breakdown"]["final_fare"]) > settings.ERRAND_BASE_PRICE

    trip = await _running(db, rider, driver)
    url = f"/api/v1/driver/trips/{trip.id}/errand"
    denied = await api_client.post(f"{url}/arrived", json=GARAGE, headers=auth(rider))
    assert denied.status_code == 403
    for step, field in (("arrived", "errand_arrived_at"), ("done", "errand_left_at")):
        res = await api_client.post(f"{url}/{step}", json=GARAGE, headers=auth(driver))
        assert res.status_code == 200 and res.json()[field]


# --- Mức chia ------------------------------------------------------------


@pytest.mark.money
@pytest.mark.parametrize("km", ["1", "3.33", "7.77", "11", "42.19"])
def test_hai_phan_cong_lai_dung_bang_cuoc_khach_tra(km):
    """Trước đây 58% + 38% = 96%: 4% cước không thuộc về ai trong sổ."""
    fare = calculate_fare(
        distance_km=Decimal(km),
        duration_minutes=17,
        time_band=TimeBand.NIGHT,
        driver_to_pickup_distance_km=Decimal("7"),
        waiting_fee=Decimal("6000"),
    )
    assert fare.driver_payout + fare.platform_commission == fare.final_fare


@pytest.mark.money
def test_hop_dong_ghi_dung_muc_chia_dang_chay():
    text = dict(content.SECTIONS)["3. Thu nhập và phí"]
    assert f"nhận {int(settings.DRIVER_FARE_SHARE * 100)}% cước" in text


@pytest.mark.money
async def test_ma_gioi_thieu_cu_theo_muc_dang_hien_trong_app(db):
    rider = await create_rider(db)
    promo = await promo_service.ensure_referral_promotion(db, rider)
    promo.amount_off = Decimal("30000")
    await db.commit()
    again = await promo_service.ensure_referral_promotion(db, rider)
    assert again.id == promo.id and again.amount_off == settings.REFERRAL_FRIEND_DISCOUNT


@pytest.mark.money
def test_thuong_gioi_thieu_khong_vuot_phan_nen_tang_giu():
    """Mỗi đầu thưởng không được lớn hơn phần nền tảng giữ ở chuyến rẻ nhất, không thì càng đông càng lỗ."""
    fare = calculate_fare(distance_km=Decimal("1"), duration_minutes=5, time_band=TimeBand.NORMAL)
    assert fare.platform_commission >= settings.REFERRAL_FRIEND_DISCOUNT
    assert fare.platform_commission >= settings.REFERRAL_REWARD


async def test_link_theo_doi_chi_noi_xe_dang_toi_va_khong_lo_gi_them(db):
    """Người nhà xem link phải thấy gara, không phải nhà mình, khi xe đang trên đường đi."""
    from app.domains.safety import service as safety_service

    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await _running(db, rider, driver)
    trip.share_token, trip.errand_note = "link-thu", "giấy tờ ở hộc ghế phụ"
    await db.commit()
    out = await safety_service.public_track(db, "link-thu")
    assert out["dropoff"]["lat"] == GARAGE["lat"] and out["status_label"] == "Đang đưa xe đi"
    assert "hộc ghế" not in str(out)
    await errands.mark_arrived(db, trip, driver, **GARAGE)
    await errands.mark_done(db, trip, driver, **GARAGE)
    out = await safety_service.public_track(db, "link-thu")
    assert out["dropoff"]["lat"] == HOME["lat"] and out["status_label"] == "Đang đưa xe về"
