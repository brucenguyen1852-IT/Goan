import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import AppError, ConflictError
from app.core.logging import log_event
from app.domains.approvals.constants import ApprovalKind
from app.domains.approvals.models import ApprovalRequest
from app.domains.company.constants import CATEGORIES, EXPENSE, SALARY, SYSTEM_ONLY
from app.domains.company.flows import flows
from app.domains.company.ledger import (
    FIRST_DAY,
    closed_after,
    fund_balances,
    live,
    lock_ledger,
    logger,
    month_days,
    sync_entries,
    today,
)
from app.domains.company.models import (
    CompanyBankLine,
    CompanyEntry,
    CompanyFile,
    CompanyPeriodEvent,
    CompanyTaxYear,
    Payslip,
)
from app.domains.company.schemas import (
    PeriodDetail,
    PeriodOut,
    PeriodTotals,
    TaxYearIn,
    TaxYearOut,
)
from app.domains.company.service import profit_lines
from app.domains.iam import service as iam_service
from app.domains.iam.models import StaffUser
from app.domains.payments.models import BankTransfer


def no_file() -> tuple[ColumnElement[bool], ...]:
    attached = select(CompanyFile.owner_id).where(CompanyFile.removed_at.is_(None))
    return (
        live,
        CompanyEntry.adjusts_id.is_(None),
        CompanyEntry.category.in_(
            [c for c, (way, _) in CATEGORIES.items() if way == EXPENSE and c != SALARY]
        ),
        CompanyEntry.category.not_in(SYSTEM_ONLY),
        CompanyEntry.id.not_in(attached.where(CompanyFile.owner_kind == "entry")),
        or_(
            CompanyEntry.request_id.is_(None),
            CompanyEntry.request_id.not_in(
                select(ApprovalRequest.id).where(
                    ApprovalRequest.kind.in_((ApprovalKind.EXPENSE, ApprovalKind.PURCHASE)),
                    ApprovalRequest.id.in_(attached.where(CompanyFile.owner_kind == "request")),
                )
            ),
        ),
    )


async def _totals(db: AsyncSession, first: date, after: date) -> PeriodTotals:
    income, expense = profit_lines(await flows(db, first, after))
    came = sum((x.amount for x in income), Decimal(0))
    went = sum((x.amount for x in expense), Decimal(0))
    money = sum((await fund_balances(db, after)).values(), Decimal(0))
    return PeriodTotals(income=came, expense=went, profit=came - went, money=money)


async def _name(db: AsyncSession, staff_id: uuid.UUID | None) -> str | None:
    return (await iam_service.names(db, [staff_id])).get(staff_id) if staff_id else None


async def period_out(db: AsyncSession, period: str) -> PeriodOut:
    first, after = month_days(period)
    closed = first < await closed_after(db)
    event = await db.scalar(
        select(CompanyPeriodEvent)
        .where(CompanyPeriodEvent.period == period)
        .order_by(CompanyPeriodEvent.created_at.desc())
        .limit(1)
    )
    out = PeriodOut(period=period, closed=closed, now=await _totals(db, first, after))
    if closed and event is not None and event.action == "close":
        out.closed_at = event.created_at
        out.closed_by_name = await _name(db, event.by)
        out.snapshot = PeriodTotals.model_validate(event.snapshot)
        out.drift = out.snapshot != out.now
    return out


async def next_to_close(db: AsyncSession) -> date | None:
    month = today().replace(day=1)
    boundary = await closed_after(db)
    left = await earliest_movement(db, boundary, month) if boundary < month else None
    return left.replace(day=1) if left else None


async def list_periods(db: AsyncSession, year: int | None) -> list[PeriodOut]:
    waiting = await next_to_close(db)
    year = year or (waiting or today()).year
    out = [
        await period_out(db, f"{year}-{month:02d}")
        for month in range(1, 13)
        if date(year, month, 1) <= today()
    ]
    for row in out:
        row.is_next = waiting is not None and row.period == f"{waiting:%Y-%m}"
    return out


async def period_detail(db: AsyncSession, period: str) -> PeriodDetail:
    first, after = month_days(period)

    async def count(model: type, *where: ColumnElement[bool]) -> int:
        return await db.scalar(select(func.count()).select_from(model).where(*where)) or 0

    in_month = (CompanyEntry.occurred_on >= first, CompanyEntry.occurred_on < after)
    found = (
        (await count(CompanyEntry, *no_file(), *in_month), "khoản chi chưa có chứng từ"),
        (
            await count(
                BankTransfer, BankTransfer.matched.is_(False), BankTransfer.handled_at.is_(None)
            ),
            "khoản tiền về chưa khớp",
        ),
        (
            await count(
                Payslip, Payslip.period <= period, Payslip.entry_id.is_(None), Payslip.net > 0
            ),
            "phiếu lương chưa trả",
        ),
        (
            await count(
                CompanyBankLine,
                CompanyBankLine.occurred_on < after,
                CompanyBankLine.entry_id.is_(None),
                CompanyBankLine.ignored_reason.is_(None),
            ),
            "dòng sao kê chưa khớp với sổ",
        ),
    )
    warnings = [f"Còn {n} {what}" for n, what in found if n]
    if not (await tax_year(db, first.year)).confirmed:
        warnings.append(f"Phương pháp thuế năm {first.year} chưa hỏi kế toán")
    return PeriodDetail(**(await period_out(db, period)).model_dump(), warnings=warnings)


async def earliest_movement(db: AsyncSession, first: date, after: date) -> date | None:
    days = [m.day for m in (await flows(db, first, after))[:1]]
    entry = await db.scalar(
        select(func.min(CompanyEntry.occurred_on)).where(
            CompanyEntry.occurred_on >= first, CompanyEntry.occurred_on < after, live
        )
    )
    return min([*days, *([entry] if entry else [])], default=None)


async def close(db: AsyncSession, staff: StaffUser, period: str) -> PeriodDetail:
    first, after = month_days(period)
    if after > today():
        raise ConflictError("Hết tháng mới khoá sổ được")
    if first < FIRST_DAY:
        raise AppError(f"Sổ bắt đầu từ {FIRST_DAY:%m/%Y}")
    await lock_ledger(db)
    boundary = await closed_after(db)
    if first < boundary:
        raise ConflictError("Tháng này đã khoá sổ rồi")
    await sync_entries(db)
    left = await earliest_movement(db, boundary, first)
    if left is not None:
        raise ConflictError(f"Khoá tháng {left:%m/%Y} trước")
    totals = await _totals(db, first, after)
    db.add(
        CompanyPeriodEvent(
            id=uuid.uuid4(),
            period=period,
            action="close",
            by=staff.id,
            snapshot=totals.model_dump(mode="json"),
            created_at=datetime.now(timezone.utc),
        )
    )
    await db.commit()
    log_event(logger, "company_period_closed", period=period, by=str(staff.id))
    return await period_detail(db, period)


async def reopen(db: AsyncSession, staff: StaffUser, period: str, reason: str) -> PeriodDetail:
    await lock_ledger(db)
    boundary = await closed_after(db)
    if boundary == FIRST_DAY or period != f"{boundary - timedelta(days=1):%Y-%m}":
        raise ConflictError("Chỉ mở lại được tháng khoá gần nhất")
    db.add(
        CompanyPeriodEvent(
            id=uuid.uuid4(),
            period=period,
            action="reopen",
            by=staff.id,
            reason=reason,
            created_at=datetime.now(timezone.utc),
        )
    )
    await db.commit()
    log_event(logger, "company_period_reopened", period=period, by=str(staff.id))
    return await period_detail(db, period)


async def tax_year(db: AsyncSession, year: int) -> TaxYearOut:
    row = await db.scalar(
        select(CompanyTaxYear)
        .where(CompanyTaxYear.year <= year)
        .order_by(CompanyTaxYear.year.desc())
        .limit(1)
    )
    if row is None:
        return TaxYearOut(
            year=year,
            confirmed=False,
            vat_method=settings.TAX_VAT_METHOD,
            cit_method=settings.TAX_CIT_METHOD,
            vat_percent=settings.TAX_VAT_PERCENT,
            cit_percent=settings.TAX_CIT_PERCENT,
            output_vat_rate=settings.TAX_OUTPUT_VAT_RATE,
            cit_rate=settings.TAX_CIT_RATE,
            revenue_basis=settings.TAX_REVENUE_BASIS,
        )
    fields = {k: getattr(row, k) for k in TaxYearIn.model_fields}
    if row.year != year:
        return TaxYearOut(year=year, confirmed=False, **fields)
    return TaxYearOut(
        year=year,
        confirmed=row.confirmed_at is not None,
        confirmed_at=row.confirmed_at,
        confirmed_by_name=await _name(db, row.confirmed_by),
        **fields,
    )


async def save_tax_year(
    db: AsyncSession, staff: StaffUser, year: int, body: TaxYearIn
) -> TaxYearOut:
    await lock_ledger(db)
    now = await tax_year(db, year)
    boundary = await closed_after(db)
    if boundary > date(year, 1, 1) and any(getattr(now, k) != v for k, v in body):
        last = min(boundary, date(year + 1, 1, 1)) - timedelta(days=1)
        raise ConflictError(
            f"Đã khoá sổ tới tháng {last:%m/%Y} nên không đổi được cách tính thuế năm {year}. "
            "Boss mở lại các tháng đã khoá của năm này trước"
        )
    row = await db.get(CompanyTaxYear, year) or CompanyTaxYear(year=year)
    for key, value in body.model_dump().items():
        setattr(row, key, value)
    row.confirmed_by, row.confirmed_at = staff.id, datetime.now(timezone.utc)
    db.add(row)
    await db.commit()
    return await tax_year(db, year)
