import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import NamedTuple

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.domains.approvals.constants import ApprovalKind, ApprovalStatus
from app.domains.approvals.models import ApprovalRequest
from app.domains.company.ledger import lock_ledger, month_days, today
from app.domains.company.models import AttendanceDay, Employee, EmployeeLeave, Payslip
from app.domains.company.payroll_rules import terms_at
from app.domains.company.schemas import (
    AttendanceOut,
    AttendancePerson,
    LeaveWaiting,
    MarkIn,
    MarkOut,
)
from app.domains.iam.models import StaffUser

MAX_DAYS = 42


class Sheet(NamedTuple):
    standard: Decimal
    paid: Decimal
    sick: Decimal
    unmarked: int


def employed(person: Employee | AttendancePerson, day: date) -> bool:
    return person.start_on <= day and (person.left_on is None or day <= person.left_on)


def scheduled(person: Employee, first: date, last: date) -> list[date]:
    days = (first + timedelta(days=n) for n in range((last - first).days + 1))
    return [d for d in days if terms_at(person, f"{d:%Y-%m}").work_week[d.weekday()] == "1"]


def tally(person: Employee, period: str, marks: list[AttendanceDay]) -> Sheet:
    first, after = month_days(period)
    days = scheduled(person, first, after - timedelta(days=1))
    paid = sum(
        (
            Decimal(1) if m.leave in ("paid", "holiday") else m.worked
            for m in marks
            if employed(person, m.day)
        ),
        Decimal(0),
    )
    marked = {m.day for m in marks}
    waiting = [d for d in days if employed(person, d) and d <= today() and d not in marked]
    sick = sum((1 - m.worked for m in marks if m.leave == "sick"), Decimal(0))
    return Sheet(Decimal(len(days)), min(paid, Decimal(len(days))), sick, len(waiting))


async def marks_between(
    db: AsyncSession, people: list[uuid.UUID], first: date, last: date
) -> dict[uuid.UUID, list[AttendanceDay]]:
    out = defaultdict(list)
    for mark in await db.scalars(
        select(AttendanceDay)
        .where(
            AttendanceDay.employee_id.in_(people),
            AttendanceDay.day >= first,
            AttendanceDay.day <= last,
        )
        .order_by(AttendanceDay.day)
    ):
        out[mark.employee_id].append(mark)
    return out


async def month_marks(
    db: AsyncSession, people: list[uuid.UUID], period: str
) -> dict[uuid.UUID, list[AttendanceDay]]:
    first, after = month_days(period)
    return await marks_between(db, people, first, after - timedelta(days=1))


async def _paid_months(
    db: AsyncSession, people: list[uuid.UUID], first: date, last: date
) -> dict[uuid.UUID, list[str]]:
    out = defaultdict(list)
    for person, period in await db.execute(
        select(Payslip.employee_id, Payslip.period)
        .where(
            Payslip.employee_id.in_(people),
            Payslip.entry_id.is_not(None),
            Payslip.period >= f"{first:%Y-%m}",
            Payslip.period <= f"{last:%Y-%m}",
        )
        .order_by(Payslip.period)
    ):
        out[person].append(period)
    return out


async def board(db: AsyncSession, start: date, end: date) -> AttendanceOut:
    if not 0 <= (end - start).days < MAX_DAYS:
        raise AppError(f"Mỗi lần xem từ 1 tới {MAX_DAYS} ngày")
    people = list(
        await db.scalars(
            select(Employee)
            .where(
                Employee.start_on <= end,
                or_(Employee.left_on.is_(None), Employee.left_on >= start),
            )
            .order_by(Employee.full_name, Employee.id)
        )
    )
    ids = [p.id for p in people]
    marks = await marks_between(db, ids, start, end)
    paid = await _paid_months(db, ids, start, end)
    waiting = defaultdict(list)
    for request in await db.scalars(
        select(ApprovalRequest)
        .where(
            ApprovalRequest.kind == ApprovalKind.LEAVE,
            ApprovalRequest.status == ApprovalStatus.PENDING,
            ApprovalRequest.expires_at > datetime.now(timezone.utc),
        )
        .order_by(ApprovalRequest.created_at)
    ):
        leave = LeaveWaiting.model_validate(request.payload)
        if leave.from_on <= end and leave.to_on >= start:
            waiting[request.requested_by].append(leave)
    out = []
    for p in people:
        item = AttendancePerson.model_validate(p)
        item.workdays = scheduled(p, start, end)
        item.marks = [MarkOut.model_validate(m) for m in marks[p.id]]
        item.paid_months = paid[p.id]
        item.waiting = waiting[p.staff_id] if p.staff_id else []
        out.append(item)
    return AttendanceOut(start=start, end=end, people=out)


async def gaps(db: AsyncSession) -> list[date]:
    last = today() - timedelta(days=1)
    first = last.replace(day=1)
    return sorted(
        d
        for p in (await board(db, first, last)).people
        if f"{last:%Y-%m}" not in p.paid_months
        for d in p.workdays
        if employed(p, d)
        and all(m.day != d for m in p.marks)
        and not any(w.from_on <= d <= w.to_on for w in p.waiting)
    )


def _assert_unpaid(person: Employee, day: date, paid: dict[uuid.UUID, list[str]]) -> None:
    if f"{day:%Y-%m}" in paid[person.id]:
        raise ConflictError(
            f"Lương tháng {day:%m/%Y} của {person.full_name} đã trả, "
            f"không sửa công ngày {day:%d/%m/%Y} được nữa"
        )


async def save_marks(db: AsyncSession, staff: StaffUser, marks: list[MarkIn]) -> None:
    await lock_ledger(db)
    ids = list({m.employee_id for m in marks})
    first, last = min(m.day for m in marks), max(m.day for m in marks)
    people = {p.id: p for p in await db.scalars(select(Employee).where(Employee.id.in_(ids)))}
    paid = await _paid_months(db, ids, first, last)
    found = await marks_between(db, ids, first, last)
    old = {(m.employee_id, m.day): m for rows in found.values() for m in rows}
    seen = set()
    for m in marks:
        person = people.get(m.employee_id)
        if person is None:
            raise NotFoundError("Không tìm thấy nhân viên")
        name, key = person.full_name, (m.employee_id, m.day)
        if key in seen:
            raise AppError(f"Ngày {m.day:%d/%m/%Y} của {name} bị gửi hai lần")
        seen.add(key)
        _assert_unpaid(person, m.day, paid)
        row = old.get(key)
        if m.worked is None:
            if row is not None:
                await db.delete(row)
            continue
        if not employed(person, m.day):
            raise ConflictError(f"{name} không làm việc ở công ty ngày {m.day:%d/%m/%Y}")
        if m.worked > 0 and m.day > today():
            raise AppError(f"Chưa tới ngày {m.day:%d/%m/%Y}, không chấm {name} đi làm được")
        if row is None:
            row = AttendanceDay(employee_id=m.employee_id, day=m.day)
            db.add(row)
        elif (row.worked, row.leave) != (m.worked, m.leave):
            row.leave_id = None
        row.worked, row.leave, row.note, row.recorded_by = m.worked, m.leave, m.note, staff.id
    await db.commit()


async def mark_leave(
    db: AsyncSession, staff: StaffUser, person: Employee, leave: EmployeeLeave
) -> None:
    paid = await _paid_months(db, [person.id], leave.from_on, leave.to_on)
    found = await marks_between(db, [person.id], leave.from_on, leave.to_on)
    old = {m.day: m for m in found[person.id]}
    left = leave.days
    for day in scheduled(person, leave.from_on, leave.to_on):
        row = old.get(day)
        if left <= 0 or not employed(person, day) or (row and row.leave == "holiday"):
            continue
        _assert_unpaid(person, day, paid)
        free = row.worked if row and row.leave_id else Decimal(1)
        if not free:
            continue
        if row and row.leave and row.leave != leave.kind:
            raise ConflictError(
                f"Ngày {day:%d/%m/%Y} của {person.full_name} đã ghi nghỉ khác loại với đơn này. Một "
                "ngày chỉ ghi được một loại: sửa ô đó trong bảng công rồi duyệt lại, hoặc nhờ gửi "
                "lại đơn cùng loại"
            )
        had = row.worked if row else free
        part = min(left, free)
        left -= part
        if row is None:
            row = AttendanceDay(employee_id=person.id, day=day)
            db.add(row)
        row.worked, row.leave, row.leave_id, row.recorded_by = (
            min(had, free - part),
            leave.kind,
            leave.id,
            staff.id,
        )
    if left == leave.days:
        raise ConflictError(
            f"Những ngày này {person.full_name} đã nghỉ hoặc không phải đi làm. Không cần đơn này"
        )
