import logging
import unicodedata
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError, ConflictError
from app.core.logging import log_event
from app.domains.contracts import content
from app.domains.contracts.models import DriverContractSignature
from app.domains.users.models import User

logger = logging.getLogger("goan.contracts")


def fold_name(name: str) -> str:
    """So họ tên không phân biệt hoa/thường, dấu tiếng Việt và khoảng trắng thừa."""
    n = unicodedata.normalize("NFD", name.replace("đ", "d").replace("Đ", "D"))
    n = "".join(c for c in n if unicodedata.category(c) != "Mn")
    return " ".join(n.lower().split())


async def get_signature(
    db: AsyncSession, driver_id: uuid.UUID, version: str | None = None
) -> DriverContractSignature | None:
    stmt = select(DriverContractSignature).where(
        DriverContractSignature.driver_id == driver_id,
        DriverContractSignature.version == (version or content.current_version()),
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def has_signed_current(db: AsyncSession, driver_id: uuid.UUID) -> bool:
    return await get_signature(db, driver_id) is not None


async def sign(
    db: AsyncSession,
    driver: User,
    *,
    version: str,
    signer_name: str,
    agree: bool,
    ip_address: str | None,
    user_agent: str | None,
) -> DriverContractSignature:
    if not agree:
        raise AppError("Cần đánh dấu đồng ý với các điều khoản trước khi ký")
    if version != content.current_version():
        raise ConflictError("Hợp đồng đã có phiên bản mới, tải lại để đọc bản mới nhất")
    if fold_name(signer_name) != fold_name(driver.full_name):
        raise AppError(f"Họ tên ký phải trùng họ tên trong hồ sơ: {driver.full_name}")

    existing = await get_signature(db, driver.id, version)
    if existing is not None:  # ký lại cùng bản: trả về chữ ký cũ, không tạo dòng thứ hai
        return existing

    sig = DriverContractSignature(
        driver_id=driver.id,
        version=version,
        content_sha256=content.content_sha256(),
        signer_name=signer_name.strip(),
        ip_address=(ip_address or "")[:64] or None,
        user_agent=(user_agent or "")[:255] or None,
        signed_at=datetime.now(timezone.utc),
    )
    db.add(sig)
    await db.commit()
    await db.refresh(sig)
    log_event(logger, "driver_contract_signed", driver_id=str(driver.id), version=version)
    return sig
