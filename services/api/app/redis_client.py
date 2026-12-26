"""Redis connection pool dùng chung: cache OTP, Redis Geo cho matching, pub/sub cho WebSocket."""

from redis.asyncio import ConnectionPool, Redis

from app.config import settings

_pool = ConnectionPool.from_url(settings.REDIS_URL, decode_responses=True)

# Key namespace tập trung để tránh trùng key giữa các domain.
DRIVER_GEO_KEY = "driver_locations"
OTP_KEY = "otp:{phone}"
OTP_QUOTA_KEY = "otp:quota:{phone}:{window}"
TRIP_LOCK_KEY = "trip:{trip_id}:lock"
TRIP_OFFER_KEY = "trip:{trip_id}:offers"  # mọi tài xế đã được mời trong lượt tìm này
TRIP_DECLINED_KEY = "trip:{trip_id}:declined"  # tài xế bấm bỏ qua hoặc đã nhận rồi huỷ
TRIP_WAVE_KEY = "trip:{trip_id}:wave_at"  # thời điểm gửi đợt mời gần nhất
DRIVER_SEEN_KEY = "drivers:last_seen"  # hash: tài xế -> lần cuối app gửi tín hiệu
TRIP_EVENTS_CHANNEL = "trip:{trip_id}:events"
USER_EVENTS_CHANNEL = "user:{user_id}:events"
CALL_KEY = "call:{call_id}"  # hash: một cuộc gọi thoại trong app
CALL_LOGGED_KEY = "call:{call_id}:done"
CALL_TRIP_KEY = "call:trip:{trip_id}"  # cuộc gọi đang mở của chuyến
CALL_USER_KEY = "call:user:{user_id}"  # cuộc gọi đang đổ chuông tới người này
CALL_QUOTA_KEY = "call:quota:{trip_id}:{user_id}"
WEATHER_KEY = "weather:{cell}"  # thời tiết một ô ~11 km
RATE_LIMIT_KEY = "ratelimit:{scope}"  # sorted set cửa sổ trượt, xem core/middleware.py


def get_redis() -> Redis:
    """Trả về client dùng chung pool. Không đóng ở caller — pool được quản lý ở lifespan."""
    return Redis(connection_pool=_pool)


async def close_redis() -> None:
    await _pool.disconnect()
