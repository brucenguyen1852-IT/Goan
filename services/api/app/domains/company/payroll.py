import logging
import uuid
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.core.logging import log_event
from app.core.money import vnd
from app.domains.company import payroll_rules
from app.domains.company.attendance import Sheet, month_marks, tally
from app.domains.company.constants import SALARY
from app.domains.company.ledger import get_fund, lock_ledger, month_days, post, today
from app.domains.company.models import AttendanceDay, CompanyEntry, Employee, Payslip
from app.domains.company.schemas import (
    MarkOut,
    MyWork,
    PayrollBuilt,
    PayrollOut,
    PayrollRow,
    PayrollSkipped,
    PayrollTotals,
    PayslipIn,
    PayslipOut,
    PayslipPreview,
)
from app.domains.iam.models import StaffUser

logger = logging.getLogger("goan.company")

COSTS = ("insurance", "income_tax", "employer_insurance", "union_fee")
MACHINE = ("standard_days", "work_days", *COSTS)
TYPED = ("allowance", "exempt_pay", "deduction", "note")
MY_SLIPS = 24


def _figures(person: Employee, sheet: Sheet, body: PayslipIn) -> dict[str, Any]:
    person = payroll_rules.terms_at(person, body.period)
    name, month = person.full_name, f"{body.period[5:]}/{body.period[:4]}"
    first, after = month_days(body.period)
    if first > today():
        raise AppError(f"Chưa tới tháng {month}")
    if person.start_on >= after or (person.left_on and person.left_on < first):
        raise ConflictError(f"{name} không làm việc trong tháng {month}")
    if person.base_salary is None:
        raise ConflictError(f"{name} chưa có mức lương. Sửa hồ sơ trước")
    standard = sheet.standard if body.standard_days is None else body.standard_days
    worked = min(sheet.paid, standard) if body.work_days is None else body.work_days
    if worked > standard:
        raise AppError("Ngày làm nhiều hơn ngày công chuẩn: phần làm thêm ghi vào phụ cấp")
    pay = vnd(person.base_salary * worked / standard) + body.allowance
    numbers: dict[str, Any] = {k: getattr(body, k) for k in COSTS}
    calc = None
    rates = payroll_rules.rates_for(body.period)
    if rates is not None:
        machine, calc = payroll_rules.compute(
            person,
            rates,
            settings.PAYROLL_REGION,
            standard - worked,
            pay,
            body.pay_on or today(),
            body.insurance,
        )
        calc.pay_on = body.pay_on
        numbers = {k: machine[k] if v is None else v for k, v in numbers.items()}
        if sheet.unmarked and body.work_days is None:
            calc.notes.append(f"Còn {sheet.unmarked} ngày chưa chấm công, đang tính là không lương")
        ends, last = person.contract_ends_on, after - timedelta(days=1)
        if ends and ends < min(last, person.left_on or last):
            calc.notes.append(
                f"Hợp đồng hết hạn ngày {ends:%d/%m/%Y}. Những ngày sau đó mà ký hợp đồng loại khác "
                "thì bảo hiểm và thuế phải tính riêng: hỏi kế toán rồi gõ số vào"
            )
        if sheet.sick >= payroll_rules.UNPAID_LIMIT and not calc.insured:
            calc.notes.append(
                "Nghỉ ốm từ 14 ngày ngay tháng đầu đi làm, hoặc tháng vừa đi làm lại, thì vẫn phải "
                "đóng bảo hiểm. Đúng trường hợp đó thì gõ số vào"
            )
    elif None in numbers.values():
        raise ConflictError(
            f"Hệ thống chưa có mức bảo hiểm và thuế chính thức của tháng {month}. "
            "Gõ đủ bốn số: bảo hiểm, thuế, phần công ty đóng, kinh phí công đoàn"
        )
    gross = pay + body.exempt_pay
    net = gross - numbers["insurance"] - numbers["income_tax"] - body.deduction
    if net < 0:
        raise ConflictError(f"Các khoản trừ của {name} lớn hơn lương. Kiểm tra lại số")
    return numbers | {
        **{k: getattr(body, k) for k in TYPED},
        "base_salary": person.base_salary,
        "standard_days": standard,
        "work_days": worked,
        "gross": gross,
        "net": net,
        "calc": calc and calc.model_dump(mode="json"),
        "manual": [k for k in MACHINE if getattr(body, k) is not None],
    }


def _again(
    person: Employee,
    sheet: Sheet,
    period: str,
    slip: Payslip | None,
    paid_on: date | None = None,
) -> dict[str, Any]:
    kept = {k: getattr(slip, k) for k in (*TYPED, *slip.manual)} if slip else {}
    if slip and slip.calc:
        kept["pay_on"] = slip.calc["pay_on"]
    body = PayslipIn(employee_id=person.id, period=period, **kept)
    return _figures(person, sheet, body.model_copy(update={"pay_on": paid_on or body.pay_on}))


def _differs(slip: Payslip, now: dict[str, Any]) -> bool:
    return any(getattr(slip, k) != now[k] for k in (*MACHINE, "base_salary", "gross", "net"))


def _put(slip: Payslip, values: dict[str, Any]) -> None:
    for key, value in values.items():
        setattr(slip, key, value)


async def _sheet(db: AsyncSession, person: Employee, period: str) -> Sheet:
    return tally(person, period, (await month_marks(db, [person.id], period))[person.id])


async def _work_out(
    db: AsyncSession, body: PayslipIn
) -> tuple[Employee, Payslip | None, dict[str, Any]]:
    person = await db.get(Employee, body.employee_id)
    if person is None:
        raise NotFoundError("Không tìm thấy nhân viên")
    slip = await db.scalar(
        select(Payslip).where(Payslip.employee_id == person.id, Payslip.period == body.period)
    )
    if slip is not None and slip.entry_id is not None:
        raise ConflictError("Phiếu này đã trả lương. Huỷ khoản chi trong sổ trước khi sửa")
    return person, slip, _figures(person, await _sheet(db, person, body.period), body)


async def preview_payslip(db: AsyncSession, body: PayslipIn) -> PayslipPreview:
    person, _, values = await _work_out(db, body)
    return PayslipPreview(
        employee_id=person.id, employee_name=person.full_name, period=body.period, **values
    )


async def save_payslip(db: AsyncSession, body: PayslipIn) -> Payslip:
    await lock_ledger(db)
    person, slip, values = await _work_out(db, body)
    if slip is None:
        slip = Payslip(employee_id=person.id, period=body.period)
        db.add(slip)
    _put(slip, values)
    await db.commit()
    await db.refresh(slip)
    return slip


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
    person = await db.get_one(Employee, row.employee_id)
    sheet = await _sheet(db, person, row.period)
    if _differs(row, _again(person, sheet, row.period, row, paid_on)):
        raise ConflictError(
            f"{person.full_name} có ngày nghỉ việc nên thuế tính theo ngày trả. "
            "Bấm Sửa ở phiếu này, chọn đúng ngày trả rồi lưu lại"
            if person.left_on
            else f"Chấm công hoặc hồ sơ của {person.full_name} đã đổi sau khi lập phiếu. "
            "Lập lại phiếu rồi hãy trả"
        )
    entry = await post(
        db,
        staff,
        category=SALARY,
        amount=row.net,
        occurred_on=paid_on,
        description=f"Lương tháng {row.period[5:]}/{row.period[:4]}",
        fund=await get_fund(db, fund_id),
        counterparty=person.full_name,
    )
    row.entry_id = entry.id
    await db.commit()
    await db.refresh(row)
    log_event(logger, "payslip_paid", payslip_id=str(row.id), by=str(staff.id))
    return row


async def delete_payslip(db: AsyncSession, payslip_id: uuid.UUID) -> None:
    await lock_ledger(db)
    row = await db.scalar(select(Payslip).where(Payslip.id == payslip_id).with_for_update())
    if row is None:
        raise NotFoundError("Không tìm thấy phiếu lương")
    if row.entry_id is not None:
        raise ConflictError("Phiếu đã trả lương thì không xoá được")
    await db.delete(row)
    await db.commit()


async def payslips_out(db: AsyncSession, rows: list[Payslip]) -> list[PayslipOut]:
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


async def _month(
    db: AsyncSession, period: str
) -> list[tuple[Employee, Sheet, Payslip | None, dict[str, Any] | None, str | None]]:
    first, after = month_days(period)
    slips = {
        s.employee_id: s for s in await db.scalars(select(Payslip).where(Payslip.period == period))
    }
    people = list(
        await db.scalars(
            select(Employee)
            .where(
                or_(
                    Employee.id.in_(list(slips)),
                    (Employee.start_on < after)
                    & (Employee.left_on.is_(None) | (Employee.left_on >= first)),
                )
            )
            .order_by(Employee.full_name, Employee.id)
        )
    )
    marks = await month_marks(db, [p.id for p in people], period)
    out = []
    for now in people:
        p = payroll_rules.terms_at(now, period)
        slip, sheet = slips.get(p.id), tally(p, period, marks[p.id])
        values = problem = None
        if slip is None or slip.entry_id is None:
            try:
                values = _again(p, sheet, period, slip)
            except AppError as exc:
                problem = exc.message
            if p.base_salary is not None and sheet.unmarked:
                problem = f"Còn {sheet.unmarked} ngày chưa chấm công"
            elif p.base_salary is not None and after > today():
                problem = "Chưa hết tháng"
        out.append((p, sheet, slip, values, problem))
    return out


async def payroll(db: AsyncSession, period: str) -> PayrollOut:
    found = await _month(db, period)
    made = await payslips_out(db, [slip for _, _, slip, _, _ in found if slip])
    slips = {s.employee_id: s for s in made}
    return PayrollOut(
        period=period,
        rates=payroll_rules.rates_for(period) is not None,
        rows=[
            PayrollRow(
                employee_id=p.id,
                full_name=p.full_name,
                department=p.department,
                position=p.position,
                left_on=p.left_on,
                base_salary=p.base_salary,
                standard_days=sheet.standard,
                paid_days=sheet.paid,
                unmarked=sheet.unmarked,
                slip=slips.get(p.id),
                stale=slip is not None
                and slip.entry_id is None
                and (now is None or _differs(slip, now)),
                problem=problem,
            )
            for p, sheet, slip, now, problem in found
        ],
        totals=PayrollTotals(
            **{
                k: sum((getattr(s, k) for s in made), Decimal(0))
                for k in PayrollTotals.model_fields
            }
        ),
    )


async def build(db: AsyncSession, period: str) -> PayrollBuilt:
    await lock_ledger(db)
    out = PayrollBuilt(made=0, updated=0, skipped=[])
    for person, _, slip, values, problem in await _month(db, period):
        if problem is not None:
            out.skipped.append(PayrollSkipped(full_name=person.full_name, why=problem))
        elif values is None:
            continue
        elif slip is None:
            db.add(Payslip(employee_id=person.id, period=period, **values))
            out.made += 1
        else:
            out.updated += _differs(slip, values)
            _put(slip, values)
    await db.commit()
    return out


async def mine(db: AsyncSession, staff: StaffUser, period: str) -> MyWork:
    person = await db.scalar(select(Employee).where(Employee.staff_id == staff.id))
    if person is None:
        return MyWork(linked=False)
    year = int(period[:4])
    now = payroll_rules.terms_at(person, f"{today():%Y-%m}")
    marks = (await month_marks(db, [person.id], period))[person.id]
    sheet = tally(person, period, marks)
    total = payroll_rules.leave_days(person, year)
    used = await db.scalar(
        select(func.coalesce(func.sum(1 - AttendanceDay.worked), 0)).where(
            AttendanceDay.employee_id == person.id,
            AttendanceDay.leave == "paid",
            AttendanceDay.day >= date(year, 1, 1),
            AttendanceDay.day <= date(year, 12, 31),
        )
    ) or Decimal(0)
    slips = await db.scalars(
        select(Payslip)
        .where(Payslip.employee_id == person.id, Payslip.entry_id.is_not(None))
        .order_by(Payslip.period.desc())
        .limit(MY_SLIPS)
    )
    return MyWork(
        linked=True,
        full_name=person.full_name,
        position=person.position,
        department=person.department,
        contract_type=now.contract_type,
        start_on=person.start_on,
        contract_ends_on=now.contract_ends_on,
        leave_total=total,
        leave_used=used,
        leave_left=total - used,
        marks=[MarkOut.model_validate(m) for m in marks],
        paid_days=sheet.paid,
        standard_days=sheet.standard,
        payslips=await payslips_out(db, list(slips)),
    )
