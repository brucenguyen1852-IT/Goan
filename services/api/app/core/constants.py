"""Enum dùng chung toàn hệ thống (SPEC 3, 5.1, 7)."""

from enum import Enum


class UserRole(str, Enum):
    RIDER = "rider"
    DRIVER = "driver"
    ADMIN = "admin"


class UserStatus(str, Enum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    BANNED = "banned"


class DriverApprovalStatus(str, Enum):
    """Duyệt hồ sơ tài xế (P1-10). Khác với UserStatus: hồ sơ được duyệt rồi vẫn có thể bị
    khoá tài khoản vì gian lận, và ngược lại tài khoản đang hoạt động vẫn có thể chờ duyệt."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class OnlineStatus(str, Enum):
    OFFLINE = "offline"
    ONLINE = "online"
    ON_TRIP = "on_trip"


class EscrowStatus(str, Enum):
    ACCUMULATING = "accumulating"
    FULFILLED = "fulfilled"


class EscrowTransactionType(str, Enum):
    ACCRUAL = "accrual"
    PENALTY_DEDUCTION = "penalty_deduction"
    REFUND = "refund"


class TripStatus(str, Enum):
    REQUESTED = "requested"
    MATCHING = "matching"
    MATCHED = "matched"
    DRIVER_ARRIVING = "driver_arriving"
    QR_VERIFIED = "qr_verified"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    RATED = "rated"  # khách đã đánh giá — trạng thái cuối theo deck mục 3.3
    CANCELLED_BY_RIDER = "cancelled_by_rider"
    CANCELLED_BY_DRIVER = "cancelled_by_driver"
    NO_DRIVER_FOUND = "no_driver_found"


# Chuyến đã chốt tiền xong. `rated` là trạng thái SAU khi hoàn thành, tiền đã chia xong từ
# lúc `completed` — nên mọi thống kê tài chính và vận hành phải tính cả hai.
#
# Đây là bài học từ một lỗi thật: khi thêm trạng thái `rated`, báo cáo đối soát vẫn lọc
# `status == completed` nên mỗi chuyến được khách đánh giá là biến mất khỏi báo cáo tài chính
# của ngày hôm đó. Dùng hằng số chung để lần sau thêm trạng thái hậu-hoàn-thành thì không
# phải đi tìm lại từng chỗ lọc.
SETTLED_TRIP_STATUSES = frozenset({TripStatus.COMPLETED, TripStatus.RATED})

TERMINAL_TRIP_STATUSES = frozenset(
    {
        TripStatus.COMPLETED,
        TripStatus.RATED,
        TripStatus.CANCELLED_BY_RIDER,
        TripStatus.CANCELLED_BY_DRIVER,
        TripStatus.NO_DRIVER_FOUND,
    }
)


class TripEventType(str, Enum):
    """Dấu vết vòng đời chuyến (SPEC 4 — bảng trip_events).

    Khác audit_logs (ghi theo REQUEST HTTP): bảng này ghi theo CHUYẾN, kể cả những chuyển
    trạng thái do hệ thống tự làm — hết hạn matching, job nền. Khi khách khiếu nại "sao chuyến
    của tôi bị huỷ", đây là thứ CSKH mở ra xem.
    """

    CREATED = "created"
    MATCHING_STARTED = "matching_started"
    OFFER_SENT = "offer_sent"
    DRIVER_ACCEPTED = "driver_accepted"
    DRIVER_ASSIGNED_MANUALLY = "driver_assigned_manually"
    DRIVER_ARRIVED = "driver_arrived"
    QR_VERIFIED = "qr_verified"
    GPS_RECORDED = "gps_recorded"
    COMPLETED = "completed"
    RATED = "rated"
    CANCELLED = "cancelled"
    NO_DRIVER_FOUND = "no_driver_found"
    MATCHING_RETRIED = "matching_retried"
    FRAUD_FLAGGED = "fraud_flagged"
    PASSENGER_PIN_VERIFIED = "passenger_pin_verified"
    HANDOVER_SUBMITTED = "handover_submitted"
    HANDOVER_CONFIRMED = "handover_confirmed"
    HANDOVER_DISPUTED = "handover_disputed"
    SOS_RAISED = "sos_raised"
    ERRAND_ARRIVED = "errand_arrived"
    ERRAND_DONE = "errand_done"


class TripActorType(str, Enum):
    RIDER = "rider"
    DRIVER = "driver"
    ADMIN = "admin"
    SYSTEM = "system"


class TimeBand(str, Enum):
    NORMAL = "normal"
    NIGHT = "night"
    PEAK = "peak"


class FraudType(str, Enum):
    GHOST_TRIP = "ghost_trip"
    ROUTE_DEVIATION = "route_deviation"
    OFF_APP_PAYMENT = "off_app_payment"
    DRIVER_SWAP = "driver_swap"
    GPS_SPOOFING = "gps_spoofing"  # vị trí nhảy bất thường (app giả lập GPS)
    COLLUSION = "collusion"  # khách–tài xế thông đồng tạo chuyến để ăn thưởng/khuyến mãi
    CANCEL_ABUSE = "cancel_abuse"  # nhận rồi huỷ hàng loạt
    PROMO_ABUSE = "promo_abuse"  # lạm dụng mã giới thiệu/khuyến mãi


class FraudDetectedBy(str, Enum):
    SYSTEM = "system"
    REPORT = "report"


class FraudSeverity(str, Enum):
    WARNING = "warning"
    ACCOUNT_LOCKED = "account_locked"


class PartnerType(str, Enum):
    RESTAURANT = "restaurant"
    HOTEL = "hotel"
    INSURANCE = "insurance"
    GARAGE = "garage"  # gara, trung tâm đăng kiểm: nơi làm việc của chuyến đưa xe đi việc


class PaymentMethod(str, Enum):
    IN_APP_CARD = "in_app_card"
    IN_APP_WALLET = "in_app_wallet"
    CASH_DISABLED = "cash_disabled"  # chỉ để log, không cho chọn (SPEC 9)
    CASH_TO_DRIVER = "cash_to_driver"  # khách trả thẳng tài xế (tiền mặt/chuyển khoản)


class PaymentStatus(str, Enum):
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"
    REFUNDED = "refunded"


class WalletTransactionType(str, Enum):
    TRIP_PAYOUT = "trip_payout"
    ESCROW_HOLD = "escrow_hold"
    PAYOUT_WITHDRAWAL = "payout_withdrawal"
    INCENTIVE = "incentive"  # thưởng chương trình (ngân sách nền tảng, không lấy từ cước)
    CASH_COLLECTED = "cash_collected"  # tài xế đã cầm tiền khách trả -> trừ ví (thành công nợ)
    DEBT_SETTLEMENT = "debt_settlement"  # tài xế nộp tiền công nợ cho GoAn


class FraudReviewStatus(str, Enum):
    PENDING = "pending"
    CLEARED = "cleared"
    CONFIRMED = "confirmed"
