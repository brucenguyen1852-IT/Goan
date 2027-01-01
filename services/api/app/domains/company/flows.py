from collections.abc import Collection
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import ColumnElement, Date, cast, func, literal_column, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from app.config import settings
from app.core.constants import (
    SETTLED_TRIP_STATUSES,
    EscrowTransactionType,
    WalletTransactionType,
)
from app.core.money import vnd
from app.domains.company.constants import CATEGORIES, INCOME, NOT_PROFIT
from app.domains.company.ledger import day_start, live
from app.domains.company.models import CompanyBill, CompanyEntry
from app.domains.escrow.models import EscrowTransaction
from app.domains.loyalty.models import RiderOrder
from app.domains.partners.models import PartnerCommission
from app.domains.payments.models import WalletTransaction
from app.domains.trips.models import Trip


@dataclass
class Move:
    day: date
    no: str
    text: str
    code: str
    income: bool
    amount: Decimal
    vat: Decimal | None = None
    sale: bool = False


def local_day(db: AsyncSession, at: InstrumentedAttribute[Any]) -> ColumnElement[date]:
    if db.get_bind().dialect.name == "postgresql":
        return cast(func.timezone(literal_column(f"'{settings.LOCAL_TZ}'"), at), Date)
    return func.date(at, "+7 hours", type_=Date)


async def _by_day(
    db: AsyncSession,
    at: InstrumentedAttribute[Any],
    first: date,
    after: date,
    values: tuple[Any, ...],
    *where: ColumnElement[bool],
) -> list[tuple[date, int, list[Decimal]]]:
    day = local_day(db, at).label("on_day")
    rows = await db.execute(
        select(day, func.count(), *(func.coalesce(func.sum(v), 0) for v in values))
        .where(at >= day_start(first), at < day_start(after), *where)
        .group_by("on_day")
        .order_by("on_day")
    )
    return [(r[0], r[1], [vnd(x) for x in r[2:]]) for r in rows]


async def flows(
    db: AsyncSession, first: date, after: date, fare_years: Collection[int] = ()
) -> list[Move]:
    out: list[Move] = []

    def add(day: date, prefix: str, text: str, code: str, income: bool, amount: Decimal) -> None:
        if amount:
            sale = code in ("commission", "fare", "discounts", "orders")
            no = f"{prefix}-{day:%d%m%y}"
            out.append(Move(day, no, text, code, income, amount, sale=sale))

    trips = await _by_day(
        db,
        Trip.completed_at,
        first,
        after,
        (Trip.final_fare, Trip.platform_commission, Trip.driver_payout, Trip.discount_amount),
        Trip.status.in_(SETTLED_TRIP_STATUSES),
    )
    for day, n, (fare, commission, share, discount) in trips:
        text = f"Bảng kê chuyến ngày {day:%d/%m/%Y}, {n} chuyến"
        if day.year in fare_years:
            add(day, "BK", text, "fare", True, fare)
            add(day, "BK", f"{text}: phần tài xế hưởng", "driver_share", False, share)
        else:
            add(day, "BK", text, "commission", True, commission)
        add(
            day,
            "BK",
            f"Voucher, gói tiệc trả thay khách ngày {day:%d/%m/%Y}",
            "discounts",
            True,
            -discount,
        )
    for year in fare_years:
        start, end = max(first, date(year, 1, 1)), min(after, date(year + 1, 1, 1))
        for day, n, (fee,) in await _by_day(
            db, Trip.cancelled_at, start, end, (Trip.cancellation_fee,), Trip.cancellation_fee > 0
        ):
            text = f"Phí huỷ chuyến ngày {day:%d/%m/%Y}, {n} chuyến"
            add(day, "PH", text, "fare", True, fee)
            add(day, "PH", f"{text}: trả tài xế", "driver_share", False, fee)
    for day, n, (total,) in await _by_day(
        db, RiderOrder.paid_at, first, after, (RiderOrder.amount,), RiderOrder.status == "paid"
    ):
        text = f"Bán thẻ quà, hội viên, gói tiệc ngày {day:%d/%m/%Y}, {n} đơn"
        add(day, "DH", text, "orders", True, total)
    for day, n, (total,) in await _by_day(
        db,
        EscrowTransaction.created_at,
        first,
        after,
        (EscrowTransaction.amount,),
        EscrowTransaction.type == EscrowTransactionType.PENALTY_DEDUCTION,
        EscrowTransaction.amount != 0,
    ):
        text = f"Phạt trừ vào ký quỹ tài xế ngày {day:%d/%m/%Y}, {n} lần"
        add(day, "PQ", text, "penalties", True, total)
    for day, n, (total,) in await _by_day(
        db, PartnerCommission.created_at, first, after, (PartnerCommission.amount,)
    ):
        text = f"Hoa hồng cho quán ngày {day:%d/%m/%Y}, {n} chuyến"
        add(day, "HH", text, "partner_commission", False, total)
    for day, n, (total,) in await _by_day(
        db,
        WalletTransaction.created_at,
        first,
        after,
        (WalletTransaction.amount,),
        WalletTransaction.type == WalletTransactionType.INCENTIVE,
    ):
        text = f"Thưởng tài xế ngày {day:%d/%m/%Y}, {n} khoản"
        add(day, "TH", text, "driver_bonus", False, total)

    entries = await db.scalars(
        select(CompanyEntry).where(
            live,
            CompanyEntry.bill_id.is_(None),
            CompanyEntry.category.not_in(NOT_PROFIT),
            CompanyEntry.occurred_on >= first,
            CompanyEntry.occurred_on < after,
        )
    )
    for e in entries:
        way = CATEGORIES[e.category][0] == INCOME
        taxed = way and bool(e.vat_amount)
        out.append(
            Move(
                e.occurred_on,
                e.voucher_no,
                e.description,
                e.category,
                way,
                e.amount,
                e.vat_amount,
                taxed,
            )
        )
    bills = await db.scalars(
        select(CompanyBill).where(
            CompanyBill.voided_at.is_(None),
            CompanyBill.issued_on >= first,
            CompanyBill.issued_on < after,
        )
    )
    for b in bills:
        income = b.direction == "receivable"
        out.append(
            Move(
                b.issued_on,
                b.invoice_no or "",
                f"{b.description}, {b.counterparty}",
                b.category,
                income,
                b.amount,
                b.vat_amount,
                income,
            )
        )
    return sorted(out, key=lambda m: (m.day, m.no))
