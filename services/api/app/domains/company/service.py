import logging
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import SETTLED_TRIP_STATUSES
from app.core.exceptions import AppError, ConflictError, NotFoundError, PermissionDeniedError
from app.core.logging import log_event
from app.core.money import vnd
from app.domains.company.constants import (
    CATEGORIES,
    DEPARTMENTS,
    DOCUMENT_REMIND_DAYS,
    FLOW_LABELS,
    INCOME,
    NOT_PROFIT,
    SALARY,
    STARTER_TASKS,
)
from app.domains.company.flows import Move, flows
from app.domains.company.ledger import (
    get_fund,
    live,
    lock_ledger,
    month_days,
    month_instants,
    post,
    today,
)
from app.domains.company.models import (
    CompanyDocument,
    CompanyEntry,
    CompanyTask,
    Employee,
    Payslip,
)
from app.domains.company.schemas import (
    CompanyProfile,
    CompanyReport,
    EmployeeIn,
    HeldMoney,
    MonthTotal,
    PayslipIn,
    ReportLine,
    TaskIn,
)
from app.domains.iam import service as iam_service
from app.domains.iam.models import StaffUser
from app.domains.partners.models import PartnerCommission
from app.domains.payments.models import DriverWallet
from app.domains.trips.models import Trip
from app.domains.users.models import DriverProfile

logger = logging.getLogger("goan.company")

SEE_SALARY = "company:payroll:read"
SET_SALARY = "company:payroll:write"


def company_profile() -> CompanyProfile:
    return CompanyProfile(
        name=settings.COMPANY_NAME or "GoAn",
        tax_code=settings.COMPANY_TAX_CODE,
        address=settings.COMPANY_ADDRESS,
        email=settings.COMPANY_EMAIL,
        hotline=settings.COMPANY_HOTLINE,
        website=settings.PUBLIC_BASE_URL,
    )


def profit_lines(moves: list[Move]) -> tuple[list[ReportLine], list[ReportLine]]:
    totals = dict.fromkeys(FLOW_LABELS, Decimal(0))
    for m in moves:
        totals[m.code] = totals.get(m.code, Decimal(0)) + m.amount
    totals["discounts"] = -totals["discounts"]
    income: list[ReportLine] = []
    expense: list[ReportLine] = []
    for code, (direction, label) in (FLOW_LABELS | CATEGORIES).items():
        if code in totals:
            line = ReportLine(code=code, label=label, amount=totals[code])
            (income if direction == INCOME else expense).append(line)
    return income, expense


async def report(db: AsyncSession, period: str) -> CompanyReport:
    start, end = month_instants(period)
    first, after = month_days(period)
    settled = (
        Trip.status.in_(SETTLED_TRIP_STATUSES),
        Trip.completed_at >= start,
        Trip.completed_at < end,
    )
    trips, fares, insurance = (
        await db.execute(
            select(
                func.count(Trip.id),
                func.coalesce(func.sum(Trip.final_fare), 0),
                func.coalesce(func.sum(Trip.insurance_fee), 0),
            ).where(*settled)
        )
    ).one()
    income, expense = profit_lines(await flows(db, first, after))
    outside = [
        ReportLine(code=code, label=CATEGORIES[code][1], amount=vnd(total))
        for code, total in (
            await db.execute(
                select(CompanyEntry.category, func.sum(CompanyEntry.amount))
                .where(
                    live,
                    CompanyEntry.category.in_(NOT_PROFIT - {"transfer_in", "transfer_out"}),
                    CompanyEntry.occurred_on >= first,
                    CompanyEntry.occurred_on < after,
                )
                .group_by(CompanyEntry.category)
                .order_by(CompanyEntry.category)
            )
        ).tuples()
    ]
    total_income = sum((x.amount for x in income), Decimal("0"))
    total_expense = sum((x.amount for x in expense), Decimal("0"))

    balance = DriverWallet.available_balance + DriverWallet.pending_balance
    owed, debts = (
        await db.execute(
            select(
                func.coalesce(func.sum(case((balance > 0, balance), else_=0)), 0),
                func.coalesce(func.sum(case((balance < 0, -balance), else_=0)), 0),
            )
        )
    ).one()
    escrow = await db.scalar(select(func.coalesce(func.sum(DriverProfile.escrow_balance), 0)))
    unpaid = await db.scalar(
        select(func.coalesce(func.sum(PartnerCommission.amount), 0)).where(
            PartnerCommission.paid_at.is_(None)
        )
    )
    return CompanyReport(
        period=period,
        trips=trips,
        fares=vnd(fares),
        income=income,
        expense=expense,
        total_income=total_income,
        total_expense=total_expense,
        profit=total_income - total_expense,
        insurance_reserve=vnd(insurance),
        outside=outside,
        held=HeldMoney(
            escrow=vnd(escrow or 0),
            driver_wallets=vnd(owed),
            driver_debts=vnd(debts),
            partner_commissions=vnd(unpaid or 0),
        ),
    )


async def trend(db: AsyncSession, months: int) -> list[MonthTotal]:
    first = today().replace(day=1)
    periods: list[str] = []
    for _ in range(months):
        periods.insert(0, f"{first:%Y-%m}")
        first = (first - timedelta(days=1)).replace(day=1)
    out = []
    for period in periods:
        r = await report(db, period)
        out.append(
            MonthTotal(
                period=period, income=r.total_income, expense=r.total_expense, profit=r.profit
            )
        )
    return out


async def save_employee(
    db: AsyncSession, staff: StaffUser, body: EmployeeIn, employee_id: uuid.UUID | None = None
) -> Employee:
    data = body.model_dump()
    if body.base_salary is None:
        data.pop("base_salary")
    else:
        iam_service.assert_permission(staff, SET_SALARY)
    if "staff_id" not in body.model_fields_set:
        data.pop("staff_id")
    row = Employee() if employee_id is None else await db.get(Employee, employee_id)
    if row is None:
        raise NotFoundError("Không tìm thấy nhân viên")
    if data.get("staff_id", row.staff_id) != row.staff_id:
        iam_service.assert_permission(staff, SET_SALARY)
    for key, value in data.items():
        setattr(row, key, value)
    db.add(row)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("Tài khoản Console này không có hoặc đã gắn với người khác") from exc
    await db.refresh(row)
    return row


async def save_payslip(db: AsyncSession, body: PayslipIn) -> Payslip:
    employee = await db.get(Employee, body.employee_id)
    if employee is None:
        raise NotFoundError("Không tìm thấy nhân viên")
    if employee.base_salary is None:
        raise ConflictError("Nhân viên này chưa có mức lương. Sửa hồ sơ trước")
    first, after = month_days(body.period)
    if first > today():
        raise AppError("Chưa tới tháng này")
    if employee.start_on >= after or (employee.left_on and employee.left_on < first):
        raise ConflictError(f"{employee.full_name} không làm việc trong tháng này")

    gross = vnd(employee.base_salary * body.work_days / body.standard_days) + body.allowance
    net = gross - body.insurance - body.income_tax - body.deduction
    if net < 0:
        raise ConflictError("Các khoản trừ lớn hơn lương. Kiểm tra lại số")

    row = await db.scalar(
        select(Payslip)
        .where(Payslip.employee_id == employee.id, Payslip.period == body.period)
        .with_for_update()
    )
    if row is None:
        row = Payslip(employee_id=employee.id, period=body.period)
        db.add(row)
    elif row.entry_id is not None:
        raise ConflictError("Phiếu này đã trả lương. Huỷ khoản chi trong sổ trước khi sửa")
    for key, value in body.model_dump(exclude={"employee_id", "period"}).items():
        setattr(row, key, value)
    row.base_salary, row.gross, row.net = employee.base_salary, gross, net
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("Phiếu lương tháng này vừa được người khác tạo") from exc
    await db.refresh(row)
    return row


async def pay_payslip(
    db: AsyncSession,
    staff: StaffUser,
    payslip_id: uuid.UUID,
    paid_on: date,
    net: Decimal,
    fund_id: uuid.UUID | None = None,
) -> Payslip:
    await lock_ledger(db)
    row = await db.scalar(select(Payslip).where(Payslip.id == payslip_id).with_for_update())
    if row is None:
        raise NotFoundError("Không tìm thấy phiếu lương")
    if row.entry_id is not None:
        raise ConflictError("Phiếu này đã trả rồi")
    if row.net != net:
        raise ConflictError("Số trên phiếu vừa thay đổi. Tải lại trang rồi kiểm tra lại")
    if paid_on < month_days(row.period)[0]:
        raise ConflictError("Ngày trả lương không được trước tháng tính lương")
    if row.net <= 0:
        raise ConflictError("Phiếu này không có tiền phải trả")
    employee = await db.get(Employee, row.employee_id)
    entry = await post(
        db,
        staff,
        category=SALARY,
        amount=row.net,
        occurred_on=paid_on,
        description=f"Lương tháng {row.period[5:]}/{row.period[:4]}",
        fund=await get_fund(db, fund_id),
        counterparty=employee.full_name if employee else None,
    )
    row.entry_id = entry.id
    await db.commit()
    await db.refresh(row)
    log_event(logger, "payslip_paid", payslip_id=str(row.id), by=str(staff.id))
    return row


async def delete_payslip(db: AsyncSession, payslip_id: uuid.UUID) -> None:
    row = await db.scalar(select(Payslip).where(Payslip.id == payslip_id).with_for_update())
    if row is None:
        raise NotFoundError("Không tìm thấy phiếu lương")
    if row.entry_id is not None:
        raise ConflictError("Phiếu đã trả lương thì không xoá được")
    await db.delete(row)
    await db.commit()


def departments_of(staff: StaffUser) -> list[str]:
    return [
        code for code, (_, perm) in DEPARTMENTS.items() if iam_service.has_permission(staff, perm)
    ]


def _assert_department(staff: StaffUser, department: str) -> None:
    if department not in departments_of(staff):
        raise PermissionDeniedError("Việc này thuộc phòng ban khác")


async def save_task(
    db: AsyncSession, staff: StaffUser, body: TaskIn, task_id: uuid.UUID | None = None
) -> CompanyTask:
    _assert_department(staff, body.department)
    data = body.model_dump(exclude={"done"})
    if task_id is None:
        row = CompanyTask(**data)
        db.add(row)
    else:
        found = await db.get(CompanyTask, task_id)
        if found is None:
            raise NotFoundError("Không tìm thấy việc này")
        _assert_department(staff, found.department)
        row = found
        for key, value in data.items():
            setattr(row, key, value)
    if body.done and row.done_at is None:
        row.done_at, row.done_by = datetime.now(timezone.utc), staff.id
    elif not body.done:
        row.done_at = row.done_by = None
    await db.commit()
    await db.refresh(row)
    return row


async def delete_task(db: AsyncSession, staff: StaffUser, task_id: uuid.UUID) -> None:
    row = await db.get(CompanyTask, task_id)
    if row is None:
        raise NotFoundError("Không tìm thấy việc này")
    _assert_department(staff, row.department)
    await db.delete(row)
    await db.commit()


async def starter_missing(db: AsyncSession) -> list[tuple[str, str, str, str]]:
    have = set(await db.scalars(select(CompanyTask.code).where(CompanyTask.code.is_not(None))))
    return [t for t in STARTER_TASKS if t[0] not in have]


async def add_starter_tasks(db: AsyncSession) -> int:
    missing = await starter_missing(db)
    db.add_all(
        CompanyTask(code=code, department=department, title=title, detail=detail)
        for code, department, title, detail in missing
    )
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("Danh sách vừa được người khác thêm. Tải lại trang") from exc
    return len(missing)


async def due_reminders(db: AsyncSession) -> list[str]:
    now = today()
    days = {now + timedelta(days=n): n for n in DOCUMENT_REMIND_DAYS}
    documents = await db.execute(
        select(CompanyDocument.title, CompanyDocument.expires_on).where(
            CompanyDocument.archived_at.is_(None), CompanyDocument.expires_on.in_(days)
        )
    )
    contracts = await db.execute(
        select(Employee.position, Employee.contract_ends_on).where(
            Employee.left_on.is_(None), Employee.contract_ends_on.in_(days)
        )
    )
    found = [(end, title) for title, end in documents.tuples() if end]
    found += [(end, f"Hợp đồng lao động ({p})") for p, end in contracts.tuples() if end]
    return [
        f"{title}: hết hạn {'hôm nay' if end == now else f'sau {days[end]} ngày'}, {end:%d/%m/%Y}."
        for end, title in sorted(found)
    ]
