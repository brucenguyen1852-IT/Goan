import logging

from fastapi import APIRouter, Depends, Request
from fastapi.security import HTTPAuthorizationCredentials
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import ConflictError
from app.core.logging import log_event
from app.core.security import decode_token
from app.database import get_db
from app.deps import bearer_scheme, get_current_user, get_redis
from app.domains.auth import email_login
from app.domains.auth import service as auth_service
from app.domains.auth import tokens as token_store
from app.domains.auth.schemas import (
    AuthMethods,
    EmailCodeRequest,
    EmailCodeResponse,
    EmailSignup,
    EmailVerify,
    OtpRequest,
    OtpRequestResponse,
    OtpVerify,
    RefreshRequest,
    TokenPair,
)
from app.domains.users.models import User

logger = logging.getLogger("goan.auth")

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/request-otp", response_model=OtpRequestResponse)
async def request_otp(
    payload: OtpRequest, request: Request, redis: Redis = Depends(get_redis)
) -> OtpRequestResponse:
    client_ip = request.client.host if request.client else "unknown"
    otp, channel = await auth_service.request_otp(redis, payload.phone, client_ip)
    return OtpRequestResponse(
        phone=payload.phone,
        expires_in_sec=settings.OTP_TTL_SECONDS,
        debug_otp=otp if settings.DEBUG else None,
        channel=channel,
    )


@router.post("/verify-otp", response_model=TokenPair)
async def verify_otp(
    payload: OtpVerify,
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> TokenPair:
    _, tokens = await auth_service.verify_otp_and_login(
        db,
        redis,
        phone=payload.phone,
        otp=payload.otp,
        full_name=payload.full_name,
        role=payload.role,
        license_number=payload.license_number,
        email=payload.email,
        accept_terms=payload.accept_terms,
    )
    return tokens


@router.get("/methods", response_model=AuthMethods)
async def auth_methods() -> AuthMethods:
    return AuthMethods(
        email=email_login.enabled(), sms=settings.DEBUG or settings.SMS_PROVIDER.lower() != "log"
    )


@router.post("/email/request", response_model=EmailCodeResponse)
async def request_email_code(
    payload: EmailCodeRequest, request: Request, redis: Redis = Depends(get_redis)
) -> EmailCodeResponse:
    """Gửi mã 6 số vào Gmail. Trả lời giống nhau dù Gmail đã có tài khoản hay chưa."""
    code = await email_login.request_code(
        redis, payload.email, request.client.host if request.client else "unknown"
    )
    return EmailCodeResponse(
        expires_in_sec=settings.OTP_TTL_SECONDS, debug_otp=code if settings.DEBUG else None
    )


@router.post("/email/verify", response_model=TokenPair)
async def verify_email_code(
    payload: EmailVerify,
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> TokenPair:
    _, tokens = await email_login.verify_and_login(
        db,
        redis,
        email=payload.email,
        otp=payload.otp,
        role=payload.role,
    )
    return tokens


@router.post("/email/signup", response_model=TokenPair)
async def sign_up_with_email(
    payload: EmailSignup,
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> TokenPair:
    """Đăng ký bằng Gmail đã xác nhận, kèm số điện thoại đã xác minh bằng mã."""
    _, tokens = await email_login.sign_up(
        db,
        redis,
        ticket=payload.ticket,
        full_name=payload.full_name,
        phone=payload.phone,
        phone_otp=payload.phone_otp,
    )
    return tokens


@router.post("/refresh", response_model=TokenPair)
async def refresh(
    payload: RefreshRequest,
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> TokenPair:
    """Xoay vòng token. Dùng lại một refresh token đã tiêu sẽ thu hồi cả phiên của thiết bị đó."""
    return await auth_service.refresh_tokens(db, redis, payload.refresh_token)


@router.post("/logout", status_code=204)
async def logout(
    payload: RefreshRequest,
    redis: Redis = Depends(get_redis),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Đăng xuất thiết bị hiện tại và ngừng gửi thông báo tới nó. Token đã hết hạn cũng không báo lỗi."""
    from app.core.security import REFRESH_TOKEN

    try:
        claims = decode_token(payload.refresh_token, expected_type=REFRESH_TOKEN)
    except Exception:
        return None
    await auth_service.logout(db, redis, claims)
    return None


@router.post("/logout-others", status_code=204)
async def logout_others(
    user: User = Depends(get_current_user),
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    redis: Redis = Depends(get_redis),
) -> None:
    """Đăng xuất mọi thiết bị khác. Máy kia mất quyền khi access token đang giữ hết hạn (15 phút)."""
    family = decode_token(credentials.credentials).get("fam")
    if not family:
        raise ConflictError("Đăng nhập lại rồi thử lần nữa")
    await token_store.keep_only(redis, user_id=str(user.id), family=str(family))
    log_event(logger, "logout_others", user_id=str(user.id))
