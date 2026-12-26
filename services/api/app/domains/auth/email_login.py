"""Đăng nhập, đăng ký bằng Gmail: gửi mã 6 số vào hộp thư, ai đọc được thư thì là chủ hộp thư.

Ba ràng buộc:

- `User.email` là chữ khách tự gõ, chưa ai kiểm, nên KHÔNG dùng để đăng nhập. Chỉ `login_email`
  (đã chứng minh bằng mã) mới mở được tài khoản.
- Số điện thoại khai lúc đăng ký bằng Gmail là số CHƯA xác minh (`phone_verified=False`). Số đã có
  tài khoản thì không được gắn vào, và người cầm số đó không bị đưa vào tài khoản của người khai.
- Chỉ báo "chưa có tài khoản" sau khi mã đúng, không thì ai cũng dò được Gmail nào đang dùng GoAn.
"""

import logging
from datetime import datetime, timezone

from redis.asyncio import Redis
from sqlalchemy import select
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
)
from app.core.logging import log_event
from app.core.security import generate_otp
from app.domains.auth import service as auth_service
from app.domains.auth.schemas import TokenPair
from app.domains.users import repository as users_repo
from app.domains.users.models import DriverProfile, User
from app.integrations import email as mailer
from app.redis_client import OTP_KEY

logger = logging.getLogger("goan.auth")


def enabled() -> bool:
    return settings.DEBUG or mailer.configured()


def canonical(email: str) -> str:
    """Gmail bỏ qua dấu chấm và phần sau dấu cộng: `a.b+x@gmail.com` và `ab@gmail.com` là một hộp thư.

    Không gộp thì một người mở được vô số tài khoản để lấy ưu đãi khách mới.
    """
    local, _, domain = email.strip().lower().rpartition("@")
    if domain == "googlemail.com":
        domain = "gmail.com"
    if domain not in settings.EMAIL_LOGIN_DOMAINS:
        raise AppError("Hiện chỉ đăng nhập được bằng địa chỉ Gmail (@gmail.com)")
    if domain == "gmail.com":
        local = local.split("+", 1)[0].replace(".", "")
    if not local:
        raise AppError("Địa chỉ Gmail chưa đúng")
    return f"{local}@{domain}"


def mask(email: str) -> str:
    local, _, domain = email.partition("@")
    return f"{local[:2]}***@{domain}"


def _identity(login_email: str) -> str:
    return f"email:{login_email}"


async def request_code(redis: Redis, email: str) -> str:
    if not enabled():
        raise AppError("Đăng nhập bằng Gmail chưa bật. Dùng số điện thoại để tiếp tục.")
    identity = _identity(canonical(email))
    await auth_service.consume_otp_quota(redis, identity)
    await _consume_daily_budget(redis)
    code = generate_otp()
    key = OTP_KEY.format(phone=identity)
    await redis.set(key, code, ex=settings.OTP_TTL_SECONDS)
    await redis.delete(auth_service.attempts_key(identity))
    if mailer.configured():
        try:
            await mailer.send_code(email.strip().lower(), code)
        except mailer.EmailError as exc:
            await redis.delete(key)
            raise AppError(str(exc)) from exc
    log_event(logger, "otp_issued", channel="email")
    return code


async def _consume_daily_budget(redis: Redis) -> None:
    """Gmail khoá gửi cả ngày khi vượt hạn mức, nên dừng sớm hơn một chút và nói rõ lối khác."""
    day = datetime.now(timezone.utc).strftime("%Y%m%d")
    key = f"email:sent:{day}"
    try:
        count = await redis.incr(key)
        if count == 1:
            await redis.expire(key, 2 * 86400)
    except Exception:
        logger.warning("Redis lỗi khi đếm thư trong ngày, cho qua", exc_info=True)
        return
    if count > settings.EMAIL_MAX_PER_DAY:
        log_event(logger, "email_daily_budget_exceeded")
        raise RateLimitedError(
            "Hôm nay đã hết lượt gửi thư. Đăng nhập bằng số điện thoại, hoặc thử lại vào ngày mai."
        )


async def _by_login_email(db: AsyncSession, login_email: str, role: UserRole) -> User | None:
    stmt = select(User).where(User.login_email == login_email, User.role == role)
    return (await db.execute(stmt)).scalar_one_or_none()


async def verify_and_login(
    db: AsyncSession,
    redis: Redis,
    *,
    email: str,
    otp: str,
    role: UserRole,
    full_name: str | None,
    phone: str | None,
    accept_terms: bool,
) -> tuple[User, TokenPair]:
    if role not in auth_service.PUBLIC_SIGNUP_ROLES:
        raise PermissionDeniedError("Không thể đăng nhập với vai trò này")
    login_email = canonical(email)
    identity = _identity(login_email)
    await auth_service.check_otp(redis, identity, otp)

    user = await _by_login_email(db, login_email, role)
    if user is not None:
        if user.status is UserStatus.BANNED:
            raise PermissionDeniedError("Tài khoản đã bị khoá")
        await auth_service.spend_otp(redis, identity)
        return user, await auth_service.issue_tokens(redis, user)

    # Mã đúng nhưng chưa có tài khoản: KHÔNG tiêu mã, app hỏi thêm thông tin rồi gửi lại cùng mã.
    if not (full_name and full_name.strip() and phone and accept_terms):
        raise SignupRequiredError("Gmail này chưa có tài khoản. Điền thông tin để đăng ký")
    if await users_repo.get_user_by_phone(db, phone) is not None:
        # Đếm như một lần nhập sai: không thì một mã dò được hàng loạt số đang dùng GoAn.
        await auth_service.count_failed_attempt(redis, identity)
        raise ConflictError(
            "Số này đã có tài khoản GoAn. Đăng nhập bằng số điện thoại, rồi liên kết Gmail ở mục "
            "Đăng nhập và bảo mật."
        )
    await auth_service.spend_otp(redis, identity)
    user = User(
        phone=phone,
        phone_verified=False,
        full_name=full_name.strip(),
        role=role,
        email=email.strip().lower(),
        login_email=login_email,
        terms_accepted_at=datetime.now(timezone.utc),
    )
    db.add(user)
    try:
        await db.flush()
        if role is UserRole.DRIVER:
            db.add(DriverProfile(user_id=user.id, license_number=""))
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("Tài khoản vừa được tạo ở máy khác. Đăng nhập lại.") from exc
    await db.refresh(user)
    log_event(logger, "user_registered", user_id=str(user.id), role=role.value, via="email")
    return user, await auth_service.issue_tokens(redis, user)


async def link(db: AsyncSession, redis: Redis, user: User, *, email: str, otp: str) -> User:
    if user.login_email:
        raise ConflictError("Tài khoản đã liên kết một Gmail. Huỷ liên kết trước khi đổi.")
    login_email = canonical(email)
    identity = _identity(login_email)
    await auth_service.check_otp(redis, identity, otp)
    if await _by_login_email(db, login_email, user.role) is not None:
        raise ConflictError("Gmail này đang gắn với một tài khoản GoAn khác")
    await auth_service.spend_otp(redis, identity)
    user.login_email = login_email
    if not user.email:
        user.email = email.strip().lower()
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("Gmail này đang gắn với một tài khoản GoAn khác") from exc
    log_event(logger, "login_email_linked", user_id=str(user.id))
    await _tell_owner(db, user, "Tài khoản GoAn vừa được liên kết với một Gmail để đăng nhập.")
    return user


async def unlink(db: AsyncSession, user: User) -> User:
    if not user.phone_verified:
        raise ConflictError(
            "Xác minh số điện thoại trước đã. Huỷ Gmail lúc này thì bạn không còn cách nào đăng nhập."
        )
    if user.login_email is not None:
        user.login_email = None
        await db.commit()
        log_event(logger, "login_email_unlinked", user_id=str(user.id))
        await _tell_owner(db, user, "Tài khoản GoAn vừa huỷ liên kết Gmail.")
    return user


async def verify_phone(db: AsyncSession, redis: Redis, user: User, *, phone: str, otp: str) -> User:
    """Chứng minh số điện thoại khai lúc đăng ký bằng Gmail (hoặc sửa lại số gõ nhầm)."""
    if user.phone_verified:
        raise ConflictError("Số điện thoại của bạn đã được xác minh")
    await auth_service.check_otp(redis, phone, otp)
    owner = await users_repo.get_user_by_phone(db, phone)
    if owner is not None and owner.id != user.id:
        raise ConflictError("Số này đang thuộc một tài khoản GoAn khác")
    await auth_service.spend_otp(redis, phone)
    user.phone = phone
    user.phone_verified = True
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("Số này đang thuộc một tài khoản GoAn khác") from exc
    log_event(logger, "phone_verified", user_id=str(user.id))
    return user


async def _tell_owner(db: AsyncSession, user: User, what: str) -> None:
    """Kẻ mượn máy vài phút có thể gắn Gmail của họ vào để quay lại sau: chủ máy phải thấy ngay."""
    from app.domains.notifications import service as notifications

    await notifications.push_soon(
        db,
        user.id,
        title="Đăng nhập và bảo mật",
        body=f"{what} Không phải bạn? Mở mục Đăng nhập và bảo mật.",
        data={"type": "security"},
    )
