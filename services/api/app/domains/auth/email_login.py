import json
import logging
import secrets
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
    SignupExpiredError,
    SignupRequiredError,
)
from app.core.logging import log_event
from app.core.security import generate_otp
from app.domains.auth import service as auth_service
from app.domains.auth.schemas import TokenPair
from app.domains.users import repository as users_repo
from app.domains.users.models import DriverProfile, User
from app.integrations import email as mailer
from app.redis_client import OTP_KEY, SIGNUP_KEY

logger = logging.getLogger("goan.auth")


def enabled() -> bool:
    return settings.DEBUG or mailer.configured()


def canonical(email: str) -> str:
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


def _identity(login_email: str) -> str:
    return f"email:{login_email}"


async def request_code(redis: Redis, email: str, client_ip: str) -> str:
    if not enabled():
        raise AppError("Đăng nhập bằng Gmail chưa bật. Dùng số điện thoại để tiếp tục.")
    identity = _identity(canonical(email))
    await auth_service.consume_otp_quota(redis, identity)
    await _consume_ip_quota(redis, client_ip)
    await consume_daily_budget(redis)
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


async def _consume_ip_quota(redis: Redis, client_ip: str) -> None:
    key = f"email:ip:{client_ip}:{datetime.now(timezone.utc):%Y%m%d%H}"
    try:
        count = await redis.incr(key)
        if count == 1:
            await redis.expire(key, 3600)
    except Exception:
        logger.warning("Redis lỗi khi đếm thư theo IP, cho qua", exc_info=True)
        return
    if count > settings.EMAIL_MAX_PER_IP_HOUR:
        log_event(logger, "email_ip_budget_exceeded")
        raise RateLimitedError("Đang có quá nhiều yêu cầu gửi mã. Bạn thử lại sau một giờ.")


async def sent_today(redis: Redis) -> int:
    day = datetime.now(timezone.utc).strftime("%Y%m%d")
    return int(await redis.get(f"email:sent:{day}") or 0)


async def consume_daily_budget(redis: Redis) -> None:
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
    db: AsyncSession, redis: Redis, *, email: str, otp: str, role: UserRole
) -> tuple[User, TokenPair]:
    if role not in auth_service.PUBLIC_SIGNUP_ROLES:
        raise PermissionDeniedError("Không thể đăng nhập với vai trò này")
    login_email = canonical(email)
    identity = _identity(login_email)
    await auth_service.check_otp(redis, identity, otp)
    await auth_service.spend_otp(redis, identity)

    user = await _by_login_email(db, login_email, role)
    if user is not None:
        if user.status is UserStatus.BANNED:
            raise PermissionDeniedError("Tài khoản đã bị khoá")
        return user, await auth_service.issue_tokens(redis, user)

    ticket = secrets.token_urlsafe(32)
    await redis.set(
        SIGNUP_KEY.format(ticket=ticket),
        json.dumps(
            {"login_email": login_email, "email": email.strip().lower(), "role": role.value}
        ),
        ex=settings.SIGNUP_TICKET_TTL_SECONDS,
    )
    twin = await users_repo.get_twin(db, role, login_email=login_email)
    phone = await _reusable_phone(db, twin, role)
    raise SignupRequiredError(
        "Gmail này chưa có tài khoản. Điền thông tin để đăng ký",
        details={
            "ticket": ticket,
            "known_name": twin.full_name if twin else None,
            "known_phone": f"{phone[:3]}****{phone[-3:]}" if phone else None,
        },
    )


async def _reusable_phone(db: AsyncSession, twin: User | None, role: UserRole) -> str | None:
    if twin is None or not twin.phone_verified:
        return None
    taken = await users_repo.get_user_by_phone(db, twin.phone, role)
    return None if taken else twin.phone


async def sign_up(
    db: AsyncSession,
    redis: Redis,
    *,
    ticket: str,
    full_name: str,
    phone: str | None,
    phone_otp: str | None,
) -> tuple[User, TokenPair]:
    key = SIGNUP_KEY.format(ticket=ticket)
    raw = await redis.get(key)
    if raw is None:
        raise SignupExpiredError("Phiên đăng ký đã hết hạn. Nhập lại Gmail để nhận mã mới.")
    data = json.loads(raw)
    login_email, role = data["login_email"], UserRole(data["role"])

    if phone:
        if not phone_otp:
            raise AppError("Nhập mã 6 số gửi tới số điện thoại")
        await auth_service.check_otp(redis, phone, phone_otp)
    else:
        twin = await users_repo.get_twin(db, role, login_email=login_email)
        phone = await _reusable_phone(db, twin, role)
        if phone is None:
            raise AppError("Nhập số điện thoại để đăng ký")

    user = await users_repo.get_user_by_phone(db, phone, role)
    if user is not None:
        if user.status is UserStatus.BANNED:
            raise PermissionDeniedError("Tài khoản đã bị khoá")
        if not user.phone_verified:
            raise PermissionDeniedError(
                "Số này đang khai trong một tài khoản đăng ký bằng Gmail khác. Đăng nhập bằng "
                "Gmail đó. Không phải bạn thì liên hệ GoAn."
            )
        if user.login_email:
            raise ConflictError("Số này đã gắn với một Gmail khác. Đăng nhập bằng số điện thoại.")

    if phone_otp:
        await auth_service.spend_otp(redis, phone)
    if not await redis.delete(key):
        raise SignupExpiredError("Phiên đăng ký đã hết hạn. Nhập lại Gmail để nhận mã mới.")

    is_new = user is None
    if user is None:
        user = User(
            phone=phone,
            phone_verified=True,
            full_name=full_name,
            role=role,
            email=data["email"],
            login_email=login_email,
            terms_accepted_at=datetime.now(timezone.utc),
        )
        db.add(user)
    else:
        user.login_email = login_email
        user.email = user.email or data["email"]
    try:
        await db.flush()
        if is_new and role is UserRole.DRIVER:
            db.add(DriverProfile(user_id=user.id, license_number=""))
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("Tài khoản vừa được tạo ở máy khác. Đăng nhập lại.") from exc
    await db.refresh(user)
    if is_new:
        log_event(logger, "user_registered", user_id=str(user.id), role=role.value, via="email")
    else:
        log_event(logger, "login_email_linked", user_id=str(user.id))
        await _tell_owner(db, user, "Tài khoản GoAn vừa được liên kết với một Gmail để đăng nhập.")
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
        if user.offers_email:
            from app.domains.company.marketing import consent

            consent.record(db, user, "email", False, "unlink", "Huỷ liên kết Gmail")
        user.login_email = None
        await db.commit()
        log_event(logger, "login_email_unlinked", user_id=str(user.id))
        await _tell_owner(db, user, "Tài khoản GoAn vừa huỷ liên kết Gmail.")
    return user


async def verify_phone(db: AsyncSession, redis: Redis, user: User, *, phone: str, otp: str) -> User:
    if user.phone_verified:
        raise ConflictError("Số điện thoại của bạn đã được xác minh")
    await auth_service.check_otp(redis, phone, otp)
    owner = await users_repo.get_user_by_phone(db, phone, user.role)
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
    from app.domains.notifications import service as notifications

    await notifications.push_soon(
        db,
        user.id,
        title="Đăng nhập và bảo mật",
        body=f"{what} Không phải bạn? Mở mục Đăng nhập và bảo mật.",
        data={"type": "security"},
    )
