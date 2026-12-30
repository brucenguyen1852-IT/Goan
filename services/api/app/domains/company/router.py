import uuid
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.core.timeutil import ensure_utc
from app.database import get_db
from app.deps import get_current_staff, require_permission
from app.domains.company import board, files, ledger, service
from app.domains.company.constants import CATEGORIES, INCOME
from app.domains.company.marketing.report import PlaceResult, top_places
from app.domains.company.models import (
    CompanyDocument,
    CompanyEntry,
    CompanyFund,
    CompanyLead,
    CompanyTask,
    Employee,
    Payslip,
)
from app.domains.company.schemas import (
    PERIOD,
    AccountOut,
    CompanyProfile,
    CompanyReport,
    DocumentIn,
    DocumentOut,
    EmployeeIn,
    EmployeeOut,
    EntryIn,
    EntryOut,
    InboxItem,
    LeadEdit,
    LeadIn,
    LeadOut,
    MonthTotal,
    NightTotal,
    PayRequest,
    PayslipIn,
    PayslipOut,
    TaskBoard,
    TaskIn,
    TaskOut,
    TodayItem,
    VoidRequest,
)
from app.domains.iam import service as iam_service
from app.domains.iam.models import StaffUser

router = APIRouter(prefix="/ops/company", tags=["ops-company"])

LEDGER_READ = "company:ledger:read"
LEDGER_WRITE = "company:ledger:write"
STAFF_READ = "company:staff:read"
STAFF_WRITE = "company:staff:write"
PAYROLL_WRITE = "company:payroll:write"
DOCUMENT_READ = "company:document:read"
DOCUMENT_WRITE = "company:document:write"
LEAD_WRITE = "company:lead:write"


@router.get("/report", response_model=CompanyReport)
async def company_report(
    period: str = Query(pattern=PERIOD),
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(LEDGER_READ)),
) -> CompanyReport:
    """Lãi lỗ một tháng: tiền từ chuyến do hệ thống tự cộng, phần còn lại lấy từ sổ thu chi."""
    return await service.report(db, period)


@router.get("/trend", response_model=list[MonthTotal])
async def company_trend(
    months: int = Query(default=6, ge=2, le=12),
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(LEDGER_READ)),
) -> list[MonthTotal]:
    """Thu, chi, lãi lỗ từng tháng gần đây, tính như báo cáo tháng."""
    return await service.trend(db, months)


@router.get("/profile", response_model=CompanyProfile)
async def company_profile(_: StaffUser = Depends(get_current_staff)) -> CompanyProfile:
    return service.company_profile()


@router.get("/today", response_model=list[TodayItem])
async def company_today(
    db: AsyncSession = Depends(get_db), staff: StaffUser = Depends(get_current_staff)
) -> list[TodayItem]:
    """Việc đang chờ của người đang đăng nhập, gom từ mọi phòng ban người đó giữ."""
    return await board.waiting(db, staff)


@router.get("/inbox", response_model=list[InboxItem])
async def company_inbox(
    db: AsyncSession = Depends(get_db), staff: StaffUser = Depends(get_current_staff)
) -> list[InboxItem]:
    """Từng việc chờ người đang đăng nhập quyết, cũ nhất trước. Không có quyền thì không thấy."""
    return await board.inbox(db, staff)


@router.get("/nights", response_model=list[NightTotal])
async def company_nights(
    days: int = Query(default=14, ge=2, le=31),
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission("analytics:report:read")),
) -> list[NightTotal]:
    """Số chuyến và tiền GoAn giữ lại từng ngày, ngày bắt đầu lúc 6 giờ sáng."""
    return await board.nights(db, days)


@router.get("/places", response_model=list[PlaceResult])
async def company_places(
    period: str = Query(pattern=PERIOD),
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission("partner:partner:read")),
) -> list[PlaceResult]:
    """Mười quán, gara mang về nhiều chuyến nhất trong tháng."""
    return await top_places(db, period)


async def entries_out(
    db: AsyncSession, rows: list[CompanyEntry], warn: bool = False
) -> list[EntryOut]:
    names = await iam_service.names(db, [r.created_by for r in rows])
    out = [EntryOut.model_validate(r) for r in rows]
    counts = await files.counts(db, "entry", [r.id for r in rows])
    funds = {f.id: f for f in await db.scalars(select(CompanyFund))}
    held = await ledger.fund_balances(db) if warn else {}
    open_ones = await ledger.voidable(db, rows)
    for item in out:
        item.can_void = item.id in open_ones
        item.files = counts.get(item.id, 0)
        item.created_by_name = names.get(item.created_by) if item.created_by else None
        way, item.label = CATEGORIES[item.category]
        item.income = way == INCOME
        item.fund_name = funds[item.fund_id].name
        left = held.get(item.fund_id, Decimal(0))
        if left < 0:
            item.warning = f"{item.fund_name} đang âm {ledger.dong(-left)} trên sổ"
    return out


@router.get("/entries", response_model=list[EntryOut])
async def list_entries(
    period: str = Query(pattern=PERIOD),
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(LEDGER_READ)),
) -> list[EntryOut]:
    await ledger.sync(db)
    first, after = service.month_days(period)
    rows = list(
        await db.scalars(
            select(CompanyEntry)
            .where(CompanyEntry.occurred_on >= first, CompanyEntry.occurred_on < after)
            .order_by(CompanyEntry.occurred_on.desc(), CompanyEntry.created_at.desc())
        )
    )
    return await entries_out(db, rows)


@router.post("/entries", response_model=EntryOut, status_code=201)
async def add_entry(
    body: EntryIn,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission(LEDGER_WRITE)),
) -> EntryOut:
    """Ghi một khoản thu hoặc chi. Ghi rồi không sửa được, sai thì huỷ và ghi lại."""
    row = await ledger.record_entry(db, staff, body)
    await db.commit()
    return (await entries_out(db, [row], warn=True))[0]


@router.post("/entries/{entry_id}/void", response_model=EntryOut)
async def void_entry(
    entry_id: uuid.UUID,
    body: VoidRequest,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission(LEDGER_WRITE)),
) -> EntryOut:
    """Huỷ khoản ghi sai, vẫn giữ dòng. Tháng đã khoá thì ghi một phiếu điều chỉnh giảm vào hôm nay."""
    row = await ledger.void_entry(db, staff, entry_id, body.reason)
    return (await entries_out(db, [row]))[0]


def _employee_out(row: Employee, staff: StaffUser) -> EmployeeOut:
    out = EmployeeOut.model_validate(row)
    if not iam_service.has_permission(staff, service.SEE_SALARY):
        out.base_salary = None
    return out


@router.get("/employees", response_model=list[EmployeeOut])
async def list_employees(
    include_left: bool = False,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission(STAFF_READ)),
) -> list[EmployeeOut]:
    """Mức lương để trống nếu người xem không có quyền xem lương."""
    stmt = select(Employee).order_by(Employee.start_on, Employee.full_name)
    if not include_left:
        stmt = stmt.where((Employee.left_on.is_(None)) | (Employee.left_on >= service.today()))
    out = [_employee_out(r, staff) for r in await db.scalars(stmt)]
    if files.may_read(staff, "employee"):
        await files.fill(db, "employee", out)
    return out


@router.post("/employees", response_model=EmployeeOut, status_code=201)
async def add_employee(
    body: EmployeeIn,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission(STAFF_WRITE)),
) -> EmployeeOut:
    return _employee_out(await service.save_employee(db, staff, body), staff)


@router.put("/employees/{employee_id}", response_model=EmployeeOut)
async def edit_employee(
    employee_id: uuid.UUID,
    body: EmployeeIn,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission(STAFF_WRITE)),
) -> EmployeeOut:
    return _employee_out(await service.save_employee(db, staff, body, employee_id), staff)


@router.get("/accounts", response_model=list[AccountOut])
async def list_accounts(
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(service.SET_SALARY)),
) -> list[StaffUser]:
    """Tài khoản Console đang mở, để gắn vào hồ sơ nhân viên."""
    return list(
        await db.scalars(
            select(StaffUser).where(StaffUser.is_active.is_(True)).order_by(StaffUser.full_name)
        )
    )


async def _payslips_out(db: AsyncSession, rows: list[Payslip]) -> list[PayslipOut]:
    found = await db.execute(
        select(Payslip.id, Employee.full_name, CompanyEntry.occurred_on, CompanyEntry.voucher_no)
        .join(Employee, Employee.id == Payslip.employee_id)
        .outerjoin(CompanyEntry, CompanyEntry.id == Payslip.entry_id)
        .where(Payslip.id.in_([r.id for r in rows]))
    )
    extra = {i: rest for i, *rest in found}
    out = []
    for r in rows:
        item = PayslipOut.model_validate(r)
        item.employee_name, item.paid_on, item.voucher_no = extra[r.id]
        out.append(item)
    return sorted(out, key=lambda x: x.employee_name)


@router.get("/payslips", response_model=list[PayslipOut])
async def list_payslips(
    period: str = Query(pattern=PERIOD),
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(service.SEE_SALARY)),
) -> list[PayslipOut]:
    rows = list(await db.scalars(select(Payslip).where(Payslip.period == period)))
    return await _payslips_out(db, rows)


@router.put("/payslips", response_model=PayslipOut)
async def save_payslip(
    body: PayslipIn,
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(PAYROLL_WRITE)),
) -> PayslipOut:
    """Lập hoặc sửa phiếu lương chưa trả. Bảo hiểm và thuế do kế toán tính rồi nhập."""
    return (await _payslips_out(db, [await service.save_payslip(db, body)]))[0]


@router.post("/payslips/{payslip_id}/pay", response_model=PayslipOut)
async def pay_payslip(
    payslip_id: uuid.UUID,
    body: PayRequest,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission(ledger.PAY)),
) -> PayslipOut:
    """Ghi nhận đã chuyển lương. Hệ thống không tự chuyển tiền, chỉ ghi một khoản chi vào sổ."""
    row = await service.pay_payslip(db, staff, payslip_id, body.paid_on, body.net, body.fund_id)
    return (await _payslips_out(db, [row]))[0]


@router.delete("/payslips/{payslip_id}", status_code=204, response_model=None)
async def delete_payslip(
    payslip_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(PAYROLL_WRITE)),
) -> None:
    await service.delete_payslip(db, payslip_id)


@router.get("/documents", response_model=list[DocumentOut])
async def list_documents(
    archived: bool = False,
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(DOCUMENT_READ)),
) -> list[DocumentOut]:
    """Giấy sắp hết hạn đứng trước, giấy không có hạn đứng cuối."""
    where = CompanyDocument.archived_at
    rows = await db.scalars(
        select(CompanyDocument)
        .where(where.is_not(None) if archived else where.is_(None))
        .order_by(CompanyDocument.expires_on.is_(None), CompanyDocument.expires_on)
    )
    return await files.fill(db, "document", [DocumentOut.model_validate(r) for r in rows])


async def _save_document(
    db: AsyncSession, row: CompanyDocument, body: DocumentIn
) -> CompanyDocument:
    for key, value in body.model_dump(exclude={"archived"}).items():
        setattr(row, key, value)
    if not body.archived:
        row.archived_at = None
    elif row.archived_at is None:
        row.archived_at = datetime.now(timezone.utc)
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


@router.post("/documents", response_model=DocumentOut, status_code=201)
async def add_document(
    body: DocumentIn,
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(DOCUMENT_WRITE)),
) -> CompanyDocument:
    return await _save_document(db, CompanyDocument(), body)


@router.put("/documents/{document_id}", response_model=DocumentOut)
async def edit_document(
    document_id: uuid.UUID,
    body: DocumentIn,
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(DOCUMENT_WRITE)),
) -> CompanyDocument:
    row = await db.get(CompanyDocument, document_id)
    if row is None:
        raise NotFoundError("Không tìm thấy giấy tờ này")
    return await _save_document(db, row, body)


@router.get("/leads", response_model=list[LeadOut])
async def list_leads(
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(LEAD_WRITE)),
) -> list[LeadOut]:
    """Nơi tới hẹn gọi lại đứng trước."""
    rows = await db.scalars(
        select(CompanyLead).order_by(
            CompanyLead.next_on.is_(None), CompanyLead.next_on, CompanyLead.created_at.desc()
        )
    )
    return await files.fill(db, "lead", [LeadOut.model_validate(r) for r in rows])


@router.post("/leads", response_model=LeadOut, status_code=201)
async def add_lead(
    body: LeadIn,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission(LEAD_WRITE)),
) -> CompanyLead:
    row = CompanyLead(**body.model_dump(), created_by=staff.id)
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


@router.put("/leads/{lead_id}", response_model=LeadOut)
async def edit_lead(
    lead_id: uuid.UUID,
    body: LeadEdit,
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(LEAD_WRITE)),
) -> CompanyLead:
    row = await db.get(CompanyLead, lead_id, with_for_update=True)
    if row is None:
        raise NotFoundError("Không tìm thấy nơi này")
    if ensure_utc(row.updated_at) != ensure_utc(body.seen):
        raise ConflictError("Người khác vừa sửa nơi này. Xem lại bản mới rồi làm tiếp")
    for key, value in body.model_dump(exclude={"seen"}).items():
        setattr(row, key, value)
    await db.commit()
    await db.refresh(row)
    return row


@router.delete("/leads/{lead_id}", status_code=204, response_model=None)
async def delete_lead(
    lead_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(LEAD_WRITE)),
) -> None:
    """Xoá hẳn, dùng khi người liên hệ yêu cầu xoá số điện thoại."""
    row = await db.get(CompanyLead, lead_id)
    if row is None:
        raise NotFoundError("Không tìm thấy nơi này")
    await files.drop_all(db, "lead", row.id)
    await db.delete(row)
    await db.commit()


@router.get("/tasks", response_model=TaskBoard)
async def list_tasks(
    db: AsyncSession = Depends(get_db), staff: StaffUser = Depends(get_current_staff)
) -> TaskBoard:
    """Mỗi người chỉ thấy việc của phòng ban mình, Boss thấy hết."""
    departments = service.departments_of(staff)
    rows = await db.scalars(
        select(CompanyTask)
        .where(CompanyTask.department.in_(departments))
        .order_by(CompanyTask.due_on.is_(None), CompanyTask.due_on, CompanyTask.created_at)
    )
    boss = iam_service.has_permission(staff, "iam:staff:write")
    return TaskBoard(
        departments=departments,
        items=[TaskOut.model_validate(r) for r in rows],
        starter_left=len(await service.starter_missing(db)) if boss else 0,
    )


@router.post("/tasks", response_model=TaskOut, status_code=201)
async def add_task(
    body: TaskIn,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(get_current_staff),
) -> CompanyTask:
    return await service.save_task(db, staff, body)


@router.post("/tasks/starter", response_model=TaskBoard)
async def add_starter_tasks(
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission("iam:staff:write")),
) -> TaskBoard:
    """Thêm danh sách việc mở công ty. Bấm lại chỉ thêm việc còn thiếu."""
    await service.add_starter_tasks(db)
    return await list_tasks(db, staff)


@router.put("/tasks/{task_id}", response_model=TaskOut)
async def edit_task(
    task_id: uuid.UUID,
    body: TaskIn,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(get_current_staff),
) -> CompanyTask:
    return await service.save_task(db, staff, body, task_id)


@router.delete("/tasks/{task_id}", status_code=204, response_model=None)
async def delete_task(
    task_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(get_current_staff),
) -> None:
    await service.delete_task(db, staff, task_id)
