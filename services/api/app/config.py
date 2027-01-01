from decimal import Decimal
from functools import lru_cache

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class MemberTier(BaseModel):
    key: str
    name: str
    min_trips: int
    scheduled_trips: int
    priority_support: bool = False


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_NAME: str = "GoAn Backend"
    ENV: str = "dev"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"
    LOCAL_TZ: str = "Asia/Ho_Chi_Minh"

    DATABASE_URL: str = "postgresql+asyncpg://goan:goan@localhost:5432/goan"
    DB_POOL_SIZE: int = 15
    DB_ECHO: bool = False
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/2"

    JWT_SECRET: str = "change-me-in-production"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30
    OTP_TTL_SECONDS: int = 300
    OTP_LENGTH: int = 6
    SIGNUP_TICKET_TTL_SECONDS: int = 1800
    OTP_MAX_ATTEMPTS: int = 5
    OTP_MAX_PER_PHONE_WINDOW: int = 3
    OTP_PHONE_WINDOW_SECONDS: int = 300
    OTP_MAX_PER_PHONE_DAY: int = 10

    STAFF_SESSION_HOURS: int = 8
    STAFF_MAX_FAILED_ATTEMPTS: int = 5
    STAFF_LOCKOUT_MINUTES: int = 15
    STAFF_TRUSTED_DEVICE_DAYS: int = 30
    APPROVAL_EXPIRE_HOURS: int = 72
    COMPANY_REQUEST_EXPIRE_DAYS: int = 30
    OPS_FLEET_PUSH_SECONDS: float = 5.0
    OPS_FLEET_SIGNAL_LOST_SECONDS: int = 300
    OPS_FLEET_TRAIL_POINTS: int = 120
    OPS_FLEET_TRAIL_SECONDS: int = 3600
    CONSOLE_HOSTS: str = ""
    STAFF_HANDOFF_SECONDS: int = 30

    SLA_FIRST_RESPONSE_MINUTES: dict[str, int] = {
        "urgent": 2,
        "high": 15,
        "normal": 60,
        "low": 480,
    }
    AGENT_OFFLINE_RELEASE_MINUTES: int = 10
    AGENT_DEFAULT_MAX_CHATS: int = 5

    STORAGE_PROVIDER: str = "local"
    ATTACHMENT_MAX_BYTES: int = 5 * 1024 * 1024
    ATTACHMENT_URL_TTL_SECONDS: int = 900
    ATTACHMENT_ALLOWED_TYPES: list[str] = ["image/jpeg", "image/png", "image/webp"]

    PUSH_ON_MESSAGE_DELAY_SECONDS: int = 5
    PUSH_ON_MESSAGE_ENABLED: bool = True

    CALL_RING_SECONDS: int = 45
    CALL_MAX_PER_10_MINUTES: int = 12
    TURN_SECRET: str = ""
    TURN_HOST: str = ""
    TURN_PORT: int = 3478

    CHAT_RETENTION_MONTHS_TRIP: int = 12
    CHAT_RETENTION_MONTHS_SUPPORT: int = 24

    DRIVER_FARE_SHARE: Decimal = Decimal("0.80")
    PAYMENT_GATEWAY_FEE_RATE: Decimal = Decimal("0.02")
    INSURANCE_FEE_RATE: Decimal = Decimal("0.06")

    ERRAND_BASE_PRICE: Decimal = Decimal("150000")
    ERRAND_INCLUDED_KM: Decimal = Decimal("10")
    ERRAND_PRICE_PER_KM: Decimal = Decimal("10000")
    ERRAND_FREE_WAIT_MINUTES: int = 60
    ERRAND_WAIT_FEE_PER_MINUTE: Decimal = Decimal("1000")
    ERRAND_WAIT_MAX_BILLABLE_MINUTES: int = 120
    ERRAND_START_HOUR: int = 7
    ERRAND_END_HOUR: int = 17
    ERRAND_MIN_STOP_M: int = 200

    OVERNIGHT_BASE_PRICE: Decimal = Decimal("199000")
    OVERNIGHT_INCLUDED_KM: Decimal = Decimal("10")
    OVERNIGHT_PRICE_PER_KM: Decimal = Decimal("10000")
    OVERNIGHT_WAIT_MINUTES: int = 90
    OVERNIGHT_START_HOUR: int = 20
    OVERNIGHT_END_HOUR: int = 2
    OVERNIGHT_RETURN_MIN_PHOTOS: int = 2

    HOURLY_PACKAGES: dict[int, Decimal] = {
        120: Decimal("280000"),
        240: Decimal("450000"),
        360: Decimal("600000"),
        600: Decimal("850000"),
    }
    HOURLY_OVERTIME_PER_MINUTE: Decimal = Decimal("1500")
    HOURLY_OVERTIME_MAX_MINUTES: int = 240
    HOURLY_END_RADIUS_KM: Decimal = Decimal("20")
    HOURLY_NOTICE_MINUTES: int = 15

    PICKUP_FREE_RADIUS_KM: Decimal = Decimal("5")
    PICKUP_SURCHARGE_AMOUNT: Decimal = Decimal("20000")

    ESCROW_ACCRUAL_RATE: Decimal = Decimal("0.15")
    ESCROW_DEFAULT_TARGET: Decimal = Decimal("3000000")
    ESCROW_REFUND_DELAY_DAYS: int = 45

    MATCHING_RADIUS_STEPS_KM: list[int] = [5, 8, 12, 20]
    PICKUP_RANGE_CHOICES_KM: tuple[int, ...] = (1, 2, 3, 5, 8, 12, 15, 20)
    PICKUP_RANGE_DEFAULT_KM: int = 12
    MATCHING_OFFER_FANOUT: int = 5
    MATCHING_TIMEOUT_SECONDS: int = 180
    MATCHING_OFFER_TTL_SECONDS: int = 20
    MATCHING_CANDIDATE_POOL: int = 100
    CHAIN_ENABLED: bool = True
    CHAIN_REMAINING_KM: Decimal = Decimal("3")
    CHAIN_ACCEPT_KM: Decimal = Decimal("4.5")
    CHAIN_PICKUP_KM: Decimal = Decimal("3")
    CHAIN_HANDOVER_MINUTES: int = 5
    CHAIN_MAX_WAIT_MINUTES: int = 25
    CHAIN_READY_SECONDS: int = 900
    HOURLY_READY_SECONDS: int = 86400
    MATCHING_SWEEP_SECONDS: float = 3.0
    DRIVER_MAP_RADIUS_KM: int = 3
    DRIVER_MAP_CELL_M: int = 200
    DRIVER_MAP_MAX_PINS: int = 40
    REMATCH_ON_DRIVER_CANCEL: bool = True
    DRIVER_IDLE_OFFLINE_MINUTES: int = 30
    NEW_ZONE_SUBSIDY_AMOUNT: Decimal = Decimal("20000")

    MAPS_PROVIDER: str = "haversine"
    OSRM_URL: str = "https://router.project-osrm.org"
    GOOGLE_MAPS_KEY: str = ""
    GOOGLE_MAPS_WEB_KEY: str = ""
    GOOGLE_DAILY_CAPS: dict[str, int] = {
        "suggest": 600,
        "place": 125,
        "reverse": 300,
        "quote": 200,
        "route": 120,
        "photo": 100,
    }
    VENUE_BANNERS_MAX: int = 20
    WEATHER_PROVIDER: str = "met_no"
    WEATHER_URL: str = "https://api.met.no"
    WEATHER_CONTACT: str = "admin@goan.vn"
    WEATHER_CACHE_SECONDS: int = 900
    ROUTE_DEVIATION_FACTOR: Decimal = Decimal("1.5")
    ROUTE_DEVIATION_PENALTY_MULTIPLIER: Decimal = Decimal("2")
    FRAUD_STRIKE_LOCK_THRESHOLD: int = 3
    FACE_PROVIDER: str = "local"
    FACE_MATCH_THRESHOLD: float = 0.40
    FACE_SAME_PERSON_THRESHOLD: float = 0.363
    FACE_LIVE_THRESHOLD: float = 0.3
    SELFIE_CHALLENGE_SECONDS: int = 120
    SELFIE_MAX_ATTEMPTS: int = 3
    SELFIE_RESPONSE_MINUTES: int = 10
    SELFIE_AFTER_CLEAR_HOURS: int = 24
    SELFIE_EVIDENCE_DAYS: int = 365
    SELFIE_CHECK_MIN_INTERVAL_MINUTES: int = 30
    SELFIE_CHECK_MAX_INTERVAL_MINUTES: int = 90

    CANCELLATION_GRACE_MINUTES: int = 5
    CANCELLATION_FEE: Decimal = Decimal("20000")
    WALLET_HOLD_HOURS: int = 24

    DRIVER_CONTRACT_REQUIRED: bool = True
    DRIVER_PHOTO_HOURS_AFTER_TRIP: int = 24
    DRIVER_CONTRACT_VERSION: str = "2026.12-4"

    REFERRAL_FRIEND_DISCOUNT: Decimal = Decimal("15000")
    REFERRAL_REWARD: Decimal = Decimal("15000")
    REFERRAL_REWARD_VALID_DAYS: int = 90
    VOUCHER_MAX_TRANSFERS: int = 3

    MEMBER_WINDOW_DAYS: int = 365
    MEMBER_TIERS: tuple[MemberTier, ...] = (
        MemberTier(key="member", name="Thành viên", min_trips=0, scheduled_trips=3),
        MemberTier(key="silver", name="Bạc", min_trips=10, scheduled_trips=5),
        MemberTier(key="gold", name="Vàng", min_trips=30, scheduled_trips=8, priority_support=True),
        MemberTier(
            key="diamond",
            name="Kim cương",
            min_trips=60,
            scheduled_trips=10,
            priority_support=True,
        ),
    )

    RIDER_STORE_OPEN: bool = False
    GIFT_CARD_AMOUNTS: tuple[Decimal, ...] = (
        Decimal("100000"),
        Decimal("200000"),
        Decimal("300000"),
        Decimal("500000"),
    )
    GIFT_CARD_VALID_DAYS: int = 365
    MEMBERSHIP_PRICE: Decimal = Decimal("49000")
    MEMBERSHIP_DAYS: int = 30
    MEMBERSHIP_PERCENT: int = 10
    MEMBERSHIP_MAX_DISCOUNT: Decimal = Decimal("30000")
    MEMBERSHIP_TRIPS: int = 8

    PARTY_BUDGET_MIN: Decimal = Decimal("1000000")
    PARTY_BUDGET_MAX: Decimal = Decimal("50000000")
    PARTY_CAPS: tuple[Decimal, ...] = (
        Decimal("100000"),
        Decimal("150000"),
        Decimal("200000"),
        Decimal("300000"),
    )
    PARTY_GUESTS_MAX: int = 2000
    PARTY_TRIPS_PER_GUEST: int = 2
    PARTY_OPEN_HOURS_BEFORE: int = 2
    PARTY_VALID_DAYS: int = 30
    PARTY_BOOK_AHEAD_DAYS: int = 365
    PARTY_REQUESTS_PER_HOUR: int = 5
    PARTY_UNPAID_MAX: int = 3

    FARE_NIGHT_FACTOR: Decimal = Decimal("1.2")
    FARE_PEAK_FACTOR: Decimal = Decimal("1.35")
    FARE_ROUND_TO: Decimal = Decimal("1000")
    TRIP_COMPLETE_RADIUS_M: int = 300

    DRIVER_APPROVAL_REQUIRED: bool = True

    PAYMENT_MODE: str = "cash_to_driver"
    DRIVER_CASH_DEBT_LIMIT: Decimal = Decimal("500000")

    PUSH_PROVIDER: str = "mock"
    EXPO_PUSH_ACCESS_TOKEN: str = ""
    FCM_SERVICE_ACCOUNT_B64: str = ""
    APNS_HOST: str = "https://api.push.apple.com"
    APNS_TEAM_ID: str = ""
    APNS_KEY_ID: str = ""
    APNS_KEY_B64: str = ""
    APNS_BUNDLE_ID: str = "vn.goan.rider"

    LIVE_CARD_GAP_SECONDS: int = 45
    LIVE_CARD_REFRESH_SECONDS: int = 120
    LIVE_CARD_STALE_SECONDS: int = 300
    LIVE_CARD_KEEP_SECONDS: int = 2700
    LIVE_CARD_REROUTE_SECONDS: int = 60
    LIVE_CARD_MARKS: list[int] = [10, 5, 2]
    LIVE_CARD_FEE_STEP_MINUTES: int = 5
    LIVE_CARD_SEND_SECONDS: float = 5
    LIVE_CARD_SEND_SLOTS: int = 20
    LIVE_CARD_HOME_RADIUS_M: int = 150

    SMS_PROVIDER: str = "log"
    SMS_API_KEY: str = ""
    SMS_SECRET_KEY: str = ""
    SMS_BRANDNAME: str = ""
    SMS_OTP_TEMPLATE: str = ""
    ZALO_APP_ID: str = ""
    ZALO_APP_SECRET: str = ""
    ZALO_OTP_TEMPLATE_ID: str = ""
    ZALO_OTP_PARAM: str = "otp"
    SMS_MAX_PER_DAY: int = 300
    SMS_MAX_PER_IP_HOUR: int = 20
    SMS_MAX_TEXTS_PER_RECIPIENT_DAY: int = 4

    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_NAME: str = "GoAn"
    EMAIL_LOGIN_DOMAINS: tuple[str, ...] = ("gmail.com",)
    EMAIL_MAX_PER_DAY: int = 450
    INSPECTION_REMIND_DAYS: tuple[int, ...] = (30, 7, 1)
    INSPECTION_EMAILS_PER_DAY: int = 100
    MARKETING_EMAILS_PER_DAY: int = 100
    MARKETING_GAP_DAYS: int = 7
    MARKETING_START_HOUR: int = 8
    MARKETING_END_HOUR: int = 21
    MARKETING_CAMPAIGN_DAYS: int = 3
    INBOX_DAYS: int = 90
    HOME_BANNERS_MAX: int = 5
    FACEBOOK_GRAPH_URL: str = "https://graph.facebook.com/v27.0"
    EMAIL_MAX_PER_IP_HOUR: int = 20

    DRIVER_QR_POINTS_MAX: int = 20
    DRIVER_POINT_BONUS_RATE: Decimal = Decimal("0.03")

    PRIVATE_DEAL_WATCH_HOURS: int = 3
    PRIVATE_DEAL_RADIUS_M: int = 400
    PRIVATE_DEAL_SIDELINE_DAYS: int = 90

    APP_RIDER_ANDROID_URL: str = (
        "https://github.com/brucenguyen1852-IT/Goan/releases/download/apk/goan-rider-app.apk"
    )
    APP_DRIVER_ANDROID_URL: str = (
        "https://github.com/brucenguyen1852-IT/Goan/releases/download/apk/goan-driver-app.apk"
    )

    PUBLIC_BASE_URL: str = "https://goan.dpdns.org"
    SHARE_LINK_GRACE_MINUTES: int = 30

    HANDOVER_REQUIRED: bool = True
    HANDOVER_MIN_PHOTOS: int = 4
    HANDOVER_MAX_PHOTOS: int = 10
    HANDOVER_PHOTO_KEEP_PX: int = 1920
    HANDOVER_PHOTO_MAX_BYTES: int = 8 * 1024 * 1024
    COMPANY_FILE_MAX_BYTES: int = 10 * 1024 * 1024
    HANDOVER_DISPUTE_WINDOW_HOURS: int = 24

    WAIT_FREE_MINUTES: int = 10
    WAIT_FEE_PER_MINUTE: Decimal = Decimal("2000")
    WAIT_MAX_BILLABLE_MINUTES: int = 60

    PASSENGER_PIN_MAX_ATTEMPTS: int = 5

    SCHEDULE_MIN_LEAD_MINUTES: int = 30
    SCHEDULE_MAX_DAYS: int = 7
    SCHEDULE_DISPATCH_LEAD_MINUTES: int = 20

    SAVED_PLACES_MAX: int = 10

    HOME_MODE_USES_PER_DAY: int = 2
    HOME_MODE_RADII_KM: tuple[int, ...] = (2, 3, 5)

    BANK_BIN: str = ""
    BANK_ACCOUNT_NO: str = ""
    BANK_ACCOUNT_NAME: str = ""
    BANK_WEBHOOK_KEY: str = ""

    ZALOPAY_BASE_URL: str = "https://sb-openapi.zalopay.vn"
    ZALOPAY_APP_ID: str = ""
    ZALOPAY_KEY1: str = ""
    ZALOPAY_KEY2: str = ""
    ZALOPAY_RETURN_LINK: str = "goan://payment"

    COMPANY_NAME: str = ""
    COMPANY_TAX_CODE: str = ""
    COMPANY_ADDRESS: str = ""
    COMPANY_EMAIL: str = ""
    COMPANY_HOTLINE: str = ""

    EINVOICE_PROVIDER: str = "off"
    EINVOICE_URL: str = "https://api-vinvoice.viettel.vn"
    EINVOICE_USERNAME: str = ""
    EINVOICE_PASSWORD: str = ""
    EINVOICE_TEMPLATE: str = ""
    EINVOICE_SERIES: str = ""
    EINVOICE_READ_TIMEOUT: float = 100

    TAX_VAT_METHOD: str = "percent"
    TAX_CIT_METHOD: str = "income"
    TAX_VAT_PERCENT: Decimal = Decimal("5")
    TAX_CIT_PERCENT: Decimal = Decimal("5")
    TAX_OUTPUT_VAT_RATE: Decimal = Decimal("10")
    TAX_CIT_RATE: Decimal = Decimal("15")
    TAX_REVENUE_BASIS: str = "commission"
    PAYROLL_REGION: int = Field(default=2, ge=2, le=4)
    STATEMENT_MAX_BYTES: int = 2 * 1024 * 1024
    STATEMENT_MAX_UNZIPPED_BYTES: int = 40 * 1024 * 1024
    STATEMENT_MAX_ROWS: int = 5000
    STATEMENT_MATCH_DAYS: int = 3

    DRIVER_ACTIVATION_REQUIRED: bool = True
    ACTIVATION_CODE_TTL_HOURS: int = 24
    ACTIVATION_MAX_ATTEMPTS: int = 5

    GPS_MAX_SPEED_KMH: float = 150.0
    GPS_JUMP_MIN_M: int = 300
    GPS_NOISE_M: int = 12
    GPS_CLOCK_SLACK_SECONDS: int = 60
    GPS_SPOOF_FLAGS_FOR_INCIDENT: int = 3
    QR_REQUIRE_DRIVER_NEAR_PICKUP: bool = True
    QR_PICKUP_RADIUS_M: int = 500
    QR_RIDER_DRIVER_RADIUS_M: int = 300
    DRIVER_POSITION_MAX_AGE_SECONDS: int = 180
    ARRIVE_RADIUS_M: int = 500
    TRIP_COMPLETE_REQUIRE_POSITION: bool = True
    PICKUP_SURCHARGE_MIN_TRAVEL_RATIO: Decimal = Decimal("0.5")
    DRIVER_CANCEL_ABUSE_PER_DAY: int = 3
    INCENTIVE_MIN_TRIP_KM: Decimal = Decimal("1.0")
    INCENTIVE_MIN_TRIP_MINUTES: int = 5
    INCENTIVE_MAX_TRIPS_PER_RIDER: int = 2
    COLLUSION_PAIR_TRIPS_PER_DAY: int = 3
    REFERRAL_MIN_TRIP_KM: Decimal = Decimal("1.0")
    REFERRAL_MIN_TRIP_MINUTES: int = 5
    REFERRAL_MAX_REWARDS_PER_MONTH: int = 20
    FIRST_TRIP_PROMO_RIDERS_PER_DRIVER_DAY: int = 3
    RIDER_MAX_ACTIVE_TRIPS: int = 1
    WITHDRAW_BLOCK_ON_OPEN_INCIDENT: bool = True

    RATE_LIMIT_PER_MINUTE: int = 120
    JSON_LOGS: bool = True

    ALERTS_ENABLED: bool = True
    ALERT_EMAIL: str = ""
    ALERT_MAX_PER_DAY: int = 20
    SENTRY_DSN: str = ""
    SENTRY_TRACES_SAMPLE_RATE: float = 0.1
    RELEASE: str = ""
    OTEL_EXPORTER_OTLP_ENDPOINT: str = ""
    OTEL_SERVICE_NAME: str = "goan-api"
    OTEL_TRACES_SAMPLE_RATE: float = 0.1
    METRICS_ENABLED: bool = True
    METRICS_TOKEN: str = ""

    IDEMPOTENCY_TTL_SECONDS: int = 86400
    IDEMPOTENCY_REQUIRED: bool = False

    AUDIT_ENABLED: bool = True

    NATIONAL_ID_ENCRYPTION_KEY: str = "dev-only-32-bytes-key-change-me!"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

_DEV_ENVS = {"dev", "local", "test", "ci"}
_WEAK_SECRETS = {"change-me-in-production", "dev-only-32-bytes-key-change-me!", ""}


def assert_production_safe(s: Settings) -> None:
    if s.ENV.lower() in _DEV_ENVS:
        return
    problems = []
    if s.DEBUG:
        problems.append("DEBUG phải là false")
    if s.JWT_SECRET in _WEAK_SECRETS or len(s.JWT_SECRET) < 32:
        problems.append("JWT_SECRET phải là chuỗi ngẫu nhiên >= 32 ký tự")
    if s.NATIONAL_ID_ENCRYPTION_KEY in _WEAK_SECRETS:
        problems.append("NATIONAL_ID_ENCRYPTION_KEY phải được đặt riêng")
    if problems:
        raise RuntimeError(
            "Cấu hình không an toàn cho ENV={}: {}".format(s.ENV, "; ".join(problems))
        )
