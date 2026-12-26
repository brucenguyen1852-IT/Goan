"""Thời tiết khu vực cho cảnh nền của hai app."""

import json
from dataclasses import asdict
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from redis.asyncio import Redis

from app.config import get_settings
from app.deps import get_current_user, get_redis
from app.domains.users.models import User
from app.integrations import weather
from app.redis_client import WEATHER_KEY

router = APIRouter(prefix="/weather", tags=["weather"])

Condition = Literal["clear", "partly", "cloudy", "fog", "drizzle", "rain", "storm"]


class WeatherOut(BaseModel):
    # None = chưa lấy được; app vẽ trời theo giờ, không đoán là nắng.
    condition: Condition | None = None
    temp_c: int | None = None
    sunrise: int | None = None
    sunset: int | None = None
    wind_kmh: int | None = None
    rain_soon: bool = False


@router.get("", response_model=WeatherOut)
async def current_weather(
    lat: float = Query(ge=-90, le=90),
    lng: float = Query(ge=-180, le=180),
    _: User = Depends(get_current_user),
    redis: Redis = Depends(get_redis),
) -> WeatherOut:
    # Làm tròn 0,1 độ (~11 km): cả quận dùng chung một lần hỏi, và không gửi vị trí thật ra ngoài.
    cell_lat, cell_lng = round(lat, 1), round(lng, 1)
    key = WEATHER_KEY.format(cell=f"{cell_lat}:{cell_lng}")
    cached = await redis.get(key)
    if cached:
        return WeatherOut.model_validate(json.loads(cached))
    now = await weather.fetch_weather(cell_lat, cell_lng)
    data = asdict(now) if now else {}
    # Nguồn cấm hỏi lại trước hạn của họ. Lỗi cũng nhớ một phút: nguồn đang chết thì đừng để mỗi lần
    # mở app lại chờ 4 giây.
    ttl = max(get_settings().WEATHER_CACHE_SECONDS, now.fresh_for) if now else 60
    await redis.set(key, json.dumps(data), ex=ttl)
    return WeatherOut.model_validate(data)
