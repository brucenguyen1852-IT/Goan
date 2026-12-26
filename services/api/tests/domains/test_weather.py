"""Thời tiết cho cảnh nền: chỉ là trang trí nên không bao giờ được làm hỏng app hay lộ vị trí."""

import pytest

from app.core.constants import UserRole
from app.core.security import create_access_token
from app.integrations import weather
from app.integrations.weather import Weather, condition_from_wmo
from tests.conftest import create_rider


@pytest.mark.unit
@pytest.mark.parametrize(
    "code,scene",
    [(0, "clear"), (1, "clear"), (2, "partly"), (3, "cloudy"), (45, "fog"), (48, "fog"),
     (51, "drizzle"), (61, "rain"), (65, "rain"), (80, "rain"), (82, "rain"), (95, "storm"),
     (99, "storm")],
)  # fmt: skip
def test_ma_thoi_tiet_ra_dung_canh(code, scene):
    """QA-WX-01. Đỏ khi trời dông mà app vẽ nắng."""
    assert condition_from_wmo(code) == scene


@pytest.fixture
def headers_of():
    return lambda user: {
        "Authorization": f"Bearer {create_access_token(str(user.id), UserRole.RIDER.value)}"
    }


@pytest.mark.api
async def test_ca_khu_vuc_dung_chung_mot_lan_hoi_va_khong_gui_vi_tri_that(
    api_client, db, headers_of, monkeypatch
):
    """QA-WX-02. Vị trí khách là dữ liệu cá nhân: ra ngoài chỉ được là ô ~11 km."""
    calls = []

    async def fake(lat, lng):
        calls.append((lat, lng))
        return Weather(condition="rain", temp_c=24, sunrise=1, sunset=2)

    monkeypatch.setattr(weather, "fetch_weather", fake)
    h = headers_of(await create_rider(db))
    a = await api_client.get("/api/v1/rider/weather?lat=16.06781&lng=108.22123", headers=h)
    b = await api_client.get("/api/v1/rider/weather?lat=16.05432&lng=108.20222", headers=h)
    assert a.json() == b.json() == {"condition": "rain", "temp_c": 24, "sunrise": 1, "sunset": 2}
    assert calls == [(16.1, 108.2)]


@pytest.mark.api
async def test_nguon_thoi_tiet_chet_thi_van_tra_200_trong(api_client, db, headers_of, monkeypatch):
    """QA-WX-03. Nguồn ngoài chết thì trang chủ vẫn mở, chỉ là trời vẽ theo giờ."""
    calls = []

    async def dead(lat, lng):
        calls.append(1)

    monkeypatch.setattr(weather, "fetch_weather", dead)
    h = headers_of(await create_rider(db))
    for _ in range(2):
        r = await api_client.get("/api/v1/rider/weather?lat=16&lng=108", headers=h)
        assert r.status_code == 200 and r.json()["condition"] is None
    assert len(calls) == 1
