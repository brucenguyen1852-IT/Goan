from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_driver
from app.domains.contracts import content, service
from app.domains.contracts.schemas import ContractOut, ContractSection, ContractSignRequest
from app.domains.users.models import User

router = APIRouter(prefix="/contracts", tags=["contracts"])


async def _out(db: AsyncSession, driver: User) -> ContractOut:
    sig = await service.get_signature(db, driver.id)
    return ContractOut(
        version=content.current_version(),
        title=content.TITLE,
        sections=[ContractSection(heading=h, body=b) for h, b in content.SECTIONS],
        content_sha256=content.content_sha256(),
        signed=sig is not None,
        signed_at=sig.signed_at if sig else None,
        signer_name=sig.signer_name if sig else None,
    )


@router.get("/current", response_model=ContractOut)
async def current_contract(
    driver: User = Depends(get_current_driver), db: AsyncSession = Depends(get_db)
) -> ContractOut:
    """Hợp đồng hợp tác phiên bản hiện hành và trạng thái ký của tài xế."""
    return await _out(db, driver)


@router.post("/current/sign", response_model=ContractOut)
async def sign_contract(
    payload: ContractSignRequest,
    request: Request,
    driver: User = Depends(get_current_driver),
    db: AsyncSession = Depends(get_db),
) -> ContractOut:
    """Ký điện tử: họ tên phải trùng hồ sơ; lưu phiên bản, mã băm nội dung, thời điểm, IP, thiết bị."""
    await service.sign(
        db,
        driver,
        version=payload.version,
        signer_name=payload.signer_name,
        agree=payload.agree,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    return await _out(db, driver)
