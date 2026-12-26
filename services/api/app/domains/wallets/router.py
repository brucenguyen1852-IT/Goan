from fastapi import APIRouter, Depends, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.database import get_db
from app.deps import get_current_rider
from app.domains.users.models import User
from app.domains.wallets import service
from app.integrations import zalopay

router = APIRouter(prefix="/payment-methods", tags=["payment-methods"])
public_router = APIRouter(prefix="/public/zalopay", tags=["public"])


class ZaloPayOut(BaseModel):
    available: bool  # máy chủ đã có khoá thương nhân
    status: str  # none | pending | linked
    masked_phone: str | None = None


class PaymentMethodsOut(BaseModel):
    zalopay: ZaloPayOut


class LinkOut(BaseModel):
    deep_link: str


class CallbackIn(BaseModel):
    data: str
    mac: str
    type: int | None = None


@router.get("", response_model=PaymentMethodsOut)
async def my_payment_methods(
    rider: User = Depends(get_current_rider), db: AsyncSession = Depends(get_db)
) -> PaymentMethodsOut:
    link = await service.current_link(db, rider.id)
    return PaymentMethodsOut(
        zalopay=ZaloPayOut(
            available=zalopay.configured(),
            status=link.status if link else "none",
            masked_phone=link.masked_phone if link and link.status == "linked" else None,
        )
    )


@router.post("/zalopay", response_model=LinkOut)
async def link_zalopay(
    rider: User = Depends(get_current_rider), db: AsyncSession = Depends(get_db)
) -> LinkOut:
    """Trả về đường dẫn mở app ZaloPay. Khách xác nhận bên đó xong mới tính là đã liên kết."""
    return LinkOut(deep_link=await service.start_link(db, rider))


@router.delete("/zalopay", status_code=status.HTTP_204_NO_CONTENT)
async def unlink_zalopay(
    rider: User = Depends(get_current_rider), db: AsyncSession = Depends(get_db)
) -> None:
    await service.unlink(db, rider)


@public_router.post("/callback")
async def zalopay_callback(payload: CallbackIn, db: AsyncSession = Depends(get_db)) -> dict:
    """ZaloPay báo kết quả liên kết. `return_code` 0 để họ gửi lại, 1 là đã nhận."""
    try:
        await service.handle_callback(db, payload.data, payload.mac)
    except AppError as exc:
        if exc.status_code == 403:
            return {"return_code": -1, "return_message": "mac not equal"}
        return {"return_code": 0, "return_message": "retry"}
    return {"return_code": 1, "return_message": "success"}
