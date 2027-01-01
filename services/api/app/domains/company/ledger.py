import logging
import uuid
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import case, func, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.core.logging import log_event
from app.core.money import vnd
from app.core.timeutil import ensure_utc
from app.domains.approvals.constants import ApprovalKind, ApprovalStatus
from app.domains.approvals.models import ApprovalRequest
from app.domains.company.constants import CATEGORIES, INCOME, SALARY, SYSTEM_ONLY
from app.domains.company.models import (
    CompanyBankLine,
    CompanyEntry,
    CompanyFund,
    CompanyPeriodEvent,
    Payslip,
)
from app.domains.company.schemas import EntryIn, FundIn, FundTransferIn
from app.domains.iam import service as iam_service
from app.domains.iam.models import StaffUser
from app.domains.payments.models import BankTransfer

logger = logging.getLogger("goan.company")

FIRST_DAY = date(2020, 1, 1)
LEDGER_LOCK = 7_203_911
PAY = "company:payroll:pay"
CLOSING = "transfer_closed"
TRANSFER = "bank_transfer"
WALLET = "wallet_transaction"
ORDER = "rider_order"
PAYOUT = "payout_ticket"
SPLIT = "du-%-%"
HARD_KINDS = ("cash", "advance")

live = CompanyEntry.voided_at.is_(None)
signed = case(
    (
        CompanyEntry.category.in_([c for c, (way, _) in CATEGORIES.items() if way == INCOME]),
        CompanyEntry.amount,
    ),
    else_=-CompanyEntry.amount,
)


def today() -> date:
    return datetime.now(ZoneInfo(settings.LOCAL_TZ)).date()


def local_date(moment: datetime) -> date:
    return ensure_utc(moment).astimezone(ZoneInfo(settings.LOCAL_TZ)).date()


def month_days(period: str) -> tuple[date, date]:
    first = date.fromisoformat(f"{period}-01")
    return first, (first + timedelta(days=32)).replace(day=1)


def day_start(day: date) -> datetime:
    local = datetime.combine(day, time.min, tzinfo=ZoneInfo(settings.LOCAL_TZ))
    return local.astimezone(timezone.utc)


def month_instants(period: str) -> tuple[datetime, datetime]:
    first, after = month_days(period)
    return day_start(first), day_start(after)


def dong(amount: Decimal) -> str:
    return f"{vnd(amount):,}đ".replace(",", ".")


async def one_at_a_time(db: AsyncSession, key: int) -> None:
    if db.get_bind().dialect.name == "postgresql":
        await db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": key})


async def lock_ledger(db: AsyncSession) -> None:
    await one_at_a_time(db, LEDGER_LOCK)


async def _next_voucher_no(db: AsyncSession, category: str, day: date) -> str:
    prefix = f"{'PT' if CATEGORIES[category][0] == INCOME else 'PC'}{day:%y}-"
    last = await db.scalar(
        select(CompanyEntry.voucher_no)
        .where(CompanyEntry.voucher_no.startswith(prefix))
        .order_by(func.length(CompanyEntry.voucher_no).desc(), CompanyEntry.voucher_no.desc())
        .limit(1)
    )
    return f"{prefix}{int(last.removeprefix(prefix)) + 1 if last else 1:04d}"


async def closed_after(db: AsyncSession) -> date:
    rows = await db.execute(
        select(CompanyPeriodEvent.period, CompanyPeriodEvent.action).order_by(
            CompanyPeriodEvent.created_at
        )
    )
    last = dict(rows.tuples().all())
    closed = [period for period, action in last.items() if action == "close"]
    return month_days(max(closed))[1] if closed else FIRST_DAY


async def assert_open(db: AsyncSession, day: date) -> None:
    await lock_ledger(db)
    if FIRST_DAY <= day < await closed_after(db):
        raise ConflictError(f"Tháng {day:%m/%Y} đã khoá sổ, không ghi hay sửa được nữa")


def assert_past(day: date) -> None:
    if day > today():
        raise AppError("Ngày ghi sổ không được sau hôm nay")
    if day < FIRST_DAY:
        raise AppError(f"Ngày ghi sổ phải từ {FIRST_DAY:%d/%m/%Y} trở đi")


async def get_fund(db: AsyncSession, fund_id: uuid.UUID | None, kind: str = "bank") -> CompanyFund:
    if fund_id is None:
        wanted = CompanyFund.kind == kind
        if kind in ("cash", "bank"):
            wanted &= CompanyFund.is_default
        fund = await db.scalar(select(CompanyFund).where(wanted).limit(1))
    else:
        fund = await db.get(CompanyFund, fund_id)
    if fund is None:
        raise NotFoundError("Không tìm thấy quỹ này")
    return fund


async def fund_balances(db: AsyncSession, before: date | None = None) -> dict[uuid.UUID, Decimal]:
    stmt = select(CompanyEntry.fund_id, func.sum(signed)).where(live)
    if before is not None:
        stmt = stmt.where(CompanyEntry.occurred_on < before)
    rows = await db.execute(stmt.group_by(CompanyEntry.fund_id))
    return {fund: vnd(total) for fund, total in rows.tuples()}


async def advance_left(db: AsyncSession, request_id: uuid.UUID) -> Decimal:
    return vnd(
        await db.scalar(
            select(func.coalesce(func.sum(signed), 0))
            .join(CompanyFund, CompanyFund.id == CompanyEntry.fund_id)
            .where(live, CompanyFund.kind == "advance", CompanyEntry.request_id == request_id)
        )
        or 0
    )


async def _assert_covered(
    db: AsyncSession, fund: CompanyFund, day: date, request_id: uuid.UUID | None
) -> None:
    if fund.kind == "advance" and request_id and await advance_left(db, request_id) < 0:
        raise ConflictError("Số này lớn hơn tiền tạm ứng còn lại của đề xuất")
    if fund.kind not in HARD_KINDS:
        return
    rows = await db.execute(
        select(CompanyEntry.occurred_on, func.sum(signed))
        .where(live, CompanyEntry.fund_id == fund.id)
        .group_by(CompanyEntry.occurred_on)
        .order_by(CompanyEntry.occurred_on)
    )
    balance = Decimal(0)
    for on, change in rows.tuples():
        balance += change
        if on >= day and balance < 0:
            raise ConflictError(
                f"{fund.name} không đủ tiền: ngày {on:%d/%m/%Y} sẽ âm {dong(-balance)}"
            )


async def post(
    db: AsyncSession,
    staff: StaffUser | None,
    *,
    category: str,
    amount: Decimal,
    occurred_on: date,
    description: str,
    fund: CompanyFund,
    **extra: Any,
) -> CompanyEntry:
    assert_past(occurred_on)
    await assert_open(db, occurred_on)
    await db.refresh(fund)
    if fund.archived_at is not None:
        raise ConflictError(f"{fund.name} đã ngừng dùng. Chọn quỹ khác")
    if fund.kind == "advance" and extra.get("request_id") is None:
        raise AppError(f"{fund.name} chỉ dùng cho đề xuất tạm ứng. Chọn quỹ khác")
    row = CompanyEntry(
        id=uuid.uuid4(),
        voucher_no=await _next_voucher_no(db, category, occurred_on),
        category=category,
        amount=vnd(amount),
        occurred_on=occurred_on,
        description=description[:300],
        fund_id=fund.id,
        created_by=staff.id if staff else None,
        **extra,
    )
    db.add(row)
    await db.flush()
    if (CATEGORIES[category][0] == INCOME) != (row.amount > 0):
        await _assert_covered(db, fund, occurred_on, row.request_id)
    return row


async def record_entry(db: AsyncSession, staff: StaffUser, body: EntryIn) -> CompanyEntry:
    if body.category not in CATEGORIES:
        raise AppError("Loại thu chi không có trong danh mục")
    if body.category == SALARY:
        raise ConflictError("Tiền lương ghi từ mục Nhân viên và lương, không gõ tay ở đây")
    if body.category in SYSTEM_ONLY:
        raise ConflictError("Loại này do hệ thống tự ghi, không gõ tay")
    fund = await get_fund(db, body.fund_id)
    await _assert_advance(db, body.request_id, fund)
    if fund.kind == "advance" and CATEGORIES[body.category][0] == INCOME:
        raise AppError("Quỹ tạm ứng chỉ ghi khoản chi. Tiền thừa thì chuyển về quỹ khác")
    return await post(db, staff, fund=fund, **body.model_dump(exclude={"fund_id"}))


async def _assert_advance(
    db: AsyncSession, request_id: uuid.UUID | None, *funds: CompanyFund
) -> None:
    if not any(f.kind == "advance" for f in funds):
        if request_id is not None:
            raise AppError("Chỉ khoản chi từ tiền tạm ứng mới gắn với đề xuất")
        return
    request = await db.get(ApprovalRequest, request_id) if request_id else None
    if request is None or (request.kind, request.status) != (
        ApprovalKind.ADVANCE,
        ApprovalStatus.APPROVED,
    ):
        raise AppError("Tiền tạm ứng phải gắn với một đề xuất tạm ứng đã duyệt")


async def move(
    db: AsyncSession,
    staff: StaffUser,
    source: CompanyFund,
    target: CompanyFund,
    amount: Decimal,
    occurred_on: date,
    description: str,
    request_id: uuid.UUID | None = None,
) -> tuple[CompanyEntry, CompanyEntry]:
    if source.id == target.id:
        raise AppError("Hai quỹ phải khác nhau")
    pair = uuid.uuid4()
    out, back = [
        await post(
            db,
            staff,
            category=category,
            amount=amount,
            occurred_on=occurred_on,
            description=description,
            fund=fund,
            pair_id=pair,
            request_id=request_id,
        )
        for category, fund in (("transfer_out", source), ("transfer_in", target))
    ]
    return out, back


async def transfer(db: AsyncSession, staff: StaffUser, body: FundTransferIn) -> list[CompanyEntry]:
    source = await get_fund(db, body.from_fund_id)
    target = await get_fund(db, body.to_fund_id)
    if target.kind == "advance":
        raise ConflictError("Tạm ứng thêm thì tạo và duyệt một đề xuất mới")
    await _assert_advance(db, body.request_id, source)
    made = await move(
        db,
        staff,
        source,
        target,
        body.amount,
        body.occurred_on,
        body.description or f"Chuyển từ {source.name} sang {target.name}",
        body.request_id,
    )
    await db.commit()
    return list(made)


async def voidable(db: AsyncSession, rows: list[CompanyEntry]) -> set[uuid.UUID]:
    fixed = set(
        await db.scalars(
            select(CompanyEntry.adjusts_id).where(CompanyEntry.adjusts_id.in_([r.id for r in rows]))
        )
    )
    closings = set(
        await db.scalars(
            select(CompanyEntry.pair_id).where(
                CompanyEntry.source_kind == CLOSING, CompanyEntry.pair_id.is_not(None)
            )
        )
    )
    boundary = await closed_after(db)
    return {
        r.id
        for r in rows
        if r.voided_at is None
        and r.adjusts_id is None
        and r.id not in fixed
        and (
            r.occurred_on >= boundary
            if r.source_kind == CLOSING or r.pair_id in closings
            else r.category not in SYSTEM_ONLY or r.pair_id is not None
        )
    }


async def void_entry(
    db: AsyncSession, staff: StaffUser, entry_id: uuid.UUID, reason: str
) -> CompanyEntry:
    await lock_ledger(db)
    row = await db.scalar(
        select(CompanyEntry)
        .where(CompanyEntry.id == entry_id)
        .execution_options(populate_existing=True)
    )
    if row is None:
        raise NotFoundError("Không tìm thấy khoản này")
    rows = [row]
    if row.pair_id is not None:
        rows += await db.scalars(
            select(CompanyEntry).where(
                CompanyEntry.pair_id == row.pair_id, CompanyEntry.id != row.id
            )
        )
    ids = [r.id for r in rows]
    if row.voided_at is not None:
        raise ConflictError("Khoản này đã được huỷ rồi")
    if row.adjusts_id is not None:
        raise ConflictError("Phiếu điều chỉnh không huỷ được. Ghi lại khoản đúng là đủ")
    if await db.scalar(select(CompanyEntry.id).where(CompanyEntry.adjusts_id.in_(ids)).limit(1)):
        raise ConflictError("Khoản này đã có phiếu điều chỉnh rồi")
    closing = next((r for r in rows if r.source_kind == CLOSING), None)
    if row.category in SYSTEM_ONLY and row.pair_id is None and closing is None:
        raise ConflictError(
            "Khoản này do hệ thống ghi theo ví, công nợ, hoa hồng nên không huỷ tay"
        )
    slip = await db.scalar(select(Payslip).where(Payslip.entry_id == entry_id).with_for_update())
    if slip is not None:
        iam_service.assert_permission(staff, PAY)
    locked = row.occurred_on < await closed_after(db)
    if locked and closing is not None:
        raise ConflictError("Tháng của khoản này đã khoá. Mở lại tháng đó rồi mới huỷ được")

    if locked:
        pair = uuid.uuid4() if row.pair_id else None
        for r in rows:
            await post(
                db,
                staff,
                category=r.category,
                amount=-r.amount,
                occurred_on=today(),
                description=f"Điều chỉnh giảm phiếu {r.voucher_no}: {reason}",
                fund=await db.get_one(CompanyFund, r.fund_id),
                counterparty=r.counterparty,
                channel=r.channel,
                vat_rate=r.vat_rate,
                vat_amount=-r.vat_amount if r.vat_amount is not None else None,
                bill_id=r.bill_id,
                request_id=r.request_id,
                pair_id=pair,
                adjusts_id=r.id,
            )
    else:
        for r in rows:
            r.voided_at, r.voided_by = datetime.now(timezone.utc), staff.id
            r.void_reason = reason
        await db.flush()
        for r in rows:
            fund = await db.get_one(CompanyFund, r.fund_id)
            if fund.archived_at is not None:
                raise ConflictError(f"{fund.name} đã ngừng dùng. Dùng lại quỹ này rồi mới huỷ được")
            if (CATEGORIES[r.category][0] == INCOME) == (r.amount > 0):
                await _assert_covered(db, fund, r.occurred_on, r.request_id)
    if slip is not None:
        slip.entry_id = None
    if closing is not None:
        await db.execute(
            update(BankTransfer)
            .where(BankTransfer.id == closing.source_id)
            .values(handled_at=None, handled_by=None, handled_note=None)
        )
        closing.source_kind = closing.source_id = None
    await db.execute(
        update(CompanyBankLine).where(CompanyBankLine.entry_id.in_(ids)).values(entry_id=None)
    )
    await db.commit()
    log_event(logger, "company_entry_voided", id=str(row.id), by=str(staff.id), adjusted=locked)
    return row


async def save_fund(
    db: AsyncSession, body: FundIn, fund_id: uuid.UUID | None = None
) -> CompanyFund:
    await lock_ledger(db)
    if fund_id is None:
        fund = CompanyFund(id=uuid.uuid4(), kind=body.kind, name=body.name)
        db.add(fund)
    else:
        fund = await get_fund(db, fund_id)
        if fund.kind != body.kind:
            raise ConflictError("Không đổi được loại quỹ. Tạo quỹ mới rồi chuyển tiền sang")
    if fund.is_default and (body.archived or not body.is_default):
        raise ConflictError("Chọn quỹ khác làm mặc định trước")
    if body.is_default and (body.archived or body.kind not in ("cash", "bank")):
        raise ConflictError("Quỹ mặc định phải là tiền mặt hoặc tài khoản đang dùng")
    if body.archived and (await fund_balances(db)).get(fund.id, 0) != 0:
        raise ConflictError("Quỹ còn số dư. Chuyển hết tiền sang quỹ khác rồi mới ngừng dùng")
    if body.is_default and not fund.is_default:
        await db.execute(
            update(CompanyFund).where(CompanyFund.kind == body.kind).values(is_default=False)
        )
    fund.name, fund.bank_bin, fund.account_no = body.name, body.bank_bin, body.account_no
    fund.is_default = body.is_default
    fund.archived_at = (fund.archived_at or datetime.now(timezone.utc)) if body.archived else None
    await db.commit()
    await db.refresh(fund)
    return fund


async def sync_entries(db: AsyncSession) -> int:
    booked = (
        select(CompanyEntry.id)
        .where(CompanyEntry.source_kind == TRANSFER, CompanyEntry.source_id == BankTransfer.id)
        .exists()
    )
    is_split = BankTransfer.provider_ref.like(SPLIT)
    if not await db.scalar(select(BankTransfer.id).where(~booked, ~is_split).limit(1)):
        return 0
    await lock_ledger(db)
    rows = list(
        await db.execute(
            select(
                BankTransfer.id,
                BankTransfer.provider_ref,
                BankTransfer.amount,
                BankTransfer.content,
                BankTransfer.created_at,
                BankTransfer.driver_id,
                BankTransfer.order_id,
            )
            .where(or_(~booked, is_split))
            .order_by(BankTransfer.created_at)
        )
    )
    splits: dict[str, Decimal] = {}
    whole = []
    for r in rows:
        parts = r.provider_ref.split("-")
        if parts[0] == "du" and len(parts) == 3:
            splits[parts[1]] = splits.get(parts[1], Decimal(0)) + r.amount
        else:
            whole.append(r)
    fund, boundary = await get_fund(db, None), await closed_after(db)
    for r in whole:
        day = local_date(r.created_at)
        owner = (
            "Tài xế nộp công nợ"
            if r.driver_id
            else "Khách mua thẻ quà, hội viên, gói tiệc"
            if r.order_id
            else "Tiền về chưa rõ của ai"
        )
        late = f", tiền về ngày {day:%d/%m/%Y}" if day < boundary else ""
        await post(
            db,
            None,
            category="bank_in",
            amount=r.amount + splits.get(r.id.hex, Decimal(0)),
            occurred_on=max(day, boundary),
            description=f"{owner}{late}: {r.content}",
            fund=fund,
            source_kind=TRANSFER,
            source_id=r.id,
        )
    return len(whole)


async def sync(db: AsyncSession) -> int:
    made = await sync_entries(db)
    if made:
        await db.commit()
    return made


async def close_transfer(
    db: AsyncSession,
    staff: StaffUser,
    row: BankTransfer,
    *,
    returned: bool,
    category: str,
    note: str,
    fund_id: uuid.UUID | None,
    paid_on: date | None,
) -> None:
    await sync_entries(db)
    day = paid_on or today()
    if day < local_date(row.created_at):
        raise AppError("Ngày xử lý không được trước ngày tiền về")
    fund = await get_fund(db, fund_id)
    source = {"source_kind": CLOSING, "source_id": row.id}
    if returned:
        await post(
            db,
            staff,
            category="bank_refund",
            amount=row.amount,
            occurred_on=day,
            description=f"Trả lại tiền chuyển nhầm: {note}",
            fund=fund,
            **source,
        )
        return
    pair = uuid.uuid4()
    label = CATEGORIES[category][1]
    await post(
        db,
        staff,
        category=category,
        amount=row.amount,
        occurred_on=day,
        description=f"{label} từ tiền về chưa khớp: {note}",
        fund=fund,
        pair_id=pair,
        **source,
    )
    await post(
        db,
        staff,
        category="bank_in",
        amount=-row.amount,
        occurred_on=day,
        description=f"Chuyển tiền về chưa khớp sang mục {label}: {note}",
        fund=fund,
        pair_id=pair,
    )
