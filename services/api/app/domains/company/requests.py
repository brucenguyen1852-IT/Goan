import uuid
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import ConflictError, NotFoundError
from app.domains.approvals import service as approvals
from app.domains.approvals.constants import COMPANY_KINDS, ApprovalKind, ApprovalStatus
from app.domains.approvals.models import ApprovalRequest
from app.domains.company import attendance, files
from app.domains.company.constants import CATEGORIES
from app.domains.company.ledger import get_fund, live, lock_ledger, move, post, signed, today
from app.domains.company.models import CompanyEntry, CompanyFund, Employee, EmployeeLeave
from app.domains.company.schemas import PayFrom, RequestApprove, RequestIn, RequestOut
from app.domains.iam import service as iam_service
from app.domains.iam.models import StaffUser

LEAVE = ApprovalKind.LEAVE
ADVANCE = ApprovalKind.ADVANCE


async def _employee_of(db: AsyncSession, staff_id: uuid.UUID) -> Employee:
    row = await db.scalar(select(Employee).where(Employee.staff_id == staff_id))
    if row is None:
        raise ConflictError("Tài khoản này chưa gắn với hồ sơ nhân viên. Nhờ kế toán gắn trước")
    return row


async def create(db: AsyncSession, staff: StaffUser, body: RequestIn) -> ApprovalRequest:
    kind = ApprovalKind(body.kind)
    if kind is LEAVE:
        await _employee_of(db, staff.id)
        keep = {"from_on", "to_on", "days", "leave_kind"}
    else:
        keep = {"payee", "needed_on"} | ({"category"} if kind is not ADVANCE else set())
    return await approvals.create(
        db,
        kind=kind,
        maker=staff,
        reason=body.reason,
        amount=None if kind is LEAVE else body.amount,
        payload=body.model_dump(mode="json", include=keep),
        expires_in=timedelta(days=settings.COMPANY_REQUEST_EXPIRE_DAYS),
    )


async def get(db: AsyncSession, staff: StaffUser, request_id: uuid.UUID) -> ApprovalRequest:
    row = await db.scalar(
        select(ApprovalRequest).where(
            ApprovalRequest.id == request_id, files.request_visible(staff)
        )
    )
    if row is None:
        raise NotFoundError("Không tìm thấy đề xuất này")
    return row


async def _money(db: AsyncSession, ids: list[uuid.UUID]) -> dict[uuid.UUID, tuple[Decimal, ...]]:
    advance = CompanyFund.kind == "advance"
    out, back = CompanyEntry.category == "transfer_in", CompanyEntry.category == "transfer_out"
    amount = CompanyEntry.amount
    rows = await db.execute(
        select(
            CompanyEntry.request_id,
            func.sum(case((~advance, amount), else_=0)),
            func.sum(case((advance & out, amount), else_=0)),
            func.sum(case((advance & ~out & ~back, amount), else_=0)),
            func.sum(case((advance & back, amount), else_=0)),
            func.sum(case((advance, signed), else_=0)),
        )
        .join(CompanyFund, CompanyFund.id == CompanyEntry.fund_id)
        .where(live, CompanyEntry.request_id.in_(ids))
        .group_by(CompanyEntry.request_id)
    )
    return {r[0]: tuple(Decimal(x) for x in r[1:]) for r in rows}


def _state(row: ApprovalRequest, paid: Decimal, advanced: Decimal, left: Decimal) -> str:
    if row.status is ApprovalStatus.PENDING and approvals.is_overdue(row):
        return "expired"
    if row.status is not ApprovalStatus.APPROVED or row.kind is LEAVE:
        return row.status.value
    if row.kind is ADVANCE:
        return "to_pay" if not advanced else "advanced" if left else "settled"
    return "paid" if paid else "to_pay"


async def requests_out(
    db: AsyncSession, staff: StaffUser, rows: list[ApprovalRequest]
) -> list[RequestOut]:
    ids = [r.id for r in rows]
    money = await _money(db, ids)
    attached = await files.counts(db, "request", ids)
    names = await iam_service.names(db, [x for r in rows for x in (r.requested_by, r.decided_by)])
    out = []
    for r in rows:
        paid, advanced, spent, returned, left = money.get(r.id, (Decimal(0),) * 5)
        data = r.payload or {}
        out.append(
            RequestOut(
                **data,
                id=r.id,
                kind=r.kind.value,
                state=_state(r, paid, advanced, left),
                mine=r.requested_by == staff.id,
                requested_by_name=names.get(r.requested_by, ""),
                reason=r.reason,
                amount=r.amount,
                label=CATEGORIES[data["category"]][1] if data.get("category") else None,
                decided_by_name=names.get(r.decided_by) if r.decided_by else None,
                decided_at=r.decided_at,
                decision_note=r.decision_note,
                created_at=r.created_at,
                expires_at=r.expires_at,
                files=attached.get(r.id, 0),
                advanced=advanced,
                spent=spent,
                returned=returned,
                left=left,
            )
        )
    return out


async def list_requests(
    db: AsyncSession, staff: StaffUser, state: str | None, mine: bool
) -> list[RequestOut]:
    stmt = select(ApprovalRequest).where(
        ApprovalRequest.kind.in_(COMPANY_KINDS), files.request_visible(staff)
    )
    if mine:
        stmt = stmt.where(ApprovalRequest.requested_by == staff.id)
    rows = list(await db.scalars(stmt.order_by(ApprovalRequest.created_at.desc())))
    out = await requests_out(db, staff, rows)
    return [x for x in out if state in (None, x.state)]


async def _pay(
    db: AsyncSession,
    staff: StaffUser,
    row: ApprovalRequest,
    fund_id: uuid.UUID,
    paid_on: date | None,
) -> None:
    paid, advanced, *_ = (await _money(db, [row.id])).get(row.id, (Decimal(0),) * 5)
    if paid or advanced:
        raise ConflictError("Đề xuất này đã chi rồi")
    fund = await get_fund(db, fund_id)
    if fund.kind == "advance":
        raise ConflictError("Chọn quỹ tiền mặt hoặc tài khoản để chi")
    data, day = row.payload or {}, paid_on or today()
    amount = row.amount or Decimal(0)
    if row.kind is ADVANCE:
        target = await get_fund(db, None, "advance")
        text = f"Tạm ứng cho {data['payee']}: {row.reason}"
        await move(db, staff, fund, target, amount, day, text, row.id)
        return
    await post(
        db,
        staff,
        category=data["category"],
        amount=amount,
        occurred_on=day,
        description=row.reason,
        fund=fund,
        counterparty=data["payee"],
        request_id=row.id,
    )


async def approve(
    db: AsyncSession, staff: StaffUser, request_id: uuid.UUID, body: RequestApprove
) -> ApprovalRequest:
    await lock_ledger(db)
    row = await get(db, staff, request_id)
    await approvals.decide(db, row, staff, ApprovalStatus.APPROVED, body.note)
    if row.kind is LEAVE:
        if body.fund_id is not None:
            raise ConflictError("Đơn nghỉ không có khoản chi")
        data = row.payload or {}
        employee = await _employee_of(db, row.requested_by)
        leave = EmployeeLeave(
            employee_id=employee.id,
            from_on=date.fromisoformat(data["from_on"]),
            to_on=date.fromisoformat(data["to_on"]),
            days=Decimal(data["days"]),
            kind=data["leave_kind"],
            request_id=row.id,
        )
        db.add(leave)
        await db.flush()
        await attendance.mark_leave(db, staff, employee, leave)
    elif body.fund_id is not None:
        await _pay(db, staff, row, body.fund_id, body.paid_on)
    await db.commit()
    return row


async def pay(
    db: AsyncSession, staff: StaffUser, request_id: uuid.UUID, body: PayFrom
) -> ApprovalRequest:
    await lock_ledger(db)
    row = await get(db, staff, request_id)
    await db.refresh(row, with_for_update=True)
    if row.kind is LEAVE or row.status is not ApprovalStatus.APPROVED:
        raise ConflictError("Chỉ chi được đề xuất tiền đã duyệt")
    await _pay(db, staff, row, body.fund_id, body.paid_on)
    await db.commit()
    return row
