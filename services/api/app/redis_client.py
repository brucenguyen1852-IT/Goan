from redis.asyncio import ConnectionPool, Redis

from app.config import settings

_pool = ConnectionPool.from_url(settings.REDIS_URL, decode_responses=True)

DRIVER_GEO_KEY = "driver_locations"
OTP_KEY = "otp:{phone}"
SIGNUP_KEY = "signup:{ticket}"
OTP_QUOTA_KEY = "otp:quota:{phone}:{window}"
TRIP_LOCK_KEY = "trip:{trip_id}:lock"
TRIP_OFFER_KEY = "trip:{trip_id}:offers"
TRIP_DECLINED_KEY = "trip:{trip_id}:declined"
TRIP_WAVE_KEY = "trip:{trip_id}:wave_at"
DRIVER_SEEN_KEY = "drivers:last_seen"
DRIVER_FIX_KEY = "drivers:fix"
DRIVER_TRAIL_KEY = "driver:{driver_id}:trail"
FLEET_CHANNEL = "ops:fleet"
STAFF_HANDOFF_KEY = "staff:handoff:{digest}"
DRIVER_CHAIN_READY_KEY = "driver:{driver_id}:chain_ready"
DRIVER_HOURLY_READY_KEY = "driver:{driver_id}:hourly_ready"
TRIP_CARD_KEY = "trip:{trip_id}:card"
TRIP_CARD_LOCK_KEY = "trip:{trip_id}:card:lock"
TRIP_CARD_OWED_KEY = "trip:{trip_id}:card:owed"
TRIP_ACTIVITY_KEY = "trip:{trip_id}:activity"
TRIP_CARDS_DUE_KEY = "trips:cards_due"
USER_EVENTS_CHANNEL = "user:{user_id}:events"
CALL_KEY = "call:{call_id}"
CALL_LOGGED_KEY = "call:{call_id}:done"
CALL_TRIP_KEY = "call:trip:{trip_id}"
CALL_USER_KEY = "call:user:{user_id}"
CALL_QUOTA_KEY = "call:quota:{trip_id}:{user_id}"
WEATHER_KEY = "weather:{cell}"
RATE_LIMIT_KEY = "ratelimit:{scope}"


def get_redis() -> Redis:
    return Redis(connection_pool=_pool)


async def close_redis() -> None:
    await _pool.disconnect()
