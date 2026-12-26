"""Thời tiết hiện tại theo khu vực, để cảnh nền trong app đúng với ngoài trời.

Chỉ là phần trang trí: nguồn lỗi hay chậm thì trả None và app vẽ theo giờ, không bao giờ làm hỏng màn
hình. Toạ độ gửi ra ngoài đã làm tròn về ô khoảng 11 km nên không lộ người dùng đang ở đâu.
"""

import logging
from dataclasses import dataclass

from app.config import get_settings

logger = logging.getLogger("goan.weather")


@dataclass
class Weather:
    condition: str  # clear | partly | cloudy | fog | drizzle | rain | storm
    temp_c: int
    sunrise: int  # epoch giây
    sunset: int


def condition_from_wmo(code: int) -> str:
    """Bảng mã WMO 4677 rút gọn về bảy cảnh mà app vẽ được."""
    if code >= 95:
        return "storm"
    if code in (45, 48):
        return "fog"
    if 51 <= code <= 57:
        return "drizzle"
    if 61 <= code <= 82:  # mưa, mưa rào; tuyết (71-77) không có ở nơi GoAn chạy
        return "rain"
    if code == 3:
        return "cloudy"
    if code == 2:
        return "partly"
    return "clear"


async def fetch_weather(lat: float, lng: float) -> Weather | None:
    settings = get_settings()
    if settings.WEATHER_PROVIDER != "open_meteo":
        return None
    import httpx

    params: dict[str, str | float | int] = {
        "latitude": lat,
        "longitude": lng,
        "current": "temperature_2m,weather_code",
        "daily": "sunrise,sunset",
        "timeformat": "unixtime",
        # Mốc mọc/lặn phải là của "hôm nay" ở chỗ người dùng, không phải của giờ UTC.
        "timezone": "auto",
        "forecast_days": 1,
    }
    if settings.WEATHER_API_KEY:
        params["apikey"] = settings.WEATHER_API_KEY
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            res = await client.get(f"{settings.WEATHER_URL}/v1/forecast", params=params)
            res.raise_for_status()
            data = res.json()
        return Weather(
            condition=condition_from_wmo(int(data["current"]["weather_code"])),
            temp_c=round(data["current"]["temperature_2m"]),
            sunrise=int(data["daily"]["sunrise"][0]),
            sunset=int(data["daily"]["sunset"][0]),
        )
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
        # Không ghi URL: có khoá API trong đó.
        logger.warning("weather fetch failed: %s", type(exc).__name__)
        return None
