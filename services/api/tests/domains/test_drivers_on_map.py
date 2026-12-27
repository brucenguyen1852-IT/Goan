"""Bản đồ "Tài xế quanh đây" ở app khách.

Ai đăng ký tài khoản khách cũng gọi được endpoint này, nên phần quan trọng nhất là những gì nó
KHÔNG được trả về.
"""

import json
import uuid

import pytest

from app.config import settings
from app.core.constants import OnlineStatus
from app.core.geo import haversine_m
from app.core.security import create_access_token
from app.domains.matching import service as matching
from app.redis_client import DRIVER_GEO_KEY
from tests.conftest import create_driver, create_rider

pytestmark = [pytest.mark.integration]

LAT, LNG = 10.7760, 106.7000


async def _put(db, redis, km: float, status: OnlineStatus = OnlineStatus.ONLINE):
    driver, profile = await create_driver(db, phone=f"09{uuid.uuid4().int % 10**8:08d}")
    profile.online_status = status
    profile.current_lat, profile.current_lng = LAT + km / 111.0, LNG
    await db.commit()
    await redis.geoadd(DRIVER_GEO_KEY, [LNG, profile.current_lat, str(driver.id)])
    return driver, profile


async def test_chi_dem_tai_xe_dang_ranh_trong_3km(db, fake_redis):
    """Đỏ khi đếm cả người đang chở khách hay ở ngoài 3 km: khách tưởng đông xe mà đặt không ai nhận."""
    await _put(db, fake_redis, 1)
    await _put(db, fake_redis, 2.6)
    await _put(db, fake_redis, 3.4)
    await _put(db, fake_redis, 1, OnlineStatus.ON_TRIP)
    await _put(db, fake_redis, 1, OnlineStatus.OFFLINE)

    count, spots = await matching.drivers_on_map(db, fake_redis, lat=LAT, lng=LNG)

    assert count == 2
    assert len(spots) == 2


@pytest.mark.security
async def test_vi_tri_tra_ve_gan_dung_va_khong_doi_giua_cac_lan_hoi(db, fake_redis):
    """Đỏ khi trả đúng toạ độ, hoặc rải ngẫu nhiên mỗi lần: hỏi nhiều lần lấy trung bình là ra chỗ thật."""
    _, profile = await _put(db, fake_redis, 1)

    first = (await matching.drivers_on_map(db, fake_redis, lat=LAT, lng=LNG))[1]
    again = (await matching.drivers_on_map(db, fake_redis, lat=LAT + 0.003, lng=LNG))[1]
    # Nhích vài mét trong cùng ô thì ghim đứng yên: không lộ là đang di chuyển.
    before = matching._blurred(profile.user_id, 10.78001, 106.70001)
    after = matching._blurred(profile.user_id, 10.78003, 106.70003)

    assert first == again
    assert before == after
    assert first[0] != (profile.current_lat, profile.current_lng)
    off = haversine_m(*first[0], profile.current_lat, profile.current_lng)
    assert off <= settings.DRIVER_MAP_CELL_M * 1.5


@pytest.mark.security
async def test_khong_lo_danh_tinh_tai_xe(api_client, db, fake_redis):
    """Đỏ khi thêm mã, tên hay số điện thoại vào phản hồi: đủ để tìm tới rủ tài xế đi riêng."""
    driver, _ = await _put(db, fake_redis, 1)
    rider = await create_rider(db)
    token = create_access_token(str(rider.id), "rider")

    r = await api_client.get(
        "/api/v1/rider/matching/around",
        params={"lat": LAT, "lng": LNG},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert r.status_code == 200
    body = r.json()
    assert body["count"] == 1 and body["radius_km"] == 3
    assert set(body["spots"][0]) == {"lat", "lng"}
    assert str(driver.id) not in json.dumps(body) and driver.phone not in json.dumps(body)


@pytest.mark.security
async def test_tai_xe_khong_xem_duoc_ban_do_cua_khach(api_client, db, fake_redis):
    """Đỏ khi bỏ kiểm quyền: tài xế soi được chỗ đứng của người khác để tranh khách."""
    driver, _ = await _put(db, fake_redis, 1)
    token = create_access_token(str(driver.id), "driver")

    r = await api_client.get(
        "/api/v1/matching/around",
        params={"lat": LAT, "lng": LNG},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert r.status_code == 403


async def test_dong_tai_xe_thi_dem_du_nhung_gioi_han_so_ghim(db, fake_redis, monkeypatch):
    """Đỏ khi con số bị cắt theo số ghim: đông mà báo ít."""
    monkeypatch.setattr(settings, "DRIVER_MAP_MAX_PINS", 2)
    for km in (0.5, 1, 1.5):
        await _put(db, fake_redis, km)

    count, spots = await matching.drivers_on_map(db, fake_redis, lat=LAT, lng=LNG)

    assert count == 3 and len(spots) == 2


@pytest.mark.security
async def test_khong_do_duoc_cho_that_bang_cach_dich_diem_hoi(db, fake_redis):
    """Đỏ khi lọc 3 km theo toạ độ thật: mép vòng tròn lúc con số đổi sẽ chỉ ra đúng chỗ tài xế."""
    _, profile = await _put(db, fake_redis, 0)
    spot = matching._blurred(profile.user_id, profile.current_lat, profile.current_lng)
    limit = settings.DRIVER_MAP_RADIUS_KM * 1000

    for i in range(60):
        lat = LAT + (2.7 + i * 0.01) / 111.0
        count, _ = await matching.drivers_on_map(db, fake_redis, lat=lat, lng=LNG)
        assert count == (haversine_m(lat, LNG, *spot) <= limit)
