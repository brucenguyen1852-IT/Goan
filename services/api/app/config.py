"""Cấu hình toàn hệ thống, đọc từ .env qua pydantic-settings.

Mọi con số nghiệp vụ (biểu giá, take-rate, ký quỹ, ngưỡng gian lận) đều nằm ở đây
hoặc trong `domains/pricing/constants.py` để admin chỉnh được, không rải rác trong code.
"""

from decimal import Decimal
from functools import lru_cache

from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict


class MemberTier(BaseModel):
    key: str
    name: str
    min_trips: int
    scheduled_trips: int  # số chuyến hẹn trước được giữ cùng lúc
    priority_support: bool = False


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_NAME: str = "GoAn Backend"
    ENV: str = "dev"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"
    LOCAL_TZ: str = "Asia/Ho_Chi_Minh"

    # --- Hạ tầng ---
    DATABASE_URL: str = "postgresql+asyncpg://goan:goan@localhost:5432/goan"
    DB_ECHO: bool = False
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/2"

    # --- Auth ---
    JWT_SECRET: str = "change-me-in-production"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = (
        15  # ngắn để giảm thiệt hại khi token bị lộ; client tự refresh
    )
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30
    OTP_TTL_SECONDS: int = 300
    OTP_LENGTH: int = 6
    OTP_MAX_ATTEMPTS: int = 5
    # Hạn mức theo SỐ ĐIỆN THOẠI — đây mới là thứ gắn với chi phí SMS thật.
    # Hạn mức theo IP (core/middleware.py) chỉ để chặn quét hàng loạt, phải nới rộng vì
    # nhà mạng VN dùng NAT quy mô lớn.
    OTP_MAX_PER_PHONE_WINDOW: int = 3
    OTP_PHONE_WINDOW_SECONDS: int = 300
    OTP_MAX_PER_PHONE_DAY: int = 10

    # --- Đăng nhập nội bộ (Console) ---
    # Phiên 8 giờ = một ca làm việc. Hết ca phải đăng nhập lại kèm 2FA.
    STAFF_SESSION_HOURS: int = 8
    STAFF_MAX_FAILED_ATTEMPTS: int = 5
    STAFF_LOCKOUT_MINUTES: int = 15
    # Nhớ thiết bị đã qua 2FA. Gõ mã 6 số mỗi ca làm việc thì người ta sẽ tìm cách lách,
    # thường là dán mã dự phòng lên màn hình.
    STAFF_TRUSTED_DEVICE_DAYS: int = 30
    # Đề nghị chạm tiền treo quá lâu rồi được duyệt trong bối cảnh đã khác là cách tạo
    # ra sai sót đắt tiền. 72 giờ = 3 ngày làm việc.
    APPROVAL_EXPIRE_HOURS: int = 72
    # Nhịp đẩy ảnh chụp đội xe cho Console. Ngắn hơn thì điều phối viên không đọc kịp,
    # dài hơn thì bản đồ trông như bị treo.
    OPS_FLEET_PUSH_SECONDS: float = 3.0

    # --- Hỗ trợ khách hàng (phân định §7.5) ---
    # Hạn phản hồi ĐẦU TIÊN theo mức ưu tiên, tính bằng phút. Quá hạn thì ticket tự leo thang
    # lên cs_lead — con số này là cam kết vận hành, nên để ở đây cho sửa được mà không deploy.
    SLA_FIRST_RESPONSE_MINUTES: dict[str, int] = {
        "urgent": 2,  # an toàn, tai nạn
        "high": 15,  # dính tiền
        "normal": 60,
        "low": 480,
    }
    # Agent tắt máy giữa ca thì ticket của họ phải quay về hàng đợi, không nằm chờ hết ngày.
    AGENT_OFFLINE_RELEASE_MINUTES: int = 10
    # Trần số hội thoại một agent ôm cùng lúc. Vượt trần thì phân cho người khác.
    AGENT_DEFAULT_MAX_CHATS: int = 5

    # --- Tệp đính kèm trong chat (P2-12) ---
    # 5MB: đủ cho một ảnh chụp hiện trường bằng điện thoại, chặn trước khi ai đó gửi video.
    # "local" = đĩa máy chủ (var/private/chat), "mock" = chỉ sinh URL, dùng cho test
    STORAGE_PROVIDER: str = "local"
    ATTACHMENT_MAX_BYTES: int = 5 * 1024 * 1024
    # URL đọc ảnh chỉ sống 15 phút. Link rò ra thì cũng chỉ rò trong 15 phút.
    ATTACHMENT_URL_TTL_SECONDS: int = 900
    ATTACHMENT_ALLOWED_TYPES: list[str] = ["image/jpeg", "image/png", "image/webp"]

    # --- Push (P2-13) ---
    # Chờ vài giây rồi mới push: người đang mở app đã thấy tin qua WebSocket từ lâu, và bắn
    # thêm thông báo cho tin họ vừa đọc là cách làm người ta tắt thông báo của ứng dụng.
    PUSH_ON_MESSAGE_DELAY_SECONDS: int = 5
    # Tắt trong test: ở đó không có broker, và bài test về push gọi thẳng hàm xử lý.
    PUSH_ON_MESSAGE_ENABLED: bool = True

    # --- Gọi thoại trong app (WebRTC) ---
    CALL_RING_SECONDS: int = 45
    CALL_MAX_PER_10_MINUTES: int = 12
    # Khoá chung với coturn. Trống = chỉ nối thẳng (đủ khi hai máy cùng Wi-Fi, 4G thường không nối được).
    TURN_SECRET: str = ""
    TURN_HOST: str = ""  # trống = cùng địa chỉ mà app đang gọi API
    TURN_PORT: int = 3478

    # --- Hạn lưu trữ hội thoại (phân định §7.6) — P2-20 ---
    # Chat chuyến giữ 12 tháng; chat hỗ trợ giữ 24 tháng vì nó là BẰNG CHỨNG khiếu nại và
    # khiếu nại đến muộn. Quá hạn thì ẩn danh hoá, không xoá dòng: xoá là mất cả số liệu
    # thống kê lẫn khả năng chứng minh cuộc trò chuyện đó từng tồn tại.
    CHAT_RETENTION_MONTHS_TRIP: int = 12
    CHAT_RETENTION_MONTHS_SUPPORT: int = 24

    # --- Phân bổ doanh thu (SPEC 4.4) ---
    # Tài xế nhận 80% cước, nền tảng giữ TOÀN BỘ phần còn lại (trước đây 58% + 38% hụt 4% không ai
    # hạch toán). Tên mới có chủ ý: file .env trên máy chủ còn dòng DRIVER_SHARE_RATE=0.58 cũ, giữ tên
    # cũ thì mức mới không bao giờ có hiệu lực. Đổi số này phải tăng DRIVER_CONTRACT_VERSION.
    DRIVER_FARE_SHARE: Decimal = Decimal("0.80")
    PAYMENT_GATEWAY_FEE_RATE: Decimal = Decimal("0.02")  # ~2%, trừ trong phần nền tảng giữ
    INSURANCE_FEE_RATE: Decimal = Decimal("0.06")  # 5-8% (SPEC 10.3), trừ trong phần nền tảng giữ

    # --- Đưa xe đi việc: đăng kiểm, bảo dưỡng, rửa, sạc (trips/errands.py) ---
    # Giá trọn gói gồm quãng đường cả đi lẫn về và phút chờ ở nơi làm việc.
    ERRAND_BASE_PRICE: Decimal = Decimal("150000")
    ERRAND_INCLUDED_KM: Decimal = Decimal("10")
    ERRAND_PRICE_PER_KM: Decimal = Decimal("10000")
    ERRAND_FREE_WAIT_MINUTES: int = 60
    ERRAND_WAIT_FEE_PER_MINUTE: Decimal = Decimal("1000")  # 100% về tài xế như phí chờ đón
    ERRAND_WAIT_MAX_BILLABLE_MINUTES: int = 120
    ERRAND_START_HOUR: int = 7
    ERRAND_END_HOUR: int = 17
    ERRAND_MIN_STOP_M: int = 200

    # --- Phụ thu đón xa (SPEC 4.3) ---
    PICKUP_FREE_RADIUS_KM: Decimal = Decimal("5")
    PICKUP_SURCHARGE_AMOUNT: Decimal = Decimal("20000")

    # --- Ký quỹ (SPEC 8) ---
    ESCROW_ACCRUAL_RATE: Decimal = Decimal("0.15")  # 15% của driver_payout
    ESCROW_DEFAULT_TARGET: Decimal = Decimal("3000000")  # 3 triệu, range 3-5 triệu
    ESCROW_REFUND_DELAY_DAYS: int = 45  # 45-60 ngày

    # --- Matching (SPEC 6) ---
    MATCHING_RADIUS_STEPS_KM: list[int] = [5, 8, 12, 20]
    # Phạm vi tài xế tự chọn. Chưa chọn thì như trước: không bị gọi đi đón quá 12 km. Bước 20 km ở
    # trên vì vậy chỉ tới được người đã tự mở rộng.
    PICKUP_RANGE_CHOICES_KM: tuple[int, ...] = (1, 2, 3, 5, 8, 12, 15, 20)
    PICKUP_RANGE_DEFAULT_KM: int = 12
    MATCHING_OFFER_FANOUT: int = 5  # số tài xế được broadcast đồng thời
    # Tìm theo từng đợt: mời nhóm gần nhất, sau MATCHING_OFFER_TTL_SECONDS chưa ai nhận (hoặc cả
    # nhóm bấm bỏ qua) thì mời nhóm kế tiếp, tới hết MATCHING_TIMEOUT_SECONDS mới báo không có xe.
    MATCHING_TIMEOUT_SECONDS: int = 180
    MATCHING_OFFER_TTL_SECONDS: int = 20
    MATCHING_CANDIDATE_POOL: int = 100  # số tài xế gần nhất đem ra lọc ở mỗi bán kính
    MATCHING_SWEEP_SECONDS: float = 3.0  # 0 = tắt vòng quét
    # Bản đồ "Tài xế quanh đây" ở app khách. Khách thấy có người ở khoảng đó, không thấy đúng chỗ.
    DRIVER_MAP_RADIUS_KM: int = 3
    DRIVER_MAP_CELL_M: int = 200
    DRIVER_MAP_MAX_PINS: int = 40
    # Tài xế nhận rồi huỷ trước khi tới nơi: tự tìm người khác, khách không phải đặt lại.
    REMATCH_ON_DRIVER_CANCEL: bool = True
    # Đang bật nhận chuyến mà app im lặng quá lâu (tắt máy, mất mạng) thì tự tắt giúp.
    DRIVER_IDLE_OFFLINE_MINUTES: int = 30
    NEW_ZONE_SUBSIDY_AMOUNT: Decimal = Decimal(
        "20000"
    )  # trợ cấp vùng mới, lấy từ ngân sách marketing

    # --- Chống gian lận (SPEC 7) ---
    MAPS_PROVIDER: str = "haversine"  # "osrm" = đường bộ thật qua OSRM
    OSRM_URL: str = "https://router.project-osrm.org"
    # Thời tiết cho cảnh nền app, từ MET Norway: miễn phí, dùng kinh doanh được. Họ yêu cầu để lại
    # email hoặc trang web liên hệ; bỏ trống thì có thể bị chặn mà không báo trước.
    WEATHER_PROVIDER: str = "met_no"  # "off" = chỉ vẽ trời theo giờ
    WEATHER_URL: str = "https://api.met.no"
    WEATHER_CONTACT: str = "admin@goan.vn"
    WEATHER_CACHE_SECONDS: int = 900
    ROUTE_DEVIATION_FACTOR: Decimal = Decimal("1.5")
    ROUTE_DEVIATION_PENALTY_MULTIPLIER: Decimal = Decimal("2")
    FRAUD_STRIKE_LOCK_THRESHOLD: int = 3
    FACE_PROVIDER: str = "local"  # "mock" = luôn khớp, chỉ dùng cho test
    # Cosine của SFace, số nhà làm mô hình công bố. Đây KHÔNG phải phần trăm giống nhau.
    # Tên khác biến cũ SELFIE_MATCH_THRESHOLD: 0.85 còn sót trong .env mà áp vào thang này là ai cũng trượt.
    FACE_MATCH_THRESHOLD: float = 0.363
    SELFIE_MAX_ATTEMPTS: int = 3  # số lần chụp không khớp trước khi chuyển cho nhân viên
    SELFIE_RESPONSE_MINUTES: int = 10  # quá hạn không chụp thì tắt nhận chuyến
    SELFIE_AFTER_CLEAR_HOURS: int = (
        24  # nhân viên đã xác nhận đúng người thì thôi hỏi lại chừng này
    )
    SELFIE_EVIDENCE_DAYS: int = 365  # giữ ảnh của vụ đã xác nhận gian lận
    SELFIE_CHECK_MIN_INTERVAL_MINUTES: int = 30
    SELFIE_CHECK_MAX_INTERVAL_MINUTES: int = 90

    # --- Chuyến đi / ví ---
    CANCELLATION_GRACE_MINUTES: int = 5
    CANCELLATION_FEE: Decimal = Decimal("20000")
    WALLET_HOLD_HOURS: int = 24  # pending_balance -> available_balance

    # --- Hợp đồng hợp tác tài xế (ký điện tử trong app) ---
    DRIVER_CONTRACT_REQUIRED: bool = True  # chưa ký phiên bản hiện hành thì không bật nhận chuyến
    DRIVER_PHOTO_HOURS_AFTER_TRIP: int = 24  # số này ghi trong hợp đồng, đổi thì tăng version
    DRIVER_CONTRACT_VERSION: str = "2026.12-4"

    # --- Khuyến mãi & giới thiệu bạn (ngân sách marketing; tài xế KHÔNG bị trừ) ---
    # Nền tảng giữ 20% cước, trừ bảo hiểm 6%: chuyến 100.000đ còn 14.000đ. Mã 15.000đ thì chính
    # chuyến dùng mã gần như tự bù; tặng 30.000đ như trước là bỏ tiền túi cho từng khách mới.
    REFERRAL_FRIEND_DISCOUNT: Decimal = Decimal("15000")  # bạn mới: giảm chuyến đầu
    REFERRAL_REWARD: Decimal = Decimal("15000")  # người giới thiệu: voucher sau khi bạn chạy xong
    REFERRAL_REWARD_VALID_DAYS: int = 90
    VOUCHER_MAX_TRANSFERS: int = 3  # một voucher riêng chuyển tay tối đa bấy nhiêu lần

    # --- Hạng thành viên: theo số chuyến trong 12 tháng, quyền lợi không tốn tiền ---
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

    # --- Bán thẻ quà tặng và gói hội viên (trả bằng VietQR) ---
    # Tắt cho tới khi chủ dự án chốt giá: đây là tiền thật thu trước của khách.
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

    # --- Bảng giá hai phần: hệ số theo khung giờ (giờ thường = 1) ---
    # Biểu giá cũ: km giờ đêm 24.000 / giờ thường 20.000 = 1,2; cao điểm 27.000 / 20.000 = 1,35.
    FARE_NIGHT_FACTOR: Decimal = Decimal("1.2")
    FARE_PEAK_FACTOR: Decimal = Decimal("1.35")
    # Khách trả tiền mặt nên cước và số giảm theo % làm tròn tới nghìn đồng gần nhất. 1 = không làm tròn.
    FARE_ROUND_TO: Decimal = Decimal("1000")
    TRIP_COMPLETE_RADIUS_M: int = 300  # tài xế phải ở gần điểm đến khi bấm kết thúc

    # --- Duyệt tài xế ---
    # Tài xế phải được nhân sự duyệt hồ sơ trên Console thì mới bật nhận chuyến. eKYC hiện là
    # bản giả lập nên bước duyệt bằng người là lớp kiểm tra thật duy nhất.
    DRIVER_APPROVAL_REQUIRED: bool = True

    # --- Thanh toán ---
    # cash_to_driver: khách trả thẳng cho tài xế (tiền mặt/chuyển khoản). Tài xế giữ tiền cước,
    # GoAn ghi phần của nền tảng thành công nợ trên ví tài xế và thu lại khi tài xế nộp tiền.
    # in_app: thu qua cổng thanh toán (chưa tích hợp — chỉ dùng khi có VNPay).
    PAYMENT_MODE: str = "cash_to_driver"
    # Nợ hoa hồng quá mức này thì tài xế phải nộp tiền rồi mới bật nhận chuyến được.
    DRIVER_CASH_DEBT_LIMIT: Decimal = Decimal("500000")

    # --- Thông báo đẩy ---
    PUSH_PROVIDER: str = "mock"  # mock | expo
    EXPO_PUSH_ACCESS_TOKEN: str = ""
    # Khoá tài khoản dịch vụ Firebase (JSON mã hoá base64) để gửi thẳng qua FCM tới app Android.
    FCM_SERVICE_ACCOUNT_B64: str = ""  # tuỳ chọn: bật "enhanced security" trên expo.dev thì điền

    # --- SMS OTP (xem app/integrations/sms.py) ---
    SMS_PROVIDER: str = "log"  # log | esms
    SMS_API_KEY: str = ""
    SMS_SECRET_KEY: str = ""
    SMS_BRANDNAME: str = ""
    SMS_OTP_TEMPLATE: str = ""

    # --- Đăng nhập bằng Gmail: gửi mã qua SMTP --- Trống SMTP_USER/SMTP_PASSWORD = chưa bật.
    # Dùng một hộp thư Gmail bật xác minh 2 bước rồi tạo "Mật khẩu ứng dụng" (không phải mật khẩu thường).
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_NAME: str = "GoAn"
    EMAIL_LOGIN_DOMAINS: tuple[str, ...] = ("gmail.com",)
    EMAIL_MAX_PER_DAY: int = 450  # Gmail thường cho khoảng 500 thư mỗi ngày

    # --- Mã QR tài xế tự tạo để đưa quán, gara ---
    DRIVER_QR_POINTS_MAX: int = 20
    # Thưởng người đưa mã, tính trên cước mỗi chuyến xong đặt qua mã đó, kể cả khi người khác chạy.
    # Trích từ phần của GoAn, không bao giờ vượt số GoAn thực giữ. 0 = tắt.
    DRIVER_POINT_BONUS_RATE: Decimal = Decimal("0")

    # --- Kéo khách, quán đi riêng ngoài app (fraud/private_deals.py) ---
    PRIVATE_DEAL_WATCH_HOURS: int = 3
    PRIVATE_DEAL_RADIUS_M: int = 400
    PRIVATE_DEAL_SIDELINE_DAYS: int = 90  # tạm mất quyền được mời trước và thưởng của mã

    # --- Link tải app hiển thị trong Console (trang Hệ thống) ---
    APP_RIDER_ANDROID_URL: str = (
        "https://expo.dev/artifacts/eas/3wJq6VSd83zOEeFWVFOjmy67u8kpFyfM1OCBpZhfkVU.apk"
    )
    APP_DRIVER_ANDROID_URL: str = (
        "https://expo.dev/artifacts/eas/ZDWY90eO-5bLZ7WhCCNiElktE2EOoMhdhLqq2TQRuM8.apk"
    )

    # --- Địa chỉ công khai (link theo dõi chuyến gửi cho người nhà) ---
    PUBLIC_BASE_URL: str = "http://103.167.88.194:8090"
    # Link theo dõi còn xem được bao lâu sau khi chuyến kết thúc.
    SHARE_LINK_GRACE_MINUTES: int = 30

    # --- Biên bản giao/nhận xe ---
    # Bắt tài xế lập biên bản nhận xe trước khi bắt đầu chuyến, và biên bản trả xe trước khi kết thúc.
    HANDOVER_REQUIRED: bool = True
    HANDOVER_MIN_PHOTOS: int = 4  # bốn góc xe
    HANDOVER_MAX_PHOTOS: int = 10
    HANDOVER_PHOTO_MAX_BYTES: int = 8 * 1024 * 1024
    # Khách không phản hồi biên bản trả xe trong thời gian này thì coi như đồng ý.
    HANDOVER_DISPUTE_WINDOW_HOURS: int = 24

    # --- Phí chờ: tài xế đã tới điểm đón mà chuyến chưa bắt đầu ---
    WAIT_FREE_MINUTES: int = 10
    WAIT_FEE_PER_MINUTE: Decimal = Decimal("2000")
    WAIT_MAX_BILLABLE_MINUTES: int = 60  # trần: tối đa 120.000đ phí chờ

    # --- Đặt hộ người khác ---
    PASSENGER_PIN_MAX_ATTEMPTS: int = 5

    # --- Đặt trước, hẹn giờ ---
    SCHEDULE_MIN_LEAD_MINUTES: int = 30  # hẹn sớm nhất sau 30 phút
    SCHEDULE_MAX_DAYS: int = 7
    SCHEDULE_DISPATCH_LEAD_MINUTES: int = 20  # bắt đầu tìm tài xế trước giờ hẹn
    SCHEDULE_FREE_CANCEL_MINUTES: int = 30  # huỷ miễn phí trước giờ hẹn

    # --- Địa chỉ quen ---
    SAVED_PLACES_MAX: int = 10

    # --- Tài xế: chế độ về nhà ---
    HOME_MODE_USES_PER_DAY: int = 2
    HOME_MODE_RADII_KM: tuple[int, ...] = (2, 3, 5)

    # --- Nộp công nợ bằng chuyển khoản VietQR ---
    # Mã BIN ngân hàng (vd 970436 = Vietcombank), số tài khoản, tên chủ tài khoản. Trống = chưa bật.
    BANK_BIN: str = ""
    BANK_ACCOUNT_NO: str = ""
    BANK_ACCOUNT_NAME: str = ""
    # Khoá xác thực webhook báo tiền về (định dạng SePay: header "Authorization: Apikey <khoá>").
    BANK_WEBHOOK_KEY: str = ""

    # --- Liên kết ví ZaloPay --- Trống = chưa bật. Khoá lấy ở Merchant Portal của ZaloPay.
    ZALOPAY_BASE_URL: str = "https://sb-openapi.zalopay.vn"  # thật: https://openapi.zalopay.vn
    ZALOPAY_APP_ID: str = ""
    ZALOPAY_KEY1: str = ""
    ZALOPAY_KEY2: str = ""
    ZALOPAY_RETURN_LINK: str = "goan://payment"

    # --- Thông tin công ty hiện trong app --- Trống thì app không hiện dòng đó.
    COMPANY_NAME: str = ""
    COMPANY_TAX_CODE: str = ""
    COMPANY_ADDRESS: str = ""
    COMPANY_EMAIL: str = ""
    COMPANY_HOTLINE: str = ""

    # --- Kích hoạt tài xế: chỉ bằng mã GoAn cấp tận tay tại văn phòng ---
    # Bật thì Console không "duyệt thẳng" được nữa; tài xế được nhận chuyến khi nhập đúng mã.
    DRIVER_ACTIVATION_REQUIRED: bool = True
    ACTIVATION_CODE_TTL_HOURS: int = 24
    ACTIVATION_MAX_ATTEMPTS: int = 5
    # Gọi video xác minh hồ sơ (Jitsi Meet; đổi sang máy chủ riêng thì sửa ở đây).
    VIDEO_CALL_BASE_URL: str = "https://meet.jit.si"

    # --- Chống gian lận (bảng ngưỡng; chỉnh ở đây, không rải trong code) ---
    # GPS: tốc độ suy ra giữa hai điểm vượt ngưỡng này là "dịch chuyển tức thời" (fake GPS).
    GPS_MAX_SPEED_KMH: float = 150.0
    GPS_JUMP_MIN_M: int = 300  # nhảy ngắn hơn coi là nhiễu GPS, không xét tốc độ
    # Xe đứng yên GPS vẫn rung vài mét mỗi lần đo. Cộng hết lại thì dừng đèn đỏ cũng ra km tính tiền.
    GPS_NOISE_M: int = 12
    GPS_SPOOF_FLAGS_FOR_INCIDENT: int = 3  # số lần nhảy bất thường trước khi lập hồ sơ
    # Quét QR: tài xế phải đang ở gần điểm đón (chặn gửi mã QR cho người ở xa để tạo chuyến ma).
    QR_REQUIRE_DRIVER_NEAR_PICKUP: bool = True
    QR_PICKUP_RADIUS_M: int = 500
    QR_RIDER_DRIVER_RADIUS_M: int = (
        300  # khi app khách gửi vị trí: khách và tài xế phải ở cạnh nhau
    )
    DRIVER_POSITION_MAX_AGE_SECONDS: int = 180
    # Báo "đã tới": xa hơn ngưỡng này thì từ chối (để không ăn phí huỷ khi chưa tới).
    ARRIVE_RADIUS_M: int = 500
    # Kết thúc chuyến phải có vị trí (app gửi hoặc GPS ping gần nhất), không có thì từ chối.
    TRIP_COMPLETE_REQUIRE_POSITION: bool = True
    # Phụ thu đón xa chỉ trả khi GPS lúc đi đón cho thấy tài xế thật sự chạy ít nhất tỉ lệ này.
    PICKUP_SURCHARGE_MIN_TRAVEL_RATIO: Decimal = Decimal("0.5")
    # Tài xế huỷ nhiều chuyến đã nhận trong 24 giờ thì lập hồ sơ cảnh báo.
    DRIVER_CANCEL_ABUSE_PER_DAY: int = 3
    # Chuyến được tính cho thưởng: đủ dài, đủ lâu, và mỗi khách chỉ góp tối đa N chuyến/kỳ.
    INCENTIVE_MIN_TRIP_KM: Decimal = Decimal("1.0")
    INCENTIVE_MIN_TRIP_MINUTES: int = 5
    INCENTIVE_MAX_TRIPS_PER_RIDER: int = 2
    # Cùng một cặp khách–tài xế đi quá số chuyến này trong 24 giờ: nghi thông đồng.
    COLLUSION_PAIR_TRIPS_PER_DAY: int = 3
    # Giới thiệu bạn: chuyến của bạn mới phải là chuyến thật, và có trần thưởng mỗi tháng.
    REFERRAL_MIN_TRIP_KM: Decimal = Decimal("1.0")
    REFERRAL_MIN_TRIP_MINUTES: int = 5
    REFERRAL_MAX_REWARDS_PER_MONTH: int = 20
    # Một tài xế chở quá nhiều "khách mới dùng mã chuyến đầu" trong 24 giờ: nghi tạo tài khoản ảo.
    FIRST_TRIP_PROMO_RIDERS_PER_DRIVER_DAY: int = 3
    # Mỗi khách chỉ có một chuyến đang mở cùng lúc.
    RIDER_MAX_ACTIVE_TRIPS: int = 1
    # Tài xế bị nghi gian lận (có hồ sơ chưa xử lý) thì tạm giữ lệnh rút tiền.
    WITHDRAW_BLOCK_ON_OPEN_INCIDENT: bool = True

    # --- Hardening ---
    RATE_LIMIT_PER_MINUTE: int = 120
    JSON_LOGS: bool = True

    # --- Quan sát hệ thống ---
    # Lỗi máy chủ báo về email, gửi bằng SMTP ở trên. Trống ALERT_EMAIL = gửi về chính hộp thư SMTP_USER.
    ALERTS_ENABLED: bool = True
    ALERT_EMAIL: str = ""
    ALERT_MAX_PER_DAY: int = 20
    SENTRY_DSN: str = ""  # trống = tắt, không cần cài sentry-sdk ở dev
    SENTRY_TRACES_SAMPLE_RATE: float = 0.1
    RELEASE: str = ""
    # Trace phân tán. Trống = tắt; gói OTel nằm ở requirements-observability.txt.
    OTEL_EXPORTER_OTLP_ENDPOINT: str = ""
    OTEL_SERVICE_NAME: str = "goan-api"
    OTEL_TRACES_SAMPLE_RATE: float = 0.1
    # Số liệu Prometheus ở /metrics. Đặt METRICS_TOKEN ở production để chỉ Prometheus scrape
    # được — /metrics phơi bày đường dẫn và tần suất gọi, không nên để công khai.
    METRICS_ENABLED: bool = True
    METRICS_TOKEN: str = ""

    # --- Idempotency ---
    IDEMPOTENCY_TTL_SECONDS: int = 86400  # giữ kết quả 24h
    IDEMPOTENCY_REQUIRED: bool = False  # bật khi mọi client đã gửi header (xem docs/QA)

    # --- Audit ---
    AUDIT_ENABLED: bool = True

    # --- Mã hoá CCCD at-rest (SPEC 13) ---
    NATIONAL_ID_ENCRYPTION_KEY: str = "dev-only-32-bytes-key-change-me!"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

_DEV_ENVS = {"dev", "local", "test", "ci"}
_WEAK_SECRETS = {"change-me-in-production", "dev-only-32-bytes-key-change-me!", ""}


def assert_production_safe(s: Settings) -> None:
    """Chặn khởi động máy chủ thật với cấu hình dev.

    DEBUG=True trả mã OTP thẳng trong response (ai cũng đăng nhập được mọi số điện thoại),
    và JWT_SECRET mặc định cho phép tự ký token với bất kỳ vai trò nào, kể cả quản trị.
    """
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
