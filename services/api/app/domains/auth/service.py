"""Auth service: đăng nhập bằng SĐT + OTP. MVP gửi OTP qua log thay vì SMS thật (SPEC 12 Phase 0)."""

import hmac
import logging
from datetime import datetime, timezone

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import UserRole, UserStatus
from app.core.exceptions import (
    AppError,
    PermissionDeniedError,
    RateLimitedError,
    SignupRequiredError,
    UnauthorizedError,
)
from app.core.logging import log_event
from app.core.security import (
    REFRESH_TOKEN,
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_otp,
    new_jti,
    new_token_family,
)
from app.domains.auth import tokens as token_store
from app.domains.auth.schemas import TokenPair
from app.domains.users import repository as users_repo
from app.domains.users.models import DriverProfile, User
from app.redis_client import OTP_KEY, OTP_QUOTA_KEY

logger = logging.getLogger("goan.auth")

# Vai trò được phép tạo qua đăng ký công khai bằng SĐT + OTP.
# ADMIN cố ý KHÔNG nằm trong danh sách này.
PUBLIC_SIGNUP_ROLES = frozenset({UserRole.RIDER, UserRole.DRIVER})


async def consume_otp_quota(redis: Redis, phone: str) -> None:
    """Chặn gửi OTP quá nhiều cho CÙNG MỘT SỐ.

    Mỗi tin nhắn là chi phí thật, và kẻ xấu có thể dùng số của người khác để quấy rối họ.
    Redis lỗi thì cho qua — mất hạn mức còn hơn không ai đăng nhập được.
    """
    windows = (
        ("5m", settings.OTP_PHONE_WINDOW_SECONDS, settings.OTP_MAX_PER_PHONE_WINDOW),
        ("1d", 86400, settings.OTP_MAX_PER_PHONE_DAY),
    )
    for name, ttl, limit in windows:
        key = OTP_QUOTA_KEY.format(phone=phone, window=name)
        try:
            count = await redis.incr(key)
            if count == 1:
                await redis.expire(key, ttl)
        except Exception:
            logger.warning("Redis lỗi khi tính hạn mức OTP, cho qua", exc_info=True)
            return
        if count > limit:
            log_event(logger, "otp_quota_exceeded", phone=_who(phone), window=name)
            raise RateLimitedError(
                "Bạn đã yêu cầu mã quá nhiều lần. Vui lòng thử lại sau ít phút.",
                details={"window": name, "limit": limit},
            )


PILOT_OTP_LIST = "otp:pilot:recent"


async def _remember_pilot_otp(redis: Redis, phone: str, otp: str) -> None:
    """Giai đoạn chạy thử chưa có SMS: lưu mã gần nhất để nhân viên xem trong Console và đọc cho
    người đang đăng nhập. Chỉ bật khi SMS_PROVIDER=log; có SMS thật là tự tắt."""
    import json
    import time

    try:
        item = json.dumps({"phone": phone, "code": otp, "at": int(time.time())})
        await redis.lpush(PILOT_OTP_LIST, item)  # type: ignore[misc]
        await redis.ltrim(PILOT_OTP_LIST, 0, 49)  # type: ignore[misc]
        await redis.expire(PILOT_OTP_LIST, settings.OTP_TTL_SECONDS * 4)
    except Exception:
        logger.warning("Không lưu được OTP chạy thử", exc_info=True)


async def request_otp(redis: Redis, phone: str) -> str:
    await consume_otp_quota(redis, phone)
    otp = generate_otp()
    await redis.set(OTP_KEY.format(phone=phone), otp, ex=settings.OTP_TTL_SECONDS)
    await redis.delete(attempts_key(phone))
    # Không log OTP ra plaintext ở production (ngoại trừ chế độ chạy thử SMS_PROVIDER=log).
    if not settings.DEBUG:
        from app.integrations.sms import SmsError, send_otp

        try:
            await send_otp(phone, otp)
        except SmsError as exc:
            await redis.delete(OTP_KEY.format(phone=phone))
            raise AppError(str(exc)) from exc
    if not settings.DEBUG and settings.SMS_PROVIDER == "log":
        await _remember_pilot_otp(redis, phone, otp)
    log_event(logger, "otp_issued", phone=phone, channel=settings.SMS_PROVIDER)
    if settings.DEBUG:
        logger.debug("DEV OTP %s -> %s", phone, otp)
    return otp


def attempts_key(phone: str) -> str:
    return OTP_KEY.format(phone=phone) + ":attempts"


def _who(identity: str) -> str:
    """Mã gửi qua Gmail dùng chung cơ chế này với khoá `email:<địa chỉ>`; địa chỉ không vào log."""
    return "email" if identity.startswith("email:") else identity


async def count_failed_attempt(redis: Redis, phone: str) -> None:
    key = attempts_key(phone)
    attempts = await redis.incr(key)
    if attempts == 1:
        await redis.expire(key, settings.OTP_TTL_SECONDS)
    if attempts >= settings.OTP_MAX_ATTEMPTS:
        await redis.delete(OTP_KEY.format(phone=phone), key)
        log_event(logger, "otp_attempts_exhausted", phone=_who(phone))
        raise UnauthorizedError("Nhập sai quá nhiều lần, mã đã bị huỷ. Vui lòng gửi mã mới")


async def check_otp(redis: Redis, phone: str, otp: str) -> None:
    """Kiểm tra OTP mà CHƯA tiêu, đếm số lần sai cho TỪNG mã.

    Mã 6 số chỉ có 1 triệu khả năng. Hạn mức theo IP không đủ: kẻ xấu xoay IP (proxy, 4G)
    dò được mã của số người khác và chiếm tài khoản — kể cả tài khoản tài xế có tiền trong ví.
    Sai quá OTP_MAX_ATTEMPTS lần thì huỷ mã, buộc xin mã mới (vốn bị giới hạn theo số).
    """
    key = OTP_KEY.format(phone=phone)
    stored = await redis.get(key)
    if stored is None:
        raise UnauthorizedError("OTP đã hết hạn, vui lòng gửi lại")
    if isinstance(stored, bytes):
        stored = stored.decode()
    if not hmac.compare_digest(str(stored), str(otp)):
        await count_failed_attempt(redis, phone)
        raise UnauthorizedError("OTP không đúng")


async def spend_otp(redis: Redis, phone: str) -> None:
    """Tiêu mã. Hai lệnh cùng một mã tới cùng lúc thì chỉ một lệnh xoá được khoá."""
    if not await redis.delete(OTP_KEY.format(phone=phone)):
        raise UnauthorizedError("OTP đã hết hạn, vui lòng gửi lại")
    await redis.delete(attempts_key(phone))


async def verify_otp_and_login(
    db: AsyncSession,
    redis: Redis,
    *,
    phone: str,
    otp: str,
    full_name: str | None,
    role: UserRole,
    license_number: str | None,
    email: str | None = None,
    accept_terms: bool = False,
) -> tuple[User, TokenPair]:
    """Xác thực OTP rồi đăng nhập, hoặc đăng ký nếu số này chưa có tài khoản.

    Thứ tự có chủ ý: kiểm tra dữ liệu TRƯỚC khi tiêu OTP. Nếu tiêu trước rồi mới báo lỗi
    "thiếu họ tên" thì người dùng phải xin mã mới dù họ vừa gõ đúng mã — mà mỗi mã là một
    tin SMS tốn tiền và hạn mức chỉ 3 lượt mỗi 5 phút.
    """
    user = await users_repo.get_user_by_phone(db, phone)

    if user is None:
        _validate_signup(phone, role, full_name, license_number)
    elif user.status is UserStatus.BANNED:
        # Từ chối trước khi tiêu OTP: tài khoản bị khoá thì mã còn hay hết đều không đổi
        # kết quả, và không nên đốt mã của họ.
        raise PermissionDeniedError("Tài khoản đã bị khoá")

    await check_otp(redis, phone, otp)
    await spend_otp(redis, phone)

    if user is not None and not user.phone_verified:
        # Số này do người đăng ký bằng Gmail tự khai, chưa ai chứng minh. Người vừa nhập đúng OTP
        # mới là chủ số, nhưng cho vào thẳng là đưa họ vào tài khoản (chuyến, địa chỉ nhà) của
        # người khác nếu số bị khai nhầm.
        raise PermissionDeniedError(
            "Số này đang khai trong một tài khoản đăng ký bằng Gmail. Đăng nhập bằng Gmail đó rồi "
            "xác minh số ở mục Đăng nhập và bảo mật. Không phải bạn thì liên hệ GoAn."
        )

    if user is None:
        user = User(phone=phone, full_name=full_name or "", role=role, email=email or None)
        if accept_terms:
            user.terms_accepted_at = datetime.now(timezone.utc)
        db.add(user)
        await db.flush()
        if role is UserRole.DRIVER:
            db.add(DriverProfile(user_id=user.id, license_number=license_number or ""))
        await db.commit()
        await db.refresh(user)
        log_event(logger, "user_registered", user_id=str(user.id), role=role.value)

    return user, await issue_tokens(redis, user)


def _validate_signup(
    phone: str, role: UserRole, full_name: str | None, license_number: str | None
) -> None:
    """Kiểm tra điều kiện đăng ký. Tách riêng để gọi được trước khi tiêu OTP."""
    # Đăng ký công khai CHỈ được tạo tài khoản khách hoặc tài xế.
    # Không có kiểm tra này thì bất kỳ ai gửi role="admin" cũng thành quản trị viên, đọc
    # được toàn bộ hồ sơ gian lận và báo cáo đối soát, và quyết định được các vụ gian lận —
    # tức là khoá tài xế và giữ ký quỹ của họ.
    # Tài khoản nội bộ chỉ tạo bằng `python -m scripts.create_admin` trên máy chủ.
    if role not in PUBLIC_SIGNUP_ROLES:
        log_event(logger, "signup_role_rejected", phone=phone, requested_role=role.value)
        raise PermissionDeniedError(
            "Không thể tự đăng ký với vai trò này. Tài khoản nội bộ do quản trị viên tạo."
        )
    if not full_name:
        raise SignupRequiredError("Số này chưa có tài khoản. Điền thông tin để đăng ký")
    # Tài xế khai GPLX trong hồ sơ đăng ký (domains/onboarding), không bắt ở bước OTP.


async def issue_tokens(redis: Redis, user: User, *, family: str | None = None) -> TokenPair:
    """Cấp cặp token mới. Không truyền family = đăng nhập mới (mở một họ token mới)."""
    family = family or new_token_family()
    jti = new_jti()
    await token_store.register(redis, jti=jti, family=family)
    return TokenPair(
        access_token=create_access_token(str(user.id), user.role.value, family=family),
        refresh_token=create_refresh_token(str(user.id), user.role.value, jti=jti, family=family),
    )


async def refresh_tokens(db: AsyncSession, redis: Redis, refresh_token: str) -> TokenPair:
    """Xoay vòng: token cũ bị tiêu, cấp token mới cùng họ. Dùng lại token cũ = thu hồi cả họ."""
    payload = decode_token(refresh_token, expected_type=REFRESH_TOKEN)
    user_id = str(payload["sub"])
    family = payload.get("fam")

    if await token_store.is_cut_off(
        redis, user_id=user_id, family=family, issued_at=int(payload.get("iat") or 0)
    ):
        raise UnauthorizedError("Phiên đăng nhập đã bị thu hồi, vui lòng đăng nhập lại")

    # Token cấp trước khi có cơ chế xoay vòng thì không có "fam" — chấp nhận một lần rồi
    # nâng cấp sang họ mới, để bản deploy này không đá toàn bộ người dùng ra.
    if not family:
        log_event(logger, "refresh_legacy_token_upgraded", user_id=user_id)
        user = await _load_active_user(db, user_id)
        return await issue_tokens(redis, user)

    if await token_store.is_family_revoked(redis, family):
        raise UnauthorizedError("Phiên đăng nhập đã bị thu hồi, vui lòng đăng nhập lại")

    try:
        await token_store.consume(redis, jti=payload["jti"], family=family, user_id=user_id)
    except token_store.TokenReuseDetected as exc:
        raise UnauthorizedError(str(exc)) from exc

    user = await _load_active_user(db, user_id)
    return await issue_tokens(redis, user, family=family)


async def logout(redis: Redis, access_or_refresh_payload: dict) -> None:
    """Đăng xuất thiết bị hiện tại: thu hồi cả họ token của thiết bị đó."""
    family = access_or_refresh_payload.get("fam")
    if family:
        await token_store.revoke_family(redis, family)
        log_event(
            logger,
            "logout",
            user_id=str(access_or_refresh_payload.get("sub")),
            family=family,
        )


async def _load_active_user(db: AsyncSession, user_id: str) -> User:
    import uuid as _uuid

    user = await users_repo.get_user(db, _uuid.UUID(user_id))
    if user is None or user.status is UserStatus.BANNED:
        raise UnauthorizedError("Không thể làm mới token")
    return user
