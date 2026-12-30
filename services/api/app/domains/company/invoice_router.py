import re
import uuid

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import require_permission
from app.domains.company import invoices
from app.domains.company.invoices import (
    CommissionIn,
    CommissionOut,
    InvoiceEdit,
    InvoiceFix,
    InvoiceIn,
    InvoiceList,
    InvoiceOut,
    InvoiceSend,
    InvoiceSettle,
    InvoiceStatus,
    State,
)
from app.domains.company.router import LEDGER_READ, LEDGER_WRITE
from app.domains.company.schemas import NO_NUL, PERIOD
from app.domains.iam.models import StaffUser

router = APIRouter(prefix="/ops/company/invoices", tags=["ops-company"])

Read = Depends(require_permission(LEDGER_READ))
Write = Depends(require_permission(LEDGER_WRITE))
Settle = Depends(require_permission("company:invoice:settle"))
Db = Depends(get_db)


@router.get("/status", response_model=InvoiceStatus)
async def invoice_status(db: AsyncSession = Db, _: StaffUser = Read) -> InvoiceStatus:
    """Đã gửi hoá đơn điện tử được chưa, còn thiếu gì."""
    return await invoices.status(db)


@router.get("", response_model=InvoiceList)
async def list_invoices(
    state: State | None = None,
    period: str | None = Query(default=None, pattern=PERIOD),
    q: str = Query(
        default="",
        max_length=100,
        pattern=NO_NUL,
        description="Tên, mã số thuế, số hoá đơn, không cần dấu; hoặc đúng tổng tiền",
    ),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Db,
    _: StaffUser = Read,
) -> InvoiceList:
    """Mới nhất trước. Tháng tính theo ngày xuất, chưa xuất thì theo ngày soạn. Đang gửi quá 3 phút hiện là chưa rõ.
    Lọc `draft` gồm cả bản bị từ chối, `issued` gồm mọi bản đã xuất kể cả đã điều chỉnh, thay thế."""
    return await invoices.find(db, state, period, q, limit, offset)


@router.post("", response_model=InvoiceOut, status_code=status.HTTP_201_CREATED)
async def add_invoice(
    body: InvoiceIn, db: AsyncSession = Db, staff: StaffUser = Write
) -> InvoiceOut:
    """Soạn hoá đơn nháp, chưa gửi đi đâu. Tiền do máy chủ tính."""
    return await invoices.one(db, await invoices.add(db, staff, body))


@router.post("/from-commission", response_model=CommissionOut)
async def invoices_from_commission(
    body: CommissionIn, db: AsyncSession = Db, staff: StaffUser = Write
) -> CommissionOut:
    """Soạn nháp hoá đơn phí nền tảng, mỗi tài xế một bản cho một tháng đã hết. Bấm lại không tạo trùng."""
    return await invoices.from_commission(db, staff, body.period)


@router.put("/{invoice_id}", response_model=InvoiceOut)
async def edit_invoice(
    invoice_id: uuid.UUID, body: InvoiceEdit, db: AsyncSession = Db, _: StaffUser = Write
) -> InvoiceOut:
    """Sửa bản nháp hoặc bản S-Invoice từ chối rõ ràng. `seen` khác `version` đang lưu thì báo 409."""
    await invoices.edit(db, invoice_id, body)
    return await invoices.one(db, invoice_id)


@router.delete("/{invoice_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_invoice(
    invoice_id: uuid.UUID, db: AsyncSession = Db, _: StaffUser = Write
) -> None:
    """Xoá bản chưa xuất. Bản tra không ra thì hỏi lại S-Invoice ngay lúc xoá, có rồi thì báo 409."""
    await invoices.remove(db, invoice_id)


@router.post("/{invoice_id}/fix", response_model=InvoiceOut, status_code=status.HTTP_201_CREATED)
async def fix_invoice(
    invoice_id: uuid.UUID, body: InvoiceFix, db: AsyncSession = Db, staff: StaffUser = Write
) -> InvoiceOut:
    """Soạn bản điều chỉnh hoặc thay thế cho hoá đơn đã xuất."""
    return await invoices.one(db, await invoices.fix(db, staff, invoice_id, body))


@router.post("/{invoice_id}/send", response_model=InvoiceOut)
async def send_invoice(
    invoice_id: uuid.UUID, body: InvoiceSend, db: AsyncSession = Db, staff: StaffUser = Write
) -> InvoiceOut:
    """Xuất hoá đơn thật, có thể mất gần hai phút. Trả 200 cả khi S-Invoice không nhận: xem `state` và `error`."""
    await invoices.send(db, staff, invoice_id, body.seen)
    return await invoices.one(db, invoice_id)


@router.post("/{invoice_id}/check", response_model=InvoiceOut)
async def check_invoice(
    invoice_id: uuid.UUID, db: AsyncSession = Db, _: StaffUser = Write
) -> InvoiceOut:
    """Hỏi S-Invoice xem hoá đơn chưa rõ đã được lập hay chưa. Không gửi lại."""
    await invoices.check(db, invoice_id)
    return await invoices.one(db, invoice_id)


@router.post("/{invoice_id}/settle", response_model=InvoiceOut)
async def settle_invoice(
    invoice_id: uuid.UUID, body: InvoiceSettle, db: AsyncSession = Db, staff: StaffUser = Settle
) -> InvoiceOut:
    """Boss chốt tay sau khi xem trang S-Invoice: thấy hoá đơn thì ghi số, không thấy thì để trống số."""
    await invoices.settle(db, staff, invoice_id, body)
    return await invoices.one(db, invoice_id)


@router.get("/{invoice_id}/pdf", response_class=Response)
async def invoice_pdf(
    invoice_id: uuid.UUID, db: AsyncSession = Db, _: StaffUser = Read
) -> Response:
    """Bản PDF lấy thẳng từ S-Invoice."""
    number, data = await invoices.pdf(db, invoice_id)
    name = re.sub(r"[^A-Za-z0-9-]", "-", number)
    return Response(
        data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{name}.pdf"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
