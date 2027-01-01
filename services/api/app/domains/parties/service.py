import hashlib
import logging
import secrets
import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import ColumnElement, Select, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.core.logging import log_event
from app.core.phone import InvalidPhoneError, normalize_phone
from app.core.timeutil import ensure_utc
from app.domains.company import ledger
from app.domains.company.invoices import contains_text
from app.domains.iam.models import StaffUser
from app.domains.loyalty import service as loyalty
from app.domains.loyalty.models import RiderOrder
from app.domains.parties.models import Party, digits_of
from app.domains.parties.schemas import OpsPartyEdit, OpsPartyIn, PartyIn
from app.domains.promotions import service as promotions
from app.domains.promotions.models import Promotion, PromotionRedemption
from app.domains.trips.models import Trip
from app.domains.users.models import User

logger = logging.getLogger("goan.parties")

ZERO = Decimal("0")
Group = Literal["waiting", "live", "over"]
GROUPS: dict[str, tuple[str, ...]] = {
    "waiting": ("waiting",),
    "live": ("active", "upcoming", "spent"),
    "over": ("ended", "expired", "void"),
}


@dataclass
class View:
    party: Party
    order: RiderOrder
    promo: Promotion | None
    user: User | None = None
    state: str = ""
    used: Decimal = ZERO
    held: Decimal = ZERO
    trips: int = 0

    @property
    def paid(self) -> bool:
        return self.promo is not None

    @property
    def version(self) -> str:
        kept = [getattr(self.party, k) for k in OpsPartyIn.model_fields if k != "budget"]
        kept = [ensure_utc(x) if isinstance(x, datetime) else x for x in (*kept, self.budget)]
        return hashlib.sha256(repr([str(x) for x in kept]).encode()).hexdigest()

    @property
    def budget(self) -> Decimal:
        if self.promo is not None and self.promo.budget is not None:
            return self.promo.budget
        return self.order.amount

    @property
    def buyer(self) -> str:
        p = self.party
        return p.company_name or p.contact or (self.user.full_name if self.user else "") or ""


def _state() -> ColumnElement[str]:
    now = datetime.now(timezone.utc)
    last_day = ledger.day_start(ledger.today() - timedelta(days=settings.PARTY_VALID_DAYS))
    taken = (
        select(func.coalesce(func.sum(PromotionRedemption.discount_amount), 0))
        .where(
            PromotionRedemption.promotion_id == Promotion.id,
            PromotionRedemption.status.in_(promotions.ACTIVE_REDEMPTION),
        )
        .correlate(Promotion)
        .scalar_subquery()
    )
    return case(
        (Party.voided_at.is_not(None), "void"),
        (RiderOrder.promotion_id.is_(None) & (Party.event_at >= last_day), "waiting"),
        (RiderOrder.promotion_id.is_(None), "expired"),
        (Promotion.ends_at < now, "ended"),
        (taken >= Promotion.budget, "spent"),
        (Promotion.starts_at > now, "upcoming"),
        else_="active",
    ).label("state")


def _joined(*columns: Any) -> Select[Any]:
    return (
        select(*columns)
        .select_from(Party)
        .join(RiderOrder, RiderOrder.id == Party.order_id)
        .outerjoin(Promotion, Promotion.id == RiderOrder.promotion_id)
        .outerjoin(User, User.id == RiderOrder.user_id)
    )


def window(event_at: datetime) -> tuple[datetime, datetime]:
    day = ledger.local_date(event_at)
    return (
        ensure_utc(event_at) - timedelta(hours=settings.PARTY_OPEN_HOURS_BEFORE),
        ledger.day_start(day + timedelta(days=settings.PARTY_VALID_DAYS + 1))
        - timedelta(seconds=1),
    )


def check(
    body: PartyIn, *, kept_date: datetime | None = None, kept_budget: Decimal | None = None
) -> None:
    low, high = settings.PARTY_BUDGET_MIN, settings.PARTY_BUDGET_MAX
    if body.budget != kept_budget and not low <= body.budget <= high:
        raise AppError(f"Ngân sách từ {loyalty.dong(low)} tới {loyalty.dong(high)}")
    if body.cap not in settings.PARTY_CAPS:
        raise AppError("Chọn một trong các mức trả cho mỗi chuyến")
    if kept_date is not None and ensure_utc(kept_date) == ensure_utc(body.event_at):
        return
    day, today = ledger.local_date(body.event_at), ledger.today()
    if day < today:
        raise AppError("Ngày tiệc đã qua")
    if day > today + timedelta(days=settings.PARTY_BOOK_AHEAD_DAYS):
        raise AppError("Ngày tiệc xa quá, chọn trong vòng một năm tới")


async def _one(db: AsyncSession, *where: object, lock: bool = False) -> tuple[Party, RiderOrder]:
    stmt = select(Party, RiderOrder).join(RiderOrder, RiderOrder.id == Party.order_id)
    stmt = stmt.where(*where)  # type: ignore[arg-type]
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    row = (await db.execute(stmt)).tuples().one_or_none()
    if row is None:
        raise NotFoundError("Không tìm thấy gói tiệc này")
    return row


async def create(
    db: AsyncSession, body: PartyIn, *, user: User | None = None, staff: StaffUser | None = None
) -> uuid.UUID:
    if user is not None and not loyalty.store_open():
        raise ConflictError("GoAn chưa mở bán gói tiệc trên app")
    check(body)
    if user is not None:
        await db.execute(select(User.id).where(User.id == user.id).with_for_update())
        unpaid = await db.scalar(
            _joined(func.count()).where(
                RiderOrder.user_id == user.id,
                RiderOrder.promotion_id.is_(None),
                Party.voided_at.is_(None),
                Party.event_at >= ledger.day_start(ledger.today()),
            )
        )
        if (unpaid or 0) >= settings.PARTY_UNPAID_MAX:
            raise ConflictError(
                f"Bạn đang có {unpaid} gói chưa trả tiền. Trả hoặc bỏ bớt rồi tạo gói mới nhé"
            )
    order = RiderOrder(
        id=uuid.uuid4(),
        user_id=user.id if user else None,
        kind=loyalty.PARTY,
        amount=body.budget,
        code="MH" + loyalty.random_code(6),
    )
    db.add(order)
    await db.flush()
    party = Party(
        id=uuid.uuid4(),
        order_id=order.id,
        token=secrets.token_urlsafe(16),
        created_by=staff.id if staff else None,
        **body.model_dump(exclude={"budget"}),
    )
    db.add(party)
    await db.commit()
    log_event(logger, "party_created", party_id=str(party.id), amount=str(order.amount))
    return party.id


async def voucher_for(db: AsyncSession, order: RiderOrder, now: datetime) -> Promotion | None:
    party = await db.scalar(select(Party).where(Party.order_id == order.id))
    if party is None or party.voided_at is not None:
        return None
    starts, ends = window(party.event_at)
    if ends <= now:
        return None
    return Promotion(
        code="TIEC" + loyalty.random_code(6),
        kind=promotions.PARTY,
        title=party.event_name,
        description=f"Mỗi khách {settings.PARTY_TRIPS_PER_GUEST} chuyến.",
        amount_off=party.cap,
        budget=order.amount,
        per_user_limit=settings.PARTY_TRIPS_PER_GUEST,
        starts_at=starts,
        ends_at=ends,
    )


async def views(
    db: AsyncSession, *where: object, limit: int | None = None, offset: int = 0
) -> list[View]:
    rows = (
        await db.execute(
            _joined(Party, RiderOrder, Promotion, User, _state())
            .where(*where)  # type: ignore[arg-type]
            .order_by(Party.created_at.desc(), Party.id)
            .limit(limit)
            .offset(offset)
        )
    ).tuples()
    out = [View(*row) for row in rows]
    ids = [v.promo.id for v in out if v.promo is not None]
    sums: dict[uuid.UUID, dict[str, tuple[Decimal, int]]] = defaultdict(dict)
    if ids:
        spent = await db.execute(
            select(
                PromotionRedemption.promotion_id,
                PromotionRedemption.status,
                func.sum(PromotionRedemption.discount_amount),
                func.count(),
            )
            .where(
                PromotionRedemption.promotion_id.in_(ids),
                PromotionRedemption.status.in_(promotions.ACTIVE_REDEMPTION),
            )
            .group_by(PromotionRedemption.promotion_id, PromotionRedemption.status)
        )
        for promo_id, status, total, n in spent.tuples():
            sums[promo_id][status] = (Decimal(total), n)
    for v in out:
        if v.promo is not None:
            v.used, v.trips = sums[v.promo.id].get("applied", (ZERO, 0))
            v.held = sums[v.promo.id].get("reserved", (ZERO, 0))[0]
    return out


def _matches(q: str, *, sqlite: bool) -> ColumnElement[bool]:
    code = "".join(q.split()).upper().removeprefix("GOAN")
    names = (Party.event_name, Party.company_name, Party.contact, User.full_name)
    tests = contains_text(q, (*names, Party.tax_code), sqlite=sqlite)
    if code:
        tests += [
            RiderOrder.code.startswith(code, autoescape=True),
            Promotion.code.startswith(code, autoescape=True),
        ]
    try:
        phone = normalize_phone(q)
        tests += [
            User.phone == phone,
            digits_of(Party.phone).in_((phone, f"84{phone[1:]}")),
        ]
    except InvalidPhoneError:
        pass
    return or_(*tests)


async def find(
    db: AsyncSession, group: Group | None, q: str, limit: int, offset: int
) -> tuple[list[View], int, dict[str, int]]:
    where = [_matches(q, sqlite=db.get_bind().dialect.name == "sqlite")] if q.strip() else []
    seen = _joined(_state()).where(*where).subquery()
    counted = await db.execute(select(seen.c.state, func.count()).group_by(seen.c.state))
    counts = dict.fromkeys((s for states in GROUPS.values() for s in states), 0)
    counts |= dict(counted.tuples().all())
    wanted = GROUPS[group] if group else tuple(counts)
    rows = await views(db, *where, _state().in_(wanted), limit=limit, offset=offset)
    return rows, sum(counts[s] for s in wanted), counts


async def view(db: AsyncSession, *where: object) -> View:
    found = await views(db, *where, limit=1)
    if not found:
        raise NotFoundError("Không tìm thấy gói tiệc này")
    return found[0]


async def rides(db: AsyncSession, promo: Promotion | None) -> list[tuple[datetime | None, Decimal]]:
    if promo is None:
        return []
    rows = await db.execute(
        select(Trip.completed_at, PromotionRedemption.discount_amount)
        .join(Trip, Trip.id == PromotionRedemption.trip_id)
        .where(
            PromotionRedemption.promotion_id == promo.id, PromotionRedemption.status == "applied"
        )
        .order_by(Trip.completed_at.desc())
        .limit(200)
    )
    return list(rows.tuples())


async def by_token(db: AsyncSession, token: str) -> View | None:
    found = await views(db, Party.token == token, limit=1)
    return found[0] if found and found[0].state in GROUPS["live"] else None


async def edit(db: AsyncSession, party_id: uuid.UUID, body: OpsPartyEdit) -> None:
    party, order = await _one(db, Party.id == party_id, lock=True)
    if party.voided_at is not None:
        raise ConflictError("Gói tiệc này đã huỷ")
    promo = await promotions.lock_promotion(db, order.promotion_id) if order.promotion_id else None
    if body.seen != View(party, order, promo).version:
        raise ConflictError("Người khác vừa sửa gói này. Xem lại bản mới rồi làm tiếp")
    if promo is None:
        check(body, kept_date=party.event_at)
        order.amount = body.budget
    else:
        check(body, kept_date=party.event_at, kept_budget=promo.budget)
        taken = await promotions.budget_used(db, promo.id)
        if body.budget < taken:
            raise ConflictError(
                f"Khách đã dùng {loyalty.dong(taken)}, không hạ ngân sách xuống dưới số này"
            )
        if body.budget != promo.budget:
            raise ConflictError(
                "Tiền đã nhận rồi. Muốn bớt thì nhờ Kế toán hoàn phần chưa dùng, "
                "muốn thêm thì tạo gói mới"
            )
        if body.cap != party.cap and await promotions.used_count(db, promo.id):
            raise ConflictError("Đã có khách đi, không đổi mức trả cho mỗi chuyến được nữa")
        promo.title, promo.amount_off = body.event_name, body.cap
        promo.starts_at, promo.ends_at = window(body.event_at)
    for key, value in body.model_dump(exclude={"budget", "seen"}).items():
        setattr(party, key, value)
    await db.commit()


async def void(
    db: AsyncSession, party_id: uuid.UUID, *where: object, staff: StaffUser | None = None
) -> None:
    party, order = await _one(db, Party.id == party_id, *where, lock=True)
    if party.voided_at is not None:
        return
    if order.promotion_id is not None:
        if await promotions.used_count(db, order.promotion_id):
            raise ConflictError("Đã có khách đi bằng gói này, không huỷ được")
        raise ConflictError("Tiền đã nhận. Kế toán hoàn hết tiền thì gói tự huỷ")
    order.status = "cancelled"
    party.voided_at = datetime.now(timezone.utc)
    party.voided_by = staff.id if staff else None
    await db.commit()
    log_event(logger, "party_voided", party_id=str(party.id), by_staff=staff is not None)


def _moment(day: date) -> datetime:
    end = ledger.day_start(day + timedelta(days=1)) - timedelta(seconds=1)
    return min(datetime.now(timezone.utc), end)


async def _buyer(db: AsyncSession, party: Party, order: RiderOrder) -> str:
    user = await db.get(User, order.user_id) if order.user_id else None
    return View(party, order, None, user).buyer or "khách"


async def take_money(
    db: AsyncSession,
    staff: StaffUser,
    party_id: uuid.UUID,
    amount: Decimal,
    fund_id: uuid.UUID | None,
    paid_on: date | None,
) -> RiderOrder:
    await ledger.lock_ledger(db)
    party, order = await _one(db, Party.id == party_id)
    fund = await ledger.get_fund(db, fund_id, "cash")
    if fund.kind == "bank" and fund.is_default and settings.BANK_WEBHOOK_KEY:
        raise ConflictError(
            f"Tiền vào {fund.name} tự khớp theo mã. Chưa khớp thì vào Công nợ tài xế, "
            f"gắn mã {order.code}"
        )
    day = paid_on or ledger.today()
    if day < ledger.local_date(order.created_at):
        raise AppError("Ngày nhận tiền không được trước ngày tạo gói")
    paid = await loyalty.pay_order(db, order.code, amount)
    if paid is None:
        raise ConflictError("Gói đã nhận tiền, đã huỷ, hết hạn hoặc số tiền chưa đủ. Tải lại trang")
    if amount != paid.amount:
        raise ConflictError(f"Số tiền phải đúng {loyalty.dong(paid.amount)}")
    paid.paid_at = _moment(day)
    buyer = await _buyer(db, party, order)
    await ledger.post(
        db,
        staff,
        category="order_in",
        amount=paid.amount,
        occurred_on=day,
        description=f"{buyer} trả tiền gói tiệc {paid.code}",
        fund=fund,
        counterparty=buyer[:160],
        source_kind=ledger.ORDER,
        source_id=paid.id,
    )
    await db.commit()
    log_event(logger, "party_paid_by_hand", party_id=str(party.id), by=str(staff.id))
    return paid


async def refund(
    db: AsyncSession,
    staff: StaffUser,
    party_id: uuid.UUID,
    amount: Decimal,
    fund_id: uuid.UUID | None,
    paid_on: date | None,
) -> None:
    await ledger.lock_ledger(db)
    party, order = await _one(db, Party.id == party_id, lock=True)
    if order.promotion_id is None or order.paid_at is None:
        raise ConflictError("Gói này chưa nhận tiền")
    promo = await promotions.lock_promotion(db, order.promotion_id)
    budget = promo.budget or ZERO
    taken = await promotions.budget_used(db, promo.id)
    if amount > budget - taken:
        raise ConflictError(f"Chỉ hoàn được phần chưa dùng, còn {loyalty.dong(budget - taken)}")
    day = paid_on or ledger.today()
    if day < ledger.local_date(order.paid_at):
        raise AppError("Ngày hoàn không được trước ngày nhận tiền")
    back = RiderOrder(
        id=uuid.uuid4(),
        kind=loyalty.PARTY_REFUND,
        amount=-amount,
        code="HT" + loyalty.random_code(6),
        status="paid",
        promotion_id=promo.id,
        paid_at=_moment(day),
    )
    db.add(back)
    promo.budget = budget - amount
    if promo.budget == 0:
        promo.is_active = False
        party.voided_at, party.voided_by = datetime.now(timezone.utc), staff.id
    buyer = await _buyer(db, party, order)
    await ledger.post(
        db,
        staff,
        category="order_refund",
        amount=amount,
        occurred_on=day,
        description=f"Hoàn tiền gói tiệc {order.code} cho {buyer}",
        fund=await ledger.get_fund(db, fund_id),
        counterparty=buyer[:160],
        source_kind=ledger.ORDER,
        source_id=back.id,
    )
    await db.commit()
    log_event(logger, "party_refunded", party_id=str(party.id), amount=str(amount))
