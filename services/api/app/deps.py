import uuid
from collections.abc import Awaitable, Callable

from fastapi import Depends
from fastapi.requests import HTTPConnection
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import UserRole, UserStatus
from app.core.exceptions import NotFoundError, PermissionDeniedError, UnauthorizedError
from app.core.security import decode_token
from app.database import get_db
from app.domains.auth import tokens as token_store
from app.domains.iam.models import StaffUser
from app.domains.users.models import DriverProfile, User
from app.redis_client import get_redis as _get_redis

bearer_scheme = HTTPBearer(
    auto_error=False, description="Dán access_token từ /api/v1/auth/verify-otp"
)


async def reject_nul_path(connection: HTTPConnection) -> None:
    if "\x00" in connection.scope["path"]:
        raise NotFoundError("Không tìm thấy trang này")


async def get_redis() -> Redis:
    return _get_redis()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise UnauthorizedError("Thiếu access token")
    payload = decode_token(credentials.credentials)
    user = await db.get(User, uuid.UUID(payload["sub"]))
    if user is None:
        raise UnauthorizedError("Người dùng không tồn tại")
    if user.status is UserStatus.BANNED:
        raise PermissionDeniedError("Tài khoản đã bị khoá")
    return user


async def get_login(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> str | None:
    return decode_token(credentials.credentials).get("fam") if credentials else None


async def get_current_rider(user: User = Depends(get_current_user)) -> User:
    if user.role is not UserRole.RIDER:
        raise PermissionDeniedError("Chỉ khách hàng mới được thao tác")
    return user


async def get_current_driver(user: User = Depends(get_current_user)) -> User:
    if user.role is not UserRole.DRIVER:
        raise PermissionDeniedError("Chỉ tài xế mới được thao tác")
    return user


async def get_current_admin(user: User = Depends(get_current_user)) -> User:
    if user.role is not UserRole.ADMIN:
        raise PermissionDeniedError("Chỉ admin mới được thao tác")
    return user


async def get_driver_profile(
    user: User = Depends(get_current_driver), db: AsyncSession = Depends(get_db)
) -> DriverProfile:
    stmt = select(DriverProfile).where(DriverProfile.user_id == user.id)
    profile = (await db.execute(stmt)).scalar_one_or_none()
    if profile is None:
        raise PermissionDeniedError("Tài xế chưa có hồ sơ")
    return profile


STAFF_ROLE = "staff"


async def get_current_staff(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> StaffUser:
    if credentials is None or not credentials.credentials:
        raise UnauthorizedError("Thiếu access token")
    payload = decode_token(credentials.credentials)
    if payload.get("role") != STAFF_ROLE:
        raise PermissionDeniedError("Token này không dùng được cho Console")
    staff = await db.get(StaffUser, uuid.UUID(payload["sub"]))
    if staff is None:
        raise UnauthorizedError("Tài khoản nội bộ không tồn tại")
    if not staff.is_active:
        raise PermissionDeniedError("Tài khoản đã bị vô hiệu hoá")
    from app.domains.iam import service as iam_service

    iam_service.assert_session(payload, staff)
    if await token_store.is_family_revoked(_get_redis(), payload.get("fam", "")):
        raise UnauthorizedError("Phiên đăng nhập đã bị thu hồi, đăng nhập lại")
    return staff


def require_permission(permission: str) -> Callable[..., Awaitable[StaffUser]]:

    async def _check(staff: StaffUser = Depends(get_current_staff)) -> StaffUser:
        from app.domains.iam import service as iam_service

        iam_service.assert_permission(staff, permission)
        return staff

    return _check
