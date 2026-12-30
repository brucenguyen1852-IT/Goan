import logging
import uuid
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import case, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import SETTLED_TRIP_STATUSES, WalletTransactionType
from app.core.exceptions import AppError, ConflictError, NotFoundError, PermissionDeniedError
from app.core.logging import log_event
from app.core.money import vnd
from app.domains.company.constants import (
    CATEGORIES,
    DEPARTMENTS,
    DOCUMENT_REMIND_DAYS,
    INCOME,
    NOT_PROFIT,
    SALARY,
    STARTER_TASKS,
)
from app.domains.company.models import (
    CompanyDocument,
    CompanyEntry,
    CompanyTask,
    Employee,
    Payslip,
)
from app.domains.company.schemas import (
    CompanyReport,
    EmployeeIn,
    EntryIn,
    HeldMoney,
    MonthTotal,
    PayslipIn,
    ReportLine,
    TaskIn,
)
from app.domains.iam import service as iam_service
from app.domains.iam.models import StaffUser
from app.domains.loyalty.models import RiderOrder
from app.domains.partners.models import PartnerCommission
from app.domains.payments.models import DriverWallet, WalletTransaction
from app.domains.trips.models import Trip
from app.domains.users.models import DriverProfile

logger = logging.getLogger("goan.company")

FIRST_DAY = date(2020, 1, 1)
VOUCHER_LOCK = 7_203_911
PAY = "company:payroll:pay"
SEE_SALARY = "company:payroll:read"


def today() -> date:
    return datetime.now(ZoneInfo(settings.LOCAL_TZ)).date()


def month_days(period: str) -> tuple[date, date]:
    first = date.fromisoformat(f"{period}-01")
    return first, (first + timedelta(days=32)).replace(day=1)


def month_instants(period: str) -> tuple[datetime, datetime]:
    tz = ZoneInfo(settings.LOCAL_TZ)
    first, after = month_days(period)
    return (
        datetime.combine(first, time.min, tzinfo=tz).astimezone(timezone.utc),
        datetime.combine(after, time.min, tzinfo=tz).astimezone(timezone.utc),
    )


async def one_at_a_time(db: AsyncSession, key: int) -> None:
    if db.get_bind().dialect.name == "postgresql":
        await db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": key})


async def next_voucher_no(db: AsyncSession, category: str, day: date) -> str:
    await one_at_a_time(db, VOUCHER_LOCK)
    prefix = f"{'PT' if CATEGORIES[category][0] == INCOME else 'PC'}{day:%y}-"
    last = await db.scalar(
        select(CompanyEntry.voucher_no)
        .where(CompanyEntry.voucher_no.startswith(prefix))
        .order_by(func.length(CompanyEntry.voucher_no).desc(), CompanyEntry.voucher_no.desc())
        .limit(1)
    )
    return f"{prefix}{int(last.removeprefix(prefix)) + 1 if last else 1:04d}"


def _assert_past(day: date) -> None:
    if day > today():
        raise AppError("Ngày ghi sổ không được sau hôm nay")
    if day < FIRST_DAY:
        raise AppError(f"Ngày ghi sổ phải từ {FIRST_DAY:%d/%m/%Y} trở đi")


async def add_entry(db: AsyncSession, staff: StaffUser, body: EntryIn) -> CompanyEntry:
    if body.category not in CATEGORIES:
        raise AppError("Loại thu chi không có trong danh mục")
    if body.category == SALARY:
        raise ConflictError("Tiền lương ghi từ mục Nhân viên và lương, không gõ tay ở đây")
    _assert_past(body.occurred_on)
    row = CompanyEntry(
        **body.model_dump(),
        voucher_no=await next_voucher_no(db, body.category, body.occurred_on),
        created_by=staff.id,
    )
    db.add(row)
    await db.commit()
    return row


async def void_entry(
    db: AsyncSession, staff: StaffUser, entry_id: uuid.UUID, reason: str
) -> CompanyEntry:
    slip = await db.scalar(select(Payslip).where(Payslip.entry_id == entry_id).with_for_update())
    if slip is not None:
        iam_service.assert_permission(staff, PAY)
    row = await db.scalar(select(CompanyEntry).where(CompanyEntry.id == entry_id).with_for_update())
    if row is None:
        raise NotFoundError("Không tìm thấy khoản này")
    if row.voided_at is not None:
        raise ConflictError("Khoản này đã được huỷ rồi")
    row.voided_at, row.voided_by, row.void_reason = datetime.now(timezone.utc), staff.id, reason
    if slip is not None:
        slip.entry_id = None
    await db.commit()
    log_event(logger, "company_entry_voided", id=str(row.id), by=str(staff.id))
    return row


async def report(db: AsyncSession, period: str) -> CompanyReport:
    start, end = month_instants(period)
    first, after = month_days(period)
    trips = (
        await db.execute(
            select(
                func.count(Trip.id),
                func.coalesce(func.sum(Trip.final_fare), 0),
                func.coalesce(func.sum(Trip.platform_commission), 0),
                func.coalesce(func.sum(Trip.discount_amount), 0),
                func.coalesce(func.sum(Trip.insurance_fee), 0),
            ).where(
                Trip.status.in_(SETTLED_TRIP_STATUSES),
                Trip.completed_at >= start,
                Trip.completed_at < end,
            )
        )
    ).one()
    orders = await db.scalar(
        select(func.coalesce(func.sum(RiderOrder.amount), 0)).where(
            RiderOrder.status == "paid", RiderOrder.paid_at >= start, RiderOrder.paid_at < end
        )
    )
    commissions = await db.scalar(
        select(func.coalesce(func.sum(PartnerCommission.amount), 0)).where(
            PartnerCommission.created_at >= start, PartnerCommission.created_at < end
        )
    )
    bonuses = await db.scalar(
        select(func.coalesce(func.sum(WalletTransaction.amount), 0)).where(
            WalletTransaction.type == WalletTransactionType.INCENTIVE,
            WalletTransaction.created_at >= start,
            WalletTransaction.created_at < end,
        )
    )
    booked = {
        code: vnd(total)
        for code, total in (
            await db.execute(
                select(CompanyEntry.category, func.sum(CompanyEntry.amount))
                .where(
                    CompanyEntry.voided_at.is_(None),
                    CompanyEntry.occurred_on >= first,
                    CompanyEntry.occurred_on < after,
                )
                .group_by(CompanyEntry.category)
            )
        ).tuples()
    }

    income = [
        ReportLine(code="commission", label="Hoa hồng từ chuyến", amount=vnd(trips[2])),
        ReportLine(code="orders", label="Bán thẻ quà, hội viên", amount=vnd(orders or 0)),
    ]
    expense = [
        ReportLine(code="discounts", label="Voucher GoAn bù", amount=vnd(trips[3])),
        ReportLine(
            code="partner_commission", label="Hoa hồng cho quán", amount=vnd(commissions or 0)
        ),
        ReportLine(code="driver_bonus", label="Thưởng tài xế", amount=vnd(bonuses or 0)),
    ]
    outside = []
    for code, (direction, label) in CATEGORIES.items():
        if code not in booked:
            continue
        line = ReportLine(code=code, label=label, amount=booked[code])
        if code in NOT_PROFIT:
            outside.append(line)
        else:
            (income if direction == INCOME else expense).append(line)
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
        trips=trips[0],
        fares=vnd(trips[1]),
        income=income,
        expense=expense,
        total_income=total_income,
        total_expense=total_expense,
        profit=total_income - total_expense,
        insurance_reserve=vnd(trips[4]),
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
        iam_service.assert_permission(staff, "company:payroll:write")
    if employee_id is None:
        row = Employee(**data)
        db.add(row)
    else:
        found = await db.get(Employee, employee_id)
        if found is None:
            raise NotFoundError("Không tìm thấy nhân viên")
        row = found
        for key, value in data.items():
            setattr(row, key, value)
    await db.commit()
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
    db: AsyncSession, staff: StaffUser, payslip_id: uuid.UUID, paid_on: date, net: Decimal
) -> Payslip:
    _assert_past(paid_on)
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
    entry = CompanyEntry(
        voucher_no=await next_voucher_no(db, SALARY, paid_on),
        occurred_on=paid_on,
        category=SALARY,
        amount=row.net,
        description=f"Lương tháng {row.period[5:]}/{row.period[:4]}",
        counterparty=employee.full_name if employee else None,
        created_by=staff.id,
    )
    db.add(entry)
    await db.flush()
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
