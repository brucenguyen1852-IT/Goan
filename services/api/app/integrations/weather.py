"""Thời tiết hiện tại theo khu vực, để cảnh nền trong app đúng với ngoài trời.

Nguồn: Viện Khí tượng Na Uy (api.met.no), giấy phép CC BY 4.0 nên dùng kinh doanh được và không cần
khoá. Đổi lại phải giữ ba điều: ghi nguồn trong app (`WeatherCredit`), tự xưng danh kèm địa chỉ liên hệ
trong User-Agent, và không hỏi lại trước hạn `Expires`.

Chỉ là phần trang trí: nguồn lỗi hay chậm thì trả None và app vẽ theo giờ, không bao giờ làm hỏng màn
hình. Toạ độ gửi ra ngoài đã làm tròn về ô khoảng 11 km nên không lộ người dùng đang ở đâu.
"""

import logging
import math
import time
from dataclasses import dataclass
from email.utils import parsedate_to_datetime

from app.config import get_settings

logger = logging.getLogger("goan.weather")

WET = ("drizzle", "rain", "storm")


@dataclass
class Weather:
    condition: str  # clear | partly | cloudy | fog | drizzle | rain | storm
    temp_c: int
    sunrise: int  # epoch giây
    sunset: int
    wind_kmh: int = 0
    rain_soon: bool = False  # đang tạnh nhưng sáu giờ tới có mưa
    fresh_for: int = 0  # số giây nguồn yêu cầu không được hỏi lại


def condition_from_symbol(symbol: str) -> str:
    """Mã biểu tượng của MET Norway (vd. `lightrainshowers_day`) rút về bảy cảnh mà app vẽ được."""
    s = symbol.split("_")[0]
    if "thunder" in s:
        return "storm"
    if s == "fog":
        return "fog"
    if s.startswith("lightrain"):
        return "drizzle"
    if "rain" in s or "sleet" in s or "snow" in s:
        return "rain"
    if s == "cloudy":
        return "cloudy"
    if s == "partlycloudy":
        return "partly"
    return "clear"


def sun_times(lat: float, lng: float, now: float) -> tuple[int, int]:
    """Giờ mặt trời mọc và lặn của "hôm nay" tại chỗ người dùng, sai số khoảng một hai phút."""
    # Ngày tính theo giờ mặt trời của kinh độ đó: 6 giờ sáng Việt Nam vẫn còn là hôm qua theo UTC.
    day = math.floor(now / 86400 + lng / 360)
    n = day - 10957 + 0.0008  # số ngày từ 01/01/2000
    transit = n - lng / 360
    m = math.radians((357.5291 + 0.98560028 * transit) % 360)
    center = 1.9148 * math.sin(m) + 0.02 * math.sin(2 * m) + 0.0003 * math.sin(3 * m)
    ecliptic = math.radians((math.degrees(m) + center + 180 + 102.9372) % 360)
    noon = transit + 0.0053 * math.sin(m) - 0.0069 * math.sin(2 * ecliptic)
    decl = math.asin(math.sin(ecliptic) * math.sin(math.radians(23.44)))
    phi = math.radians(lat)
    cos_h = (math.sin(math.radians(-0.833)) - math.sin(phi) * math.sin(decl)) / (
        math.cos(phi) * math.cos(decl)
    )
    half = math.degrees(math.acos(max(-1.0, min(1.0, cos_h)))) / 360
    # 946728000 = 12:00 UTC ngày 01/01/2000.
    return round(946728000 + (noon - half) * 86400), round(946728000 + (noon + half) * 86400)


def _fresh_for(expires: str | None, now: float) -> int:
    try:
        return max(0, int(parsedate_to_datetime(expires or "").timestamp() - now))
    except (TypeError, ValueError):
        return 0


async def fetch_weather(lat: float, lng: float) -> Weather | None:
    settings = get_settings()
    if settings.WEATHER_PROVIDER != "met_no":
        return None
    import httpx

    headers = {"User-Agent": f"GoAn/1.0 {settings.WEATHER_CONTACT}".strip()}
    try:
        async with httpx.AsyncClient(timeout=4.0, headers=headers) as client:
            res = await client.get(
                f"{settings.WEATHER_URL}/weatherapi/locationforecast/2.0/compact",
                params={"lat": lat, "lon": lng},
            )
            res.raise_for_status()
            now_data = res.json()["properties"]["timeseries"][0]["data"]
        details = now_data["instant"]["details"]
        condition = condition_from_symbol(now_data["next_1_hours"]["summary"]["symbol_code"])
        later = now_data.get("next_6_hours", {}).get("summary", {}).get("symbol_code", "")
        now = time.time()
        sunrise, sunset = sun_times(lat, lng, now)
        return Weather(
            condition=condition,
            temp_c=round(details["air_temperature"]),
            sunrise=sunrise,
            sunset=sunset,
            wind_kmh=round(details.get("wind_speed", 0) * 3.6),  # nguồn tính bằng m/s
            rain_soon=condition not in WET and condition_from_symbol(later) in WET,
            fresh_for=_fresh_for(res.headers.get("Expires"), now),
        )
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
        logger.warning("weather fetch failed: %s", type(exc).__name__)
        return None
