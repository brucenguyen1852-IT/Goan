"""Thời tiết cho cảnh nền: chỉ là trang trí nên không bao giờ được làm hỏng app hay lộ vị trí."""

from datetime import UTC, datetime, timedelta, timezone
from email.utils import format_datetime

import httpx
import pytest

from app.config import get_settings
from app.core.constants import UserRole
from app.core.security import create_access_token
from app.integrations import weather
from app.integrations.weather import Weather, condition_from_symbol, sun_times
from tests.conftest import create_rider


@pytest.mark.unit
@pytest.mark.parametrize(
    "symbol,scene",
    [("clearsky_day", "clear"), ("fair_night", "clear"), ("partlycloudy_day", "partly"),
     ("cloudy", "cloudy"), ("fog", "fog"), ("lightrain", "drizzle"),
     ("lightrainshowers_day", "drizzle"), ("rain", "rain"), ("heavyrainshowers_night", "rain"),
     ("rainandthunder", "storm"), ("lightrainshowersandthunder_day", "storm")],
)  # fmt: skip
def test_ma_thoi_tiet_ra_dung_canh(symbol, scene):
    """QA-WX-01. Đỏ khi trời dông mà app vẽ nắng."""
    assert condition_from_symbol(symbol) == scene


@pytest.mark.unit
@pytest.mark.parametrize("hour", [0, 5, 12, 23])
def test_gio_mat_troi_dung_ngay_hom_nay_o_viet_nam(hour):
    """QA-WX-04. Đỏ khi rạng sáng Việt Nam lại lấy giờ mọc của hôm qua (theo UTC): app vẽ đêm cả ngày.

    Mốc đối chiếu cho Đà Nẵng 26/12/2026 do MET Norway công bố: mọc 06:12, lặn 17:22.
    """
    vn = timezone(timedelta(hours=7))
    rise, down = sun_times(16.1, 108.2, datetime(2026, 12, 26, hour, 30, tzinfo=vn).timestamp())
    assert abs(rise - datetime(2026, 12, 26, 6, 12, tzinfo=vn).timestamp()) < 180
    assert abs(down - datetime(2026, 12, 26, 17, 22, tzinfo=vn).timestamp()) < 180


@pytest.mark.integration
async def test_khong_hoi_lai_nguon_truoc_han_cua_ho(monkeypatch):
    """QA-WX-05. Hỏi dồn hoặc không xưng danh là bị MET Norway chặn, cả hệ thống mất thời tiết."""
    seen = []

    def reply(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        details = {"air_temperature": 19.3, "wind_speed": 9.2}
        data = {
            "instant": {"details": details},
            "next_1_hours": {"summary": {"symbol_code": "cloudy"}},
            "next_6_hours": {"summary": {"symbol_code": "rainshowers_day"}},
        }
        expires = format_datetime(datetime.now(UTC) + timedelta(minutes=40), usegmt=True)
        return httpx.Response(
            200, json={"properties": {"timeseries": [{"data": data}]}}, headers={"Expires": expires}
        )

    real = httpx.AsyncClient
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(reply), **kw)
    )
    monkeypatch.setattr(get_settings(), "WEATHER_PROVIDER", "met_no")
    monkeypatch.setattr(get_settings(), "WEATHER_CONTACT", "lienhe@example.com")
    now = await weather.fetch_weather(16.1, 108.2)
    assert now is not None and (now.condition, now.temp_c) == ("cloudy", 19)
    # Lời nhắc "gió mạnh", "sắp mưa" trong app dựa vào hai số này; nguồn trả gió bằng m/s.
    assert (now.wind_kmh, now.rain_soon) == (33, True)
    assert 2300 < now.fresh_for <= 2400
    assert "lienhe@example.com" in seen[0].headers["User-Agent"]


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
        return Weather(condition="rain", temp_c=24, sunrise=1, sunset=2, wind_kmh=12)

    monkeypatch.setattr(weather, "fetch_weather", fake)
    h = headers_of(await create_rider(db))
    a = await api_client.get("/api/v1/rider/weather?lat=16.06781&lng=108.22123", headers=h)
    b = await api_client.get("/api/v1/rider/weather?lat=16.05432&lng=108.20222", headers=h)
    assert a.json() == b.json()
    assert a.json() == {
        "condition": "rain",
        "temp_c": 24,
        "sunrise": 1,
        "sunset": 2,
        "wind_kmh": 12,
        "rain_soon": False,
    }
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
