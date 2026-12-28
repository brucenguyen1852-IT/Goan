import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import UserRole, UserStatus
from app.domains.users.models import DriverProfile, User


async def get_user_by_phone(db: AsyncSession, phone: str, role: UserRole) -> User | None:
    stmt = select(User).where(User.phone == phone, User.role == role)
    return (await db.execute(stmt)).scalar_one_or_none()


def _twin_role(role: UserRole) -> UserRole:
    return UserRole.RIDER if role is UserRole.DRIVER else UserRole.DRIVER


async def get_twin(
    db: AsyncSession, role: UserRole, *, phone: str | None = None, login_email: str | None = None
) -> User | None:
    match = User.phone == phone if phone else User.login_email == login_email
    stmt = select(User).where(
        match, User.role == _twin_role(role), User.status != UserStatus.BANNED
    )
    user = (await db.execute(stmt)).scalar_one_or_none()
    return None if user is None or (phone and not user.phone_verified) else user


async def get_user(db: AsyncSession, user_id: uuid.UUID) -> User | None:
    return await db.get(User, user_id)


async def get_driver_profile_by_user(db: AsyncSession, user_id: uuid.UUID) -> DriverProfile | None:
    stmt = select(DriverProfile).where(DriverProfile.user_id == user_id)
    return (await db.execute(stmt)).scalar_one_or_none()


async def lock_driver_profile(db: AsyncSession, user_id: uuid.UUID) -> DriverProfile | None:
    stmt = (
        select(DriverProfile)
        .where(DriverProfile.user_id == user_id)
        .with_for_update(of=DriverProfile)
        .execution_options(populate_existing=True)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def get_driver_profiles_by_user_ids(
    db: AsyncSession, user_ids: list[uuid.UUID]
) -> list[DriverProfile]:
    if not user_ids:
        return []
    stmt = select(DriverProfile).where(DriverProfile.user_id.in_(user_ids))
    return list((await db.execute(stmt)).scalars().all())
