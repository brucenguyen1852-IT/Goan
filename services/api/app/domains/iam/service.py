from __future__ import annotations

import hashlib
import json
import logging
import secrets
import uuid
from collections.abc import Iterable
from datetime import datetime, timedelta, timezone
from typing import Any

import pyotp
from redis.asyncio import Redis
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    UnauthorizedError,
    UnavailableError,
)
from app.core.logging import log_event
from app.core.security import decode_token, hash_password, verify_password
from app.domains.auth import tokens as token_store
from app.domains.iam.constants import BOSS, LEGACY_ROLES, PERMISSIONS, ROLES, WILDCARD
from app.domains.iam.models import (
    Permission,
    Role,
    RolePermission,
    StaffRole,
    StaffUser,
    TrustedDevice,
)
from app.redis_client import STAFF_HANDOFF_KEY

logger = logging.getLogger("goan.iam")

_SAI_THONG_TIN = "Email, mật khẩu hoặc mã xác thực không đúng"


async def sync_catalog(db: AsyncSession) -> dict[str, int]:
    perms = {p.code: p for p in (await db.execute(select(Permission))).scalars().all()}
    wanted = {**PERMISSIONS, WILDCARD: "Toàn quyền (chỉ Boss)"}
    added = 0
    for code, description in wanted.items():
        if code not in perms:
            perms[code] = Permission(code=code, description=description)
            db.add(perms[code])
            added += 1
        perms[code].description = description
    await db.flush()

    roles = {r.code: r for r in (await db.execute(select(Role))).scalars().all()}
    added_roles = 0
    for code, (name, perm_codes) in ROLES.items():
        role = roles.get(code)
        if role is None:
            role = roles[code] = Role(code=code, name=name, is_system=True)
            db.add(role)
            await db.flush()
            added_roles += 1
        role.name = name
        await db.execute(delete(RolePermission).where(RolePermission.role_id == role.id))
        db.add_all(RolePermission(role_id=role.id, permission_id=perms[c].id) for c in perm_codes)

    retired = [r for code, r in roles.items() if code not in ROLES]
    for old in retired:
        links = await db.scalars(select(StaffRole).where(StaffRole.role_id == old.id))
        for link in links.all():
            heir = LEGACY_ROLES.get(old.code)
            if heir and not await db.scalar(
                select(StaffRole.id).where(
                    StaffRole.staff_user_id == link.staff_user_id,
                    StaffRole.role_id == roles[heir].id,
                )
            ):
                db.add(StaffRole(staff_user_id=link.staff_user_id, role_id=roles[heir].id))
                await db.flush()
    gone = [r.id for r in retired]
    stale = [p.id for code, p in perms.items() if code not in wanted]
    await db.execute(delete(StaffRole).where(StaffRole.role_id.in_(gone)))
    await db.execute(
        delete(RolePermission).where(
            or_(RolePermission.role_id.in_(gone), RolePermission.permission_id.in_(stale))
        )
    )
    await db.execute(delete(Role).where(Role.id.in_(gone)))
    await db.execute(delete(Permission).where(Permission.id.in_(stale)))
    await db.commit()
    return {"permissions": added, "roles": added_roles, "retired_roles": len(gone)}


async def names(db: AsyncSession, ids: Iterable[uuid.UUID | None]) -> dict[uuid.UUID, str]:
    wanted = {i for i in ids if i is not None}
    if not wanted:
        return {}
    rows = await db.execute(
        select(StaffUser.id, StaffUser.full_name).where(StaffUser.id.in_(wanted))
    )
    return {row.id: row.full_name for row in rows}


def permissions_of(staff: StaffUser) -> set[str]:
    return {perm.code for role in staff.roles for perm in role.permissions}


def has_permission(staff: StaffUser, required: str) -> bool:
    codes = permissions_of(staff)
    return WILDCARD in codes or required in codes


def assert_permission(staff: StaffUser, required: str) -> None:
    if not has_permission(staff, required):
        raise PermissionDeniedError(
            f"Thiếu quyền '{required}'",
            details={"required_permission": required, "email": staff.email},
        )


async def list_permissions(db: AsyncSession) -> list[Permission]:
    """Danh mục quyền để Console dựng ma trận tích chọn."""
    rows = (await db.execute(select(Permission).order_by(Permission.code))).scalars().all()
    return [p for p in rows if p.code != WILDCARD]


async def get_by_email(db: AsyncSession, email: str) -> StaffUser | None:
    stmt = select(StaffUser).where(StaffUser.email == email.strip().lower())
    return (await db.execute(stmt)).scalar_one_or_none()


async def get_by_id(db: AsyncSession, staff_id: uuid.UUID) -> StaffUser:
    staff = await db.get(StaffUser, staff_id)
    if staff is None:
        raise NotFoundError("Không tìm thấy nhân sự")
    return staff


async def create_staff(
    db: AsyncSession,
    *,
    email: str,
    full_name: str,
    password: str,
    role_codes: list[str],
) -> tuple[StaffUser, str]:
    email = email.strip().lower()
    if await get_by_email(db, email) is not None:
        raise ConflictError("Email này đã có tài khoản")

    secret = pyotp.random_base32()
    staff = StaffUser(
        email=email,
        full_name=full_name.strip(),
        password_hash=hash_password(password),
        totp_secret=secret,
    )
    db.add(staff)
    await db.flush()
    await _replace_roles(db, staff, role_codes)
    await db.commit()
    await db.refresh(staff)

    log_event(logger, "staff_created", staff_id=str(staff.id), roles=role_codes)
    uri = pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name=settings.APP_NAME)
    return staff, uri


async def _replace_roles(db: AsyncSession, staff: StaffUser, role_codes: list[str]) -> None:
    roles = (
        (await db.execute(select(Role).where(Role.code.in_(role_codes)))).scalars().all()
        if role_codes
        else []
    )
    found = {r.code for r in roles}
    missing = [code for code in role_codes if code not in found]
    if missing:
        raise NotFoundError("Vai trò không tồn tại", details={"roles": missing})

    for link in (
        (await db.execute(select(StaffRole).where(StaffRole.staff_user_id == staff.id)))
        .scalars()
        .all()
    ):
        await db.delete(link)
    await db.flush()
    for role in roles:
        db.add(StaffRole(staff_user_id=staff.id, role_id=role.id))
    await db.flush()


async def _keep_one_boss(db: AsyncSession, leaving: StaffUser) -> None:
    await db.execute(select(Role.id).where(Role.code == BOSS).with_for_update())
    await db.refresh(leaving)
    if not leaving.is_active or BOSS not in {r.code for r in leaving.roles}:
        return
    others = await db.scalar(
        select(func.count(func.distinct(StaffUser.id)))
        .join(StaffRole, StaffRole.staff_user_id == StaffUser.id)
        .join(Role, Role.id == StaffRole.role_id)
        .where(Role.code == BOSS, StaffUser.is_active.is_(True), StaffUser.id != leaving.id)
    )
    if not others:
        raise ConflictError("Đây là Boss duy nhất. Thêm một Boss khác trước đã")


async def set_roles(db: AsyncSession, staff: StaffUser, role_codes: list[str]) -> StaffUser:
    if BOSS not in role_codes:
        await _keep_one_boss(db, staff)
    await _replace_roles(db, staff, role_codes)
    await db.commit()
    await db.refresh(staff)
    log_event(logger, "staff_roles_changed", staff_id=str(staff.id), roles=role_codes)
    return staff


async def deactivate(db: AsyncSession, staff: StaffUser, reason: str) -> StaffUser:
    await _keep_one_boss(db, staff)
    staff.is_active = False
    staff.deactivated_at = datetime.now(timezone.utc)
    staff.deactivated_reason = reason
    await db.commit()
    await db.refresh(staff)
    log_event(logger, "staff_deactivated", staff_id=str(staff.id), reason=reason)
    return staff


async def reactivate(db: AsyncSession, staff: StaffUser) -> StaffUser:
    staff.is_active = True
    staff.deactivated_at = None
    staff.deactivated_reason = None
    staff.failed_attempts = 0
    staff.locked_until = None
    await db.commit()
    await db.refresh(staff)
    log_event(logger, "staff_reactivated", staff_id=str(staff.id))
    return staff


async def unlock(db: AsyncSession, staff: StaffUser) -> StaffUser:
    staff.failed_attempts = 0
    staff.locked_until = None
    await db.commit()
    await db.refresh(staff)
    log_event(logger, "staff_unlocked", staff_id=str(staff.id))
    return staff


def is_locked(staff: StaffUser, *, now: datetime | None = None) -> bool:
    if staff.locked_until is None:
        return False
    moment = now or datetime.now(timezone.utc)
    locked_until = staff.locked_until
    if locked_until.tzinfo is None:
        locked_until = locked_until.replace(tzinfo=timezone.utc)
    return locked_until > moment


async def _register_failure(db: AsyncSession, staff: StaffUser) -> None:
    if staff.locked_until is not None and not is_locked(staff):
        staff.failed_attempts = 0
        staff.locked_until = None
    staff.failed_attempts += 1
    if staff.failed_attempts >= settings.STAFF_MAX_FAILED_ATTEMPTS:
        staff.locked_until = datetime.now(timezone.utc) + timedelta(
            minutes=settings.STAFF_LOCKOUT_MINUTES
        )
        log_event(
            logger,
            "staff_locked_out",
            staff_id=str(staff.id),
            failed_attempts=staff.failed_attempts,
        )
    await db.commit()


async def authenticate(
    db: AsyncSession,
    *,
    email: str,
    password: str,
    totp_code: str = "",
    device_token: str = "",
) -> StaffUser:
    staff = await get_by_email(db, email)
    if staff is None:
        hash_password(password)
        raise UnauthorizedError(_SAI_THONG_TIN)

    if not staff.is_active:
        raise PermissionDeniedError("Tài khoản đã bị vô hiệu hoá")
    mat_khau_dung = verify_password(password, staff.password_hash)
    thiet_bi = (
        await find_trusted_device(db, staff, device_token)
        if device_token and (mat_khau_dung or is_locked(staff))
        else None
    )
    if thiet_bi is not None and not mat_khau_dung:
        thiet_bi.revoked_at = datetime.now(timezone.utc)
        await db.commit()
        thiet_bi = None
    if is_locked(staff) and thiet_bi is None:
        raise PermissionDeniedError(
            "Tài khoản đang bị khoá tạm thời do nhập sai nhiều lần",
            details={
                "locked_until": staff.locked_until.isoformat() if staff.locked_until else None
            },
        )
    if not staff.totp_secret:
        raise PermissionDeniedError("Tài khoản chưa thiết lập xác thực hai lớp")

    if thiet_bi is None:
        hai_lop_dung = bool(totp_code) and pyotp.TOTP(staff.totp_secret).verify(
            totp_code, valid_window=1
        )
    else:
        hai_lop_dung = True
        thiet_bi.last_used_at = datetime.now(timezone.utc)

    if not mat_khau_dung or not hai_lop_dung:
        await _register_failure(db, staff)
        raise UnauthorizedError(_SAI_THONG_TIN)

    staff.failed_attempts = 0
    staff.locked_until = None
    staff.last_login_at = datetime.now(timezone.utc)
    if staff.totp_confirmed_at is None:
        staff.totp_confirmed_at = staff.last_login_at
    await db.commit()
    await db.refresh(staff)
    log_event(logger, "staff_login", staff_id=str(staff.id))
    return staff


async def reset_access(db: AsyncSession, staff: StaffUser, password: str) -> str:
    secret = pyotp.random_base32()
    staff.password_hash = hash_password(password)
    staff.totp_secret = secret
    staff.totp_confirmed_at = None
    staff.failed_attempts = 0
    staff.locked_until = None
    await db.commit()
    await revoke_devices(db, staff)
    await db.refresh(staff)
    log_event(logger, "staff_access_reset", staff_id=str(staff.id))
    return pyotp.TOTP(secret).provisioning_uri(name=staff.email, issuer_name=settings.APP_NAME)


async def change_password(db: AsyncSession, staff: StaffUser, new_password: str) -> None:
    staff.password_hash = hash_password(new_password)
    await db.commit()
    log_event(logger, "staff_password_changed", staff_id=str(staff.id))


def session_stamp(staff: StaffUser) -> str:
    return hashlib.sha256(f"{staff.password_hash}{staff.totp_secret}".encode()).hexdigest()[:16]


def assert_session(payload: dict[str, Any], staff: StaffUser) -> None:
    if payload.get("stamp") != session_stamp(staff):
        raise UnauthorizedError("Phiên đăng nhập đã bị thu hồi, đăng nhập lại")


_CHUYEN_PHIEN_HONG = "Không chuyển phiên được, đăng nhập lại"


def console_hosts() -> list[str]:
    return [h.strip().lower() for h in settings.CONSOLE_HOSTS.split(",") if h.strip()]


def _handoff_key(code: str) -> str:
    return STAFF_HANDOFF_KEY.format(digest=hashlib.sha256(code.encode()).hexdigest())


async def create_handoff(redis: Redis, staff: StaffUser, *, refresh_token: str, host: str) -> str:
    host = host.strip().lower()
    if host not in console_hosts():
        raise PermissionDeniedError("Địa chỉ này không thuộc Console GoAn")
    held = decode_token(refresh_token, expected_type="refresh")
    family = held.get("fam") or ""
    if held["sub"] != str(staff.id) or not family:
        raise UnauthorizedError(_CHUYEN_PHIEN_HONG)
    assert_session(held, staff)
    code = secrets.token_urlsafe(32)
    value = json.dumps([str(staff.id), session_stamp(staff), family, host])
    try:
        stale = await token_store.is_used(redis, held["jti"])
        if stale or await token_store.is_family_revoked(redis, family):
            raise UnauthorizedError(_CHUYEN_PHIEN_HONG)
        await redis.set(_handoff_key(code), value, ex=settings.STAFF_HANDOFF_SECONDS)
    except UnauthorizedError:
        raise
    except Exception as exc:
        raise UnavailableError("Chưa chuyển phòng được, bạn thử lại sau ít phút") from exc
    return code


async def redeem_handoff(
    db: AsyncSession, redis: Redis, *, code: str, host: str
) -> tuple[StaffUser, str]:
    try:
        raw = await redis.getdel(_handoff_key(code))
    except Exception as exc:
        raise UnauthorizedError(_CHUYEN_PHIEN_HONG) from exc
    if raw is None:
        raise UnauthorizedError(_CHUYEN_PHIEN_HONG)
    staff_id, stamp, family, bound = json.loads(raw)
    staff = await db.get(StaffUser, uuid.UUID(staff_id))
    if (
        host != bound
        or staff is None
        or not staff.is_active
        or session_stamp(staff) != stamp
        or await token_store.is_family_revoked(redis, family)
    ):
        raise UnauthorizedError(_CHUYEN_PHIEN_HONG)
    log_event(logger, "staff_handoff", staff_id=str(staff.id), host=host)
    return staff, family


def _hash_device_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def remember_device(db: AsyncSession, staff: StaffUser, *, label: str | None = None) -> str:
    token = secrets.token_urlsafe(32)
    device = TrustedDevice(
        staff_user_id=staff.id,
        token_hash=_hash_device_token(token),
        device_label=(label or "")[:200] or None,
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.STAFF_TRUSTED_DEVICE_DAYS),
    )
    db.add(device)
    await db.commit()
    log_event(logger, "staff_device_remembered", staff_id=str(staff.id))
    return token


async def find_trusted_device(
    db: AsyncSession, staff: StaffUser, token: str
) -> TrustedDevice | None:
    stmt = select(TrustedDevice).where(
        TrustedDevice.token_hash == _hash_device_token(token),
        TrustedDevice.staff_user_id == staff.id,
    )
    device = (await db.execute(stmt)).scalar_one_or_none()
    if device is None or device.revoked_at is not None:
        return None
    expires = device.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires <= datetime.now(timezone.utc):
        return None
    return device


async def list_devices(db: AsyncSession, staff: StaffUser) -> list[TrustedDevice]:
    stmt = (
        select(TrustedDevice)
        .where(TrustedDevice.staff_user_id == staff.id, TrustedDevice.revoked_at.is_(None))
        .order_by(TrustedDevice.created_at.desc())
    )
    return list((await db.execute(stmt)).scalars().all())


async def revoke_devices(db: AsyncSession, staff: StaffUser) -> int:
    now = datetime.now(timezone.utc)
    count = 0
    for device in await list_devices(db, staff):
        device.revoked_at = now
        count += 1
    if count:
        await db.commit()
        log_event(logger, "staff_devices_revoked", staff_id=str(staff.id), count=count)
    return count
