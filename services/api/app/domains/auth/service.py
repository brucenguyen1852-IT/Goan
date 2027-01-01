import hmac
import logging
import uuid
from datetime import datetime, timezone

from redis.asyncio import Redis
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import UserRole, UserStatus
from app.core.exceptions import (
    AppError,
    ConflictError,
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
from app.domains.notifications import service as notifications
from app.domains.users import repository as users_repo
from app.domains.users.models import DriverProfile, User
from app.redis_client import OTP_KEY, OTP_QUOTA_KEY

logger = logging.getLogger("goan.auth")

PUBLIC_SIGNUP_ROLES = frozenset({UserRole.RIDER, UserRole.DRIVER})


async def consume_otp_quota(redis: Redis, phone: str) -> None:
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


async def consume_sms_budget(redis: Redis, client_ip: str) -> None:
    now = datetime.now(timezone.utc)
    windows = (
        (f"sms:ip:{client_ip}:{now:%Y%m%d%H}", 3600, settings.SMS_MAX_PER_IP_HOUR, "ip"),
        (f"sms:sent:{now:%Y%m%d}", 2 * 86400, settings.SMS_MAX_PER_DAY, "day"),
    )
    for key, ttl, limit, window in windows:
        try:
            count = await redis.incr(key)
            if count == 1:
                await redis.expire(key, ttl)
        except Exception:
            logger.warning("Redis lỗi khi đếm SMS, cho qua", exc_info=True)
            return
        if count > limit:
            log_event(logger, "sms_budget_exceeded", window=window)
            raise RateLimitedError(
                "Đang có quá nhiều yêu cầu gửi mã. Bạn thử lại sau, hoặc đăng nhập bằng Gmail."
            )


async def consume_recipient_quota(redis: Redis, phone: str) -> None:
    key = f"sms:to:{phone}:{datetime.now(timezone.utc):%Y%m%d}"
    count = await redis.incr(key)
    if count == 1:
        await redis.expire(key, 2 * 86400)
    if count > settings.SMS_MAX_TEXTS_PER_RECIPIENT_DAY:
        log_event(logger, "sms_budget_exceeded", window="recipient")
        raise RateLimitedError("Số này đã nhận đủ tin nhắn trong hôm nay")


PILOT_OTP_LIST = "otp:pilot:recent"


async def _remember_pilot_otp(redis: Redis, phone: str, otp: str) -> None:
    import json
    import time

    try:
        item = json.dumps({"phone": phone, "code": otp, "at": int(time.time())})
        await redis.lpush(PILOT_OTP_LIST, item)  # type: ignore[misc]
        await redis.ltrim(PILOT_OTP_LIST, 0, 49)  # type: ignore[misc]
        await redis.expire(PILOT_OTP_LIST, settings.OTP_TTL_SECONDS * 4)
    except Exception:
        logger.warning("Không lưu được OTP chạy thử", exc_info=True)


async def request_otp(redis: Redis, phone: str, client_ip: str) -> tuple[str, str]:
    await consume_otp_quota(redis, phone)
    if not settings.DEBUG and settings.SMS_PROVIDER != "log":
        await consume_sms_budget(redis, client_ip)
    otp = generate_otp()
    await redis.set(OTP_KEY.format(phone=phone), otp, ex=settings.OTP_TTL_SECONDS)
    await redis.delete(attempts_key(phone))
    channel = "console"
    if not settings.DEBUG:
        from app.integrations.sms import SmsError, send_otp

        try:
            channel = await send_otp(phone, otp)
        except SmsError as exc:
            await redis.delete(OTP_KEY.format(phone=phone))
            raise AppError(str(exc)) from exc
    if not settings.DEBUG and settings.SMS_PROVIDER == "log":
        await _remember_pilot_otp(redis, phone, otp)
    log_event(logger, "otp_issued", phone=phone, channel=channel)
    if settings.DEBUG:
        logger.debug("DEV OTP %s -> %s", phone, otp)
    return otp, channel


def attempts_key(phone: str) -> str:
    return OTP_KEY.format(phone=phone) + ":attempts"


def _who(identity: str) -> str:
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
    key = OTP_KEY.format(phone=phone)
    stored = await redis.get(key)
    if stored is None:
        raise UnauthorizedError("Mã đã hết hạn, bấm Gửi lại mã")
    if isinstance(stored, bytes):
        stored = stored.decode()
    if not hmac.compare_digest(str(stored).encode(), str(otp).encode()):
        await count_failed_attempt(redis, phone)
        raise UnauthorizedError("Mã chưa đúng, bạn kiểm tra lại")


async def keep_otp(redis: Redis, phone: str) -> None:
    await redis.expire(OTP_KEY.format(phone=phone), settings.OTP_TTL_SECONDS)


async def spend_otp(redis: Redis, phone: str) -> None:
    if not await redis.delete(OTP_KEY.format(phone=phone)):
        raise UnauthorizedError("Mã đã hết hạn, bấm Gửi lại mã")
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
    user = await users_repo.get_user_by_phone(
        db, phone, role
    ) or await users_repo.get_user_by_phone(db, phone, UserRole.ADMIN)

    if user is None:
        _validate_role(phone, role)

    await check_otp(redis, phone, otp)
    if user is not None and user.status is UserStatus.BANNED:
        raise PermissionDeniedError("Tài khoản đã bị khoá")
    if user is None and not (full_name and full_name.strip()):
        await keep_otp(redis, phone)
        twin = await users_repo.get_twin(db, role, phone=phone)
        raise SignupRequiredError(
            "Số này chưa có tài khoản. Điền thông tin để đăng ký",
            details={"known_name": twin.full_name if twin else None},
        )
    await spend_otp(redis, phone)

    if user is not None and not user.phone_verified:
        raise PermissionDeniedError(
            "Số này đang khai trong một tài khoản đăng ký bằng Gmail. Đăng nhập bằng Gmail đó rồi "
            "xác minh số ở mục Đăng nhập và bảo mật. Không phải bạn thì liên hệ GoAn."
        )

    if user is None:
        user = User(
            phone=phone, full_name=(full_name or "").strip(), role=role, email=email or None
        )
        if accept_terms:
            user.terms_accepted_at = datetime.now(timezone.utc)
        db.add(user)
        try:
            await db.flush()
            if role is UserRole.DRIVER:
                db.add(DriverProfile(user_id=user.id, license_number=license_number or ""))
            await db.commit()
        except IntegrityError as exc:
            await db.rollback()
            raise ConflictError("Tài khoản vừa được tạo ở máy khác. Đăng nhập lại.") from exc
        await db.refresh(user)
        log_event(logger, "user_registered", user_id=str(user.id), role=role.value)

    return user, await issue_tokens(redis, user)


def _validate_role(phone: str, role: UserRole) -> None:
    if role not in PUBLIC_SIGNUP_ROLES:
        log_event(logger, "signup_role_rejected", phone=phone, requested_role=role.value)
        raise PermissionDeniedError(
            "Không thể tự đăng ký với vai trò này. Tài khoản nội bộ do quản trị viên tạo."
        )


async def issue_tokens(redis: Redis, user: User, *, family: str | None = None) -> TokenPair:
    family = family or new_token_family()
    jti = new_jti()
    await token_store.register(redis, jti=jti, family=family)
    return TokenPair(
        access_token=create_access_token(str(user.id), user.role.value, family=family),
        refresh_token=create_refresh_token(str(user.id), user.role.value, jti=jti, family=family),
    )


async def refresh_tokens(db: AsyncSession, redis: Redis, refresh_token: str) -> TokenPair:
    payload = decode_token(refresh_token, expected_type=REFRESH_TOKEN)
    user_id = str(payload["sub"])
    family = payload.get("fam")

    if await token_store.is_cut_off(
        redis, user_id=user_id, family=family, issued_at=int(payload.get("iat") or 0)
    ):
        raise UnauthorizedError("Phiên đăng nhập đã bị thu hồi, vui lòng đăng nhập lại")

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


async def logout(db: AsyncSession, redis: Redis, access_or_refresh_payload: dict) -> None:
    family = access_or_refresh_payload.get("fam")
    if family:
        await token_store.revoke_family(redis, family)
        await notifications.forget_login(
            db, uuid.UUID(access_or_refresh_payload["sub"]), str(family)
        )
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
