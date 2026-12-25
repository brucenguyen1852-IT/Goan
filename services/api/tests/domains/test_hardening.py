"""Các lỗi hệ thống tìm được ở lần rà soát 25/12/2026 — mỗi bài chặn một lỗi quay lại."""

import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from app.config import settings
from app.core.constants import TripStatus
from app.core.idempotency import is_protected
from app.core.logging import RedactTokenFilter
from app.domains.payments import service as payments_service
from app.domains.trips import repository as trips_repo
from app.domains.trips import service as trips_service
from tests.conftest import create_driver, create_rider, create_trip


@pytest.mark.money
def test_dat_chuyen_qua_duong_dan_cua_app_khach_cung_duoc_khu_trung():
    """QA-HARD-01: app gọi /api/v1/rider/trips, danh sách bảo vệ chỉ có /api/v1/trips."""
    assert is_protected("POST", "/api/v1/trips")
    assert is_protected("POST", "/api/v1/rider/trips")
    assert not is_protected("POST", "/api/v1/rider/trips/x/gps-ping")


@pytest.mark.security
def test_token_websocket_khong_lot_vao_log():
    """QA-HARD-02: uvicorn ghi nguyên đường dẫn /ws?token=…; đọc được log là đăng nhập được thay."""
    record = logging.LogRecord(
        "uvicorn.error", logging.INFO, "", 0, '%s - "WebSocket %s" [accepted]',
        ("1.2.3.4", "/ws?token=eyJhbGciOi.abc.def&x=1"), None,
    )  # fmt: skip
    RedactTokenFilter().filter(record)
    text = record.getMessage()
    assert "eyJ" not in text
    assert "token=***&x=1" in text


def _diem(lat: float, lng: float, giay: int):
    from app.domains.trips.models import TripGpsLog

    return TripGpsLog(
        lat=lat, lng=lng, recorded_at=datetime.now(timezone.utc) + timedelta(seconds=giay)
    )


@pytest.mark.money
def test_xe_dung_yen_gps_rung_khong_thanh_km_tinh_tien():
    """QA-HARD-03: 10 phút kẹt xe, GPS rung ±5 m mỗi 3 giây = vài km ảo nếu cộng hết."""
    rung = [_diem(16.06 + (0.00004 if i % 2 else 0), 108.22, i * 3) for i in range(200)]
    assert trips_repo.total_gps_distance_km(rung) == Decimal("0.00")


@pytest.mark.money
def test_xe_bo_cham_van_duoc_tinh_du_quang_duong():
    """QA-HARD-04: lọc rung không được ăn bớt km thật của tài xế. 200 bước, mỗi bước ~5,6 m."""
    cham = [_diem(16.06 + i * 0.00005, 108.22, i * 3) for i in range(201)]
    assert abs(trips_repo.total_gps_distance_km(cham) - Decimal("1.11")) <= Decimal("0.02")


@pytest.mark.money
async def test_doi_soat_cat_ngay_theo_gio_viet_nam(db):
    """QA-HARD-05: chuyến 01:30 sáng thuộc về ngày hôm đó, không phải ngày hôm trước."""
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await create_trip(db, rider, driver, status=TripStatus.COMPLETED)
    tz = ZoneInfo(settings.LOCAL_TZ)
    ngay = (datetime.now(tz) - timedelta(days=2)).date()
    trip.completed_at = datetime(ngay.year, ngay.month, ngay.day, 1, 30, tzinfo=tz).astimezone(
        timezone.utc
    )
    trip.final_fare = Decimal("200000")
    await db.commit()

    dung = await payments_service.run_daily_reconciliation(db, ngay)
    truoc = await payments_service.run_daily_reconciliation(db, ngay - timedelta(days=1))

    assert dung.total_trips == 1
    assert truoc.total_trips == 0


@pytest.mark.security
async def test_so_dien_thoai_chi_hien_khi_chuyen_dang_dien_ra(db):
    """QA-HARD-06: hết chuyến mà vẫn xem được số của nhau là lộ thông tin cá nhân vĩnh viễn."""
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await create_trip(db, rider, driver, status=TripStatus.DRIVER_ARRIVING)

    cua_khach = await trips_service.contact_card(db, trip, rider)
    cua_tai = await trips_service.contact_card(db, trip, driver)
    assert cua_khach.phone == driver.phone and cua_khach.name == driver.full_name
    assert cua_khach.rating_avg is None, "Chưa ai đánh giá thì không hiện 5,0 sao"
    assert cua_tai.phone == rider.phone

    trip.status = TripStatus.COMPLETED
    await db.commit()
    assert (await trips_service.contact_card(db, trip, rider)).phone is None
    assert (await trips_service.contact_card(db, trip, driver)).phone is None


@pytest.mark.security
@pytest.mark.parametrize(
    "data,ext",
    [
        (b"\xff\xd8\xff\xe0" + b"0" * 20, "jpg"),
        (b"\x89PNG\r\n\x1a\n" + b"0" * 20, "png"),
        (b"RIFF\x00\x00\x00\x00WEBPVP8 ", "webp"),
        (b"\x00\x00\x00\x18ftypheic" + b"0" * 20, "heic"),
        (b"<html><script>alert(1)</script>", None),
        (b"%PDF-1.7", None),
    ],
)
def test_nhan_dang_anh_theo_noi_dung(data, ext):
    """QA-HARD-07: khai "image/jpeg" nhưng bên trong là trang HTML thì không được lưu."""
    from app.core.images import sniff

    assert sniff(data) == ext
