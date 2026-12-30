import uuid
from datetime import date

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_staff, require_permission
from app.domains.company import attendance, ledger, payroll
from app.domains.company.models import Payslip
from app.domains.company.router import STAFF_READ, STAFF_WRITE
from app.domains.company.schemas import (
    PERIOD,
    AttendanceOut,
    MarksIn,
    MarksSaved,
    MyWork,
    PayRequest,
    PayrollBuilt,
    PayrollOut,
    PayslipIn,
    PayslipOut,
    PayslipPreview,
)
from app.domains.company.service import SEE_SALARY, SET_SALARY
from app.domains.iam.models import StaffUser

router = APIRouter(prefix="/ops/company", tags=["ops-company"])


@router.get("/attendance", response_model=AttendanceOut)
async def read_attendance(
    start: date,
    end: date,
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(STAFF_READ)),
) -> AttendanceOut:
    """Bảng chấm công của mọi người làm việc trong khoảng ngày, tối đa 42 ngày, kèm đơn nghỉ chờ duyệt."""
    return await attendance.board(db, start, end)


@router.put("/attendance", response_model=MarksSaved)
async def save_attendance(
    body: MarksIn,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission(STAFF_WRITE)),
) -> MarksSaved:
    """Chấm hoặc xoá nhiều ô một lượt; một ô sai thì không ô nào được lưu. Tháng đã trả lương thì khoá."""
    await attendance.save_marks(db, staff, body.marks)
    return MarksSaved(saved=len(body.marks))


@router.get("/payroll", response_model=PayrollOut)
async def read_payroll(
    period: str = Query(pattern=PERIOD),
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(SEE_SALARY)),
) -> PayrollOut:
    """Bảng lương một tháng: công, phiếu của từng người, phiếu nào đã cũ và ai còn vướng gì."""
    return await payroll.payroll(db, period)


@router.post("/payroll/{period}/build", response_model=PayrollBuilt)
async def build_payroll(
    period: str = Path(pattern=PERIOD),
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(SET_SALARY)),
) -> PayrollBuilt:
    """Lập phiếu cho người chưa có và tính lại phiếu chưa trả. Số gõ tay, phụ cấp, khoản trừ giữ nguyên."""
    return await payroll.build(db, period)


@router.get("/payslips", response_model=list[PayslipOut])
async def list_payslips(
    period: str = Query(pattern=PERIOD),
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(SEE_SALARY)),
) -> list[PayslipOut]:
    rows = list(await db.scalars(select(Payslip).where(Payslip.period == period)))
    return await payroll.payslips_out(db, rows)


@router.post("/payslips/preview", response_model=PayslipPreview)
async def preview_payslip(
    body: PayslipIn,
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(SET_SALARY)),
) -> PayslipPreview:
    """Tính thử một phiếu lương, không lưu."""
    return await payroll.preview_payslip(db, body)


@router.put("/payslips", response_model=PayslipOut)
async def save_payslip(
    body: PayslipIn,
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(SET_SALARY)),
) -> PayslipOut:
    """Lập hoặc sửa phiếu lương chưa trả. Số bỏ trống thì máy tính, số gõ vào thì giữ đúng số đó."""
    return (await payroll.payslips_out(db, [await payroll.save_payslip(db, body)]))[0]


@router.post("/payslips/{payslip_id}/pay", response_model=PayslipOut)
async def pay_payslip(
    payslip_id: uuid.UUID,
    body: PayRequest,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission(ledger.PAY)),
) -> PayslipOut:
    """Ghi nhận đã chuyển lương. Hệ thống không tự chuyển tiền, chỉ ghi một khoản chi vào sổ."""
    row = await payroll.pay_payslip(db, staff, payslip_id, body.paid_on, body.net, body.fund_id)
    return (await payroll.payslips_out(db, [row]))[0]


@router.delete("/payslips/{payslip_id}", status_code=204, response_model=None)
async def delete_payslip(
    payslip_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(SET_SALARY)),
) -> None:
    await payroll.delete_payslip(db, payslip_id)


@router.get("/me", response_model=MyWork)
async def my_work(
    period: str = Query(pattern=PERIOD),
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(get_current_staff),
) -> MyWork:
    """Công, phép và phiếu lương đã trả của chính người đang đăng nhập."""
    return await payroll.mine(db, staff, period)
