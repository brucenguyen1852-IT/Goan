import hashlib
import logging
import re
import uuid
from collections.abc import Iterable
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Annotated, Any, Literal, get_args
from zoneinfo import ZoneInfo

from pydantic import AfterValidator, BaseModel, Field, computed_field, model_validator
from sqlalchemy import ColumnElement, and_, case, func, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.config import settings
from app.core.constants import SETTLED_TRIP_STATUSES
from app.core.exceptions import AppError, ConflictError, NotFoundError, UnavailableError
from app.core.logging import log_event
from app.core.money import vnd
from app.core.timeutil import ensure_utc
from app.domains.company.books import ZERO, output_vat
from app.domains.company.flows import Move
from app.domains.company.ledger import (
    closed_after,
    dong,
    local_date,
    lock_ledger,
    month_days,
    month_instants,
    today,
)
from app.domains.company.models import CompanyBill, CompanyInvoice
from app.domains.company.periods import tax_year
from app.domains.company.schemas import (
    MAX_VND,
    PERIOD,
    BillInvoice,
    Dong,
    Line,
    Optional,
    TaxYearOut,
    Text,
    Vnd,
    _Row,
)
from app.domains.contracts.service import fold_name
from app.domains.iam import service as iam_service
from app.domains.iam.models import StaffUser
from app.domains.trips.models import Trip
from app.domains.users.erasure import is_erased
from app.domains.users.models import User
from app.integrations import einvoice

logger = logging.getLogger("goan.company")

STUCK = timedelta(minutes=3)
SURE_AFTER = timedelta(minutes=15)
EDITABLE = ("draft", "failed")
CONSUMER = "Bán cho người tiêu dùng"
RATES = (0, 5, 8, 10)
NO_TAX_LINE = -2
REFERENCE_MAX = 225
NOTE_MAX = 500
REASON_MAX = 255
PHONE_DIGITS = 15
SELLER_EMAIL_MAX = 50
EMAIL = re.compile(
    r"[_A-Za-z0-9+-]+(\.[_A-Za-z0-9-]+)*@[A-Za-z0-9-]+(\.[A-Za-z0-9]+)*\.[A-Za-z]{2,}"
)
AMOUNT = re.compile(r"([0-9]{1,12}|[0-9]{1,3}([.,][0-9]{3}){1,3})\s*đ?")
ACCENTED = {
    c: plain
    for c in map(chr, (*range(0xC0, 0x250), *range(0x1EA0, 0x1F00)))
    if len(plain := fold_name(c)) == 1 and plain != c
}
MARKS = "".join(map(chr, range(0x300, 0x370)))
WAYS = {"adjust": ("5", "Điều chỉnh"), "replace": ("3", "Thay thế")}

State = Literal["draft", "sending", "issued", "failed", "unsure", "adjusted", "replaced"]
Way = Literal["adjust", "replace"]
GROUPS: dict[str, tuple[str, ...]] = {
    "draft": ("draft", "failed"),
    "issued": ("issued", "adjusted", "replaced"),
}
CONTENT = (
    "kind",
    "increase",
    "original_id",
    "buyer_name",
    "buyer_company",
    "buyer_tax_code",
    "buyer_address",
    "buyer_email",
    "buyer_phone",
    "lines",
    "amount",
    "vat_amount",
    "total",
    "paid",
    "note",
    "bill_id",
    "agreement_name",
    "agreement_on",
)
SENDING = (
    "sent_at",
    "sent_by",
    "ended_at",
    "maybe_sent",
    "template_code",
    "series",
    "settled_by",
    "settled_at",
    "settled_reason",
)


def _plain(value: Decimal) -> Decimal:
    return Decimal(f"{value.normalize():f}")


def _digits(value: str) -> str:
    return re.sub(r"[^0-9]", "", value)


def _phone(value: str | None) -> str | None:
    if value and not (
        re.fullmatch(r"\+?[0-9 .()-]{8,19}", value) and 8 <= len(_digits(value)) <= PHONE_DIGITS
    ):
        raise ValueError("Số điện thoại người mua phải có 8 đến 15 chữ số")
    return value


def _email(value: str | None) -> str | None:
    if value and not (len(value) <= 160 and EMAIL.fullmatch(value)):
        raise ValueError("Email người mua chưa đúng, xem lại giúp nhé")
    return value


class InvoiceLine(BaseModel):
    name: Line = Field(min_length=1, max_length=500)
    unit: Line = Field(default="lần", min_length=1, max_length=50)
    quantity: Annotated[
        Decimal, Field(gt=0, le=1_000_000, decimal_places=3), AfterValidator(_plain)
    ]
    price: Annotated[Vnd, AfterValidator(vnd)]
    vat_rate: Literal[0, 5, 8, 10] | None = None

    @property
    def amount(self) -> Decimal:
        return vnd(self.quantity * self.price)


class InvoiceIn(BaseModel):
    buyer_name: Optional = Field(default=None, max_length=200)
    buyer_company: Optional = Field(default=None, max_length=300)
    buyer_tax_code: Optional = Field(default=None, pattern=r"^\d{10}(-\d{3})?$|^\d{12}$")
    buyer_address: Optional = Field(default=None, max_length=300)
    buyer_email: Annotated[Optional, AfterValidator(_email)] = None
    buyer_phone: Annotated[Optional, AfterValidator(_phone)] = None
    lines: list[InvoiceLine] = Field(min_length=1, max_length=50)
    paid: bool = False
    note: Optional = Field(default=None, max_length=300)
    bill_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _business(self) -> "InvoiceIn":
        if self.buyer_tax_code and not (self.buyer_company and self.buyer_address):
            raise ValueError("Có mã số thuế thì phải ghi tên và địa chỉ công ty")
        return self


class InvoiceEdit(InvoiceIn):
    seen: str = Field(max_length=64, description="`version` của bản đang mở để sửa")


class InvoiceFix(BaseModel):
    way: Way
    increase: bool | None = Field(default=None, description="Điều chỉnh tăng hay giảm")
    lines: list[InvoiceLine] | None = Field(
        default=None, min_length=1, max_length=50, description="Điều chỉnh: chỉ ghi phần chênh lệch"
    )
    agreement_name: Optional = Field(default=None, max_length=200)
    agreement_on: date | None = None
    reason: Text = Field(min_length=3, max_length=REFERENCE_MAX)

    @model_validator(mode="after")
    def _whole(self) -> "InvoiceFix":
        if self.way == "adjust" and (self.increase is None or not self.lines):
            raise ValueError("Điều chỉnh thì chọn tăng hay giảm và ghi phần chênh lệch")
        if (self.agreement_name is None) != (self.agreement_on is None):
            raise ValueError("Văn bản thoả thuận cần cả tên và ngày")
        if self.agreement_on and self.agreement_on > today():
            raise ValueError("Ngày của văn bản thoả thuận không được sau hôm nay")
        return self


class InvoiceSend(BaseModel):
    seen: str = Field(max_length=64, description="`version` của bản người bấm đang nhìn thấy")


class InvoiceSettle(BaseModel):
    invoice_no: Optional = Field(
        default=None,
        max_length=60,
        description="Số đọc trên trang S-Invoice, trống là ở đó không có hoá đơn này",
    )
    reason: Text = Field(min_length=5, max_length=300)


class CommissionIn(BaseModel):
    period: str = Field(pattern=PERIOD)


class CommissionOut(BaseModel):
    made: int
    skipped: int = Field(description="Tài xế không có phí hoặc đã có bản của tháng này")


class InvoiceStatus(BaseModel):
    on: bool
    provider: str = "S-Invoice"
    template: str
    series: str
    form: Literal["1", "2"] = Field(description="Mẫu số mà cách tính thuế GTGT năm nay đòi hỏi")
    missing: list[str] = Field(description="Còn thiếu gì thì chưa gửi được; trống là gửi được")


class InvoiceLineOut(BaseModel):
    name: str
    unit: str
    quantity: Decimal
    price: Dong
    vat_rate: int | None


class Correction(BaseModel):
    id: uuid.UUID
    kind: Way
    invoice_no: str | None
    state: State


class InvoiceOut(_Row):
    status: Literal["draft", "sending", "issued", "failed", "unsure"]
    state: State = "draft"
    kind: Literal["original", "adjust", "replace"]
    original_id: uuid.UUID | None
    original_no: str | None = None
    increase: bool | None
    text: str | None = Field(
        default=None, description="Dòng ghi chú in trên hoá đơn điều chỉnh, thay thế, gồm cả lý do"
    )
    buyer_name: str | None
    buyer_company: str | None
    buyer_tax_code: str | None
    buyer_address: str | None
    buyer_email: str | None
    buyer_phone: str | None
    buyer_user_id: uuid.UUID | None
    lines: list[InvoiceLineOut]
    amount: Dong = Field(description="Tiền trước thuế")
    vat_amount: Dong
    total: Dong
    paid: bool
    note: str | None
    bill_id: uuid.UUID | None
    source_key: str | None
    agreement_name: str | None
    agreement_on: date | None
    transaction_uuid: uuid.UUID
    template_code: str | None
    series: str | None
    invoice_no: str | None
    reservation_code: str | None
    tax_code_given: str | None
    issued_at: datetime | None
    sent_at: datetime | None
    error: str | None
    accepted: bool = Field(description="S-Invoice đã nhận nhưng chưa trả số")
    maybe_sent: bool = Field(exclude=True)
    version: str = Field(default="", description="Dấu của nội dung, gửi lại ở `seen` khi sửa, gửi")
    created_by: uuid.UUID | None
    created_by_name: str | None = None
    sent_by: uuid.UUID | None
    sent_by_name: str | None = None
    settled_by: uuid.UUID | None
    settled_by_name: str | None = None
    settled_at: datetime | None
    settled_reason: str | None
    updated_at: datetime
    corrections: list[Correction] = []

    @computed_field(description="`failed` mà không sửa được là bản chỉ tra không ra")  # type: ignore[prop-decorator]
    @property
    def can_edit(self) -> bool:
        return self.status == "draft" or (self.status == "failed" and not self.maybe_sent)


class InvoiceList(BaseModel):
    items: list[InvoiceOut]
    total: int = Field(description="Số hoá đơn khớp bộ lọc, mọi trang cộng lại")
    counts: dict[str, int] = Field(description="Số hoá đơn từng trạng thái, chưa lọc `state`")


def now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def unclear() -> ColumnElement[bool]:
    return or_(
        CompanyInvoice.status == "unsure",
        and_(CompanyInvoice.status == "sending", CompanyInvoice.sent_at < now() - STUCK),
    )


def _state() -> ColumnElement[Any]:
    fix = aliased(CompanyInvoice)

    def fixed(way: str) -> ColumnElement[bool]:
        return (
            select(literal(1))
            .where(fix.original_id == CompanyInvoice.id, fix.kind == way, fix.status == "issued")
            .exists()
        )

    return case(
        (unclear(), "unsure"),
        (fixed("replace"), "replaced"),
        (fixed("adjust"), "adjusted"),
        else_=CompanyInvoice.status,
    ).label("state")


def _alive() -> ColumnElement[bool]:
    return or_(CompanyInvoice.status != "failed", CompanyInvoice.maybe_sent)


def version(row: CompanyInvoice) -> str:
    return hashlib.sha256(repr([getattr(row, k) for k in CONTENT]).encode()).hexdigest()


def _text(row: CompanyInvoice, original: CompanyInvoice) -> str:
    assert original.issued_at and original.template_code and original.series and original.invoice_no
    day = local_date(original.issued_at)
    parts = [
        f"{WAYS[row.kind][1]} cho hóa đơn Mẫu số {original.template_code[0]} "
        f"ký hiệu {original.series} số {original.invoice_no.removeprefix(original.series)} "
        f"ngày {day:%d} tháng {day:%m} năm {day.year}"
    ]
    if row.agreement_name and row.agreement_on:
        parts.append(f"Theo {row.agreement_name} ngày {row.agreement_on:%d/%m/%Y}")
    if row.note:
        parts.append(f"Lý do: {row.note}")
    return ". ".join(parts)[:NOTE_MAX]


async def _outs(db: AsyncSession, rows: list[tuple[CompanyInvoice, Any]]) -> list[InvoiceOut]:
    originals = {
        r.id: r
        for r in await db.scalars(
            select(CompanyInvoice).where(
                CompanyInvoice.id.in_([r.original_id for r, _ in rows if r.original_id])
            )
        )
    }
    names = await iam_service.names(
        db, [i for r, _ in rows for i in (r.created_by, r.sent_by, r.settled_by)]
    )
    out = {}
    for row, state in rows:
        item = InvoiceOut.model_validate(row)
        item.state, item.version = state, version(row)
        item.created_by_name = names.get(row.created_by) if row.created_by else None
        item.sent_by_name = names.get(row.sent_by) if row.sent_by else None
        item.settled_by_name = names.get(row.settled_by) if row.settled_by else None
        if row.original_id:
            original = originals[row.original_id]
            item.original_no = original.invoice_no
            item.text = _text(row, original) if original.invoice_no else None
        out[row.id] = item
    fixes = await db.execute(
        select(CompanyInvoice, _state())
        .where(CompanyInvoice.original_id.in_(out))
        .order_by(CompanyInvoice.created_at)
    )
    for fix, state in fixes.tuples():
        out[fix.original_id].corrections.append(
            Correction(id=fix.id, kind=fix.kind, invoice_no=fix.invoice_no, state=state)
        )
    return list(out.values())


async def one(db: AsyncSession, invoice_id: uuid.UUID) -> InvoiceOut:
    rows = await db.execute(
        select(CompanyInvoice, _state())
        .where(CompanyInvoice.id == invoice_id)
        .execution_options(populate_existing=True)
    )
    return (await _outs(db, list(rows.tuples())))[0]


async def of_bills(db: AsyncSession, ids: list[uuid.UUID]) -> dict[uuid.UUID, BillInvoice]:
    rows = await db.execute(
        select(CompanyInvoice.bill_id, CompanyInvoice.id, _state(), CompanyInvoice.invoice_no)
        .where(CompanyInvoice.bill_id.in_(ids), CompanyInvoice.kind != "adjust", _alive())
        .order_by(CompanyInvoice.status == "issued", CompanyInvoice.created_at)
    )
    return {
        bill: BillInvoice(id=i, state=state, invoice_no=number)
        for bill, i, state, number in rows.tuples()
        if bill is not None and state != "replaced"
    }


def contains_text(q: str, columns: Iterable[Any], *, sqlite: bool) -> list[ColumnElement[bool]]:
    def plain(column: Any) -> ColumnElement[Any]:
        if sqlite:
            return func.lower(column)
        swapped = "".join(ACCENTED), "".join(ACCENTED.values())
        return func.lower(func.translate(column, swapped[0] + MARKS, swapped[1]))

    wanted = q.strip().lower() if sqlite else fold_name(q)
    return [plain(column).contains(wanted, autoescape=True) for column in columns]


def _matches(q: str, *, sqlite: bool) -> ColumnElement[bool]:
    columns = (
        CompanyInvoice.buyer_name,
        CompanyInvoice.buyer_company,
        CompanyInvoice.buyer_tax_code,
        CompanyInvoice.invoice_no,
    )
    tests = contains_text(q, columns, sqlite=sqlite)
    if AMOUNT.fullmatch(q.strip().lower()):
        tests.append(CompanyInvoice.total == Decimal(_digits(q)))
    return or_(*tests)


async def find(
    db: AsyncSession, state: State | None, period: str | None, q: str, limit: int, offset: int
) -> InvoiceList:
    where: list[ColumnElement[bool]] = []
    if period:
        start, end = month_instants(period)
        at = func.coalesce(CompanyInvoice.issued_at, CompanyInvoice.created_at)
        where += [at >= start, at < end]
    if q.strip():
        where.append(_matches(q, sqlite=db.get_bind().dialect.name == "sqlite"))
    seen = select(CompanyInvoice.id, _state()).where(*where).subquery()
    counted = await db.execute(select(seen.c.state, func.count()).group_by(seen.c.state))
    counts = dict.fromkeys(get_args(State), 0) | dict(counted.tuples().all())
    wanted = GROUPS.get(state, (state,)) if state else tuple(counts)
    rows = await db.execute(
        select(CompanyInvoice, seen.c.state)
        .join(seen, seen.c.id == CompanyInvoice.id)
        .where(seen.c.state.in_(wanted))
        .order_by(CompanyInvoice.created_at.desc(), CompanyInvoice.id)
        .limit(limit)
        .offset(offset)
    )
    return InvoiceList(
        items=await _outs(db, list(rows.tuples())),
        total=sum(counts[x] for x in wanted),
        counts=counts,
    )


def _form(rule: TaxYearOut) -> Literal["1", "2"]:
    return "1" if rule.vat_method == "deduction" else "2"


async def status(db: AsyncSession) -> InvoiceStatus:
    rule = await tax_year(db, today().year)
    form = _form(rule)
    on = settings.EINVOICE_PROVIDER == "sinvoice"
    template = settings.EINVOICE_TEMPLATE
    checks = (
        (on, "kết nối S-Invoice, máy chủ chưa bật"),
        (settings.EINVOICE_USERNAME and settings.EINVOICE_PASSWORD, "tài khoản S-Invoice"),
        (template, "mẫu số hoá đơn"),
        (settings.EINVOICE_SERIES, "ký hiệu hoá đơn"),
        (settings.COMPANY_NAME, "tên công ty"),
        (settings.COMPANY_TAX_CODE, "mã số thuế công ty"),
        (settings.COMPANY_ADDRESS, "địa chỉ công ty"),
        (rule.confirmed, f"xác nhận cách tính thuế năm {rule.year}"),
        (
            not template or template[0] == form,
            f"mẫu số {form} cho cách tính thuế GTGT năm {rule.year}, máy chủ đang đặt {template}",
        ),
    )
    return InvoiceStatus(
        on=on,
        template=template,
        series=settings.EINVOICE_SERIES,
        form=form,
        missing=[what for fine, what in checks if not fine],
    )


async def _locked(db: AsyncSession, invoice_id: uuid.UUID) -> CompanyInvoice:
    row = await db.scalar(
        select(CompanyInvoice)
        .where(CompanyInvoice.id == invoice_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if row is None:
        raise NotFoundError("Không tìm thấy hoá đơn này")
    return row


async def _editable(db: AsyncSession, invoice_id: uuid.UUID) -> CompanyInvoice:
    row = await _locked(db, invoice_id)
    if row.status not in EDITABLE:
        raise ConflictError(
            "Hoá đơn này đã xuất, chỉ điều chỉnh hoặc thay thế được"
            if row.status == "issued"
            else "Hoá đơn này đang gửi hoặc chưa rõ đã xuất hay chưa, bấm Kiểm tra trước"
        )
    return row


def _lines(row: CompanyInvoice) -> list[InvoiceLine]:
    return [InvoiceLine.model_validate(x) for x in row.lines]


def _by_rate(lines: list[InvoiceLine]) -> dict[int | None, Decimal]:
    out: dict[int | None, Decimal] = {}
    for line in lines:
        out[line.vat_rate] = out.get(line.vat_rate, ZERO) + line.amount
    return out


def _tax(amount: Decimal, rate: int | None) -> Decimal:
    return vnd(amount * (rate or 0) / 100)


def _assert_rates(lines: list[InvoiceLine], rule: TaxYearOut) -> None:
    taxed = rule.vat_method == "deduction"
    if any((x.vat_rate is not None) != taxed for x in lines):
        raise AppError(
            f"Năm {rule.year} tính thuế GTGT theo cách khấu trừ nên dòng nào cũng phải có thuế suất"
            if taxed
            else f"Năm {rule.year} tính thuế GTGT theo tỷ lệ nên hoá đơn không ghi thuế suất"
        )


def _step(
    base: Decimal, had: Decimal, amount: Decimal, rate: int | None, *, up: bool | None
) -> Decimal:
    own = _tax(amount, rate)
    goal = _tax(base + amount, rate) - had if up else had - _tax(base - amount, rate)
    return max(ZERO, own - 1, min(own + 1, goal))


def _stored(lines: list[InvoiceLine], vats: dict[int | None, Decimal]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = [{} for _ in lines]
    for rate, vat in vats.items():
        mine = sorted(
            (i for i, x in enumerate(lines) if x.vat_rate == rate), key=lambda i: -lines[i].amount
        )
        own = [_tax(lines[i].amount, rate) for i in mine]
        off = int(vat - sum(own, ZERO))
        for n, (i, tax) in enumerate(zip(mine, own, strict=True)):
            step = 0 if n >= abs(off) else 1 if off > 0 else -1
            out[i] = lines[i].model_dump(mode="json") | {"vat": int(tax) + step}
    return out


async def _set_lines(db: AsyncSession, row: CompanyInvoice, lines: list[InvoiceLine]) -> None:
    _assert_rates(lines, await tax_year(db, today().year))
    if row.lines and lines == _lines(row):
        return
    rates = _by_rate(lines)
    amount = sum(rates.values(), ZERO)
    if amount > MAX_VND:
        raise AppError("Tổng tiền hoá đơn quá lớn, kiểm tra lại số lượng và đơn giá")
    vats = {rate: _tax(x, rate) for rate, x in rates.items()}
    if row.kind == "adjust":
        if not amount:
            raise AppError("Phần chênh lệch phải lớn hơn 0")
        left = await _left(db, row.original_id)
        for rate, x in rates.items():
            base, had = left.get(rate, (ZERO, ZERO))
            if not row.increase and x > base:
                what = "" if rate is None else f" ở thuế suất {rate}%"
                raise ConflictError(f"Hoá đơn gốc chỉ còn {dong(base)} trước thuế{what} để giảm")
            vats[rate] = _step(base, had, x, rate, up=row.increase)
    row.lines, row.amount = _stored(lines, vats), amount
    row.vat_amount = sum(vats.values(), ZERO)
    row.total = amount + row.vat_amount


async def _left(
    db: AsyncSession, original_id: uuid.UUID | None
) -> dict[int | None, tuple[Decimal, Decimal]]:
    left: dict[int | None, tuple[Decimal, Decimal]] = {}
    for row in await db.scalars(
        select(CompanyInvoice).where(
            or_(CompanyInvoice.id == original_id, CompanyInvoice.original_id == original_id),
            CompanyInvoice.status == "issued",
        )
    ):
        sign = -1 if row.increase is False else 1
        for line, stored in zip(_lines(row), row.lines, strict=True):
            amount, vat = left.get(line.vat_rate, (ZERO, ZERO))
            left[line.vat_rate] = amount + sign * line.amount, vat + sign * stored["vat"]
    return left


async def _claim_bill(db: AsyncSession, row: CompanyInvoice, bill_id: uuid.UUID) -> None:
    bill = await db.get(CompanyBill, bill_id, populate_existing=True)
    if bill is None or bill.voided_at is not None or bill.direction != "receivable":
        raise AppError("Khoản phải thu gắn với hoá đơn này không còn dùng được")
    other = await db.scalar(
        select(CompanyInvoice)
        .where(
            CompanyInvoice.bill_id == bill_id,
            CompanyInvoice.kind == "original",
            CompanyInvoice.id != row.id,
            _alive(),
        )
        .limit(1)
    )
    if other is not None:
        what = (
            f"hoá đơn số {other.invoice_no}"
            if other.status == "issued"
            else f"hoá đơn nháp {dong(other.total)} soạn ngày {local_date(other.created_at):%d/%m/%Y}"
            if other.status == "draft"
            else f"hoá đơn {dong(other.total)} đã gửi đi mà chưa rõ kết quả"
        )
        raise ConflictError(f"Khoản phải thu này đã có {what}, không lập thêm")
    if bill.invoice_no:
        raise ConflictError(f"Khoản phải thu này đã ghi hoá đơn số {bill.invoice_no}")


async def _write(db: AsyncSession, row: CompanyInvoice, body: InvoiceIn) -> None:
    if row.kind == "original":
        if body.bill_id:
            await _claim_bill(db, row, body.bill_id)
        row.bill_id = body.bill_id
    who = ("buyer_name", "buyer_company", "buyer_tax_code", "buyer_address")
    if row.kind == "adjust" and any(getattr(row, k) != getattr(body, k) for k in who):
        raise ConflictError("Hoá đơn điều chỉnh giữ nguyên người mua của hoá đơn gốc")
    _assert_agreement(row, body.buyer_tax_code)
    await _set_lines(db, row, body.lines)
    reason = row.note if row.original_id else None
    for key, value in body.model_dump(exclude={"lines", "bill_id", "seen"}).items():
        setattr(row, key, value)
    row.note = row.note or reason
    row.status, row.error = "draft", None


def _assert_agreement(row: CompanyInvoice, tax_code: str | None) -> None:
    if row.original_id and tax_code and not row.agreement_name:
        raise ConflictError(
            "Người mua có mã số thuế nên phải có văn bản thoả thuận: ghi tên và ngày của văn bản"
        )


def _assert_form(original: CompanyInvoice, rule: TaxYearOut) -> None:
    old, form = (original.template_code or "")[:1], _form(rule)
    if old != form:
        raise ConflictError(
            f"Hoá đơn gốc là mẫu số {old}, cách tính thuế năm {rule.year} dùng mẫu số {form} nên máy "
            "không lập được bản sửa. Hỏi cơ quan thuế cách ghi rồi lập trên trang S-Invoice"
        )


async def add(db: AsyncSession, staff: StaffUser, body: InvoiceIn) -> uuid.UUID:
    if body.bill_id:
        await lock_ledger(db)
    row = CompanyInvoice(id=uuid.uuid4(), kind="original", created_by=staff.id)
    await _write(db, row, body)
    db.add(row)
    await db.commit()
    return row.id


async def edit(db: AsyncSession, invoice_id: uuid.UUID, body: InvoiceEdit) -> None:
    await lock_ledger(db)
    row = await _editable(db, invoice_id)
    if row.maybe_sent:
        raise ConflictError(
            "Lần gửi trước chưa chắc đã hỏng nên không sửa được. Gửi lại y nguyên, "
            "hoặc xoá rồi soạn bản khác"
        )
    if body.seen != version(row):
        raise ConflictError("Hoá đơn này vừa được sửa ở nơi khác. Tải lại rồi sửa tiếp")
    await _write(db, row, body)
    await db.commit()


async def remove(db: AsyncSession, invoice_id: uuid.UUID) -> None:
    row = await _editable(db, invoice_id)
    if row.maybe_sent:
        assert row.sent_at
        sent_at, settled = ensure_utc(row.sent_at), row.settled_at
        await db.commit()
        try:
            found = await einvoice.lookup(row.transaction_uuid)
        except einvoice.EinvoiceError as exc:
            if exc.accepted:
                await _settle(db, invoice_id, sent_at, _unsure(exc))
            if exc.accepted or not settled:
                raise ConflictError(f"Chưa xoá được vì chưa hỏi rõ S-Invoice. {exc}") from exc
            found = None
        if found is not None:
            await _settle(db, invoice_id, sent_at, _done(found, sent_at))
            raise ConflictError(
                f"S-Invoice đã xuất hoá đơn này, số {found.invoice_no}, nên không xoá được"
            )
        row = await _editable(db, invoice_id)
        if row.sent_at is None or ensure_utc(row.sent_at) != sent_at:
            raise ConflictError("Hoá đơn này vừa được gửi lại, tải lại trang rồi xem")
    await db.delete(row)
    await db.commit()


async def fix(
    db: AsyncSession, staff: StaffUser, invoice_id: uuid.UUID, body: InvoiceFix
) -> uuid.UUID:
    original = await _locked(db, invoice_id)
    if original.status != "issued" or original.kind == "adjust":
        raise ConflictError(
            "Chỉ sửa được hoá đơn đã xuất. Hoá đơn điều chỉnh sai thì điều chỉnh tiếp trên hoá đơn gốc"
        )
    _assert_form(original, await tax_year(db, today().year))
    before = list(
        await db.scalars(select(CompanyInvoice).where(CompanyInvoice.original_id == original.id))
    )
    if any(x.status != "issued" for x in before):
        raise ConflictError("Hoá đơn này đang có một bản sửa chưa xong, làm xong bản đó trước")
    if any(x.kind == "replace" for x in before):
        raise ConflictError("Hoá đơn này đã bị thay thế, hãy sửa trên hoá đơn thay thế")
    chosen = before[0].kind if before else original.kind
    if chosen in WAYS and chosen != body.way:
        raise ConflictError(
            f"Lần đầu đã chọn {WAYS[chosen][1].lower()} thì các lần sau cũng phải như vậy"
        )
    row = CompanyInvoice(
        id=uuid.uuid4(),
        status="draft",
        kind=body.way,
        original_id=original.id,
        increase=body.increase if body.way == "adjust" else None,
        paid=original.paid,
        note=body.reason,
        bill_id=original.bill_id,
        agreement_name=body.agreement_name,
        agreement_on=body.agreement_on,
        created_by=staff.id,
        **{
            f"buyer_{k}": getattr(original, f"buyer_{k}")
            for k in ("name", "company", "tax_code", "address", "email", "phone", "user_id")
        },
    )
    if body.way == "replace":
        for key in ("lines", "amount", "vat_amount", "total"):
            setattr(row, key, getattr(original, key))
    _assert_agreement(row, row.buyer_tax_code)
    await _set_lines(db, row, body.lines or _lines(original))
    db.add(row)
    await db.commit()
    return row.id


async def from_commission(db: AsyncSession, staff: StaffUser, period: str) -> CommissionOut:
    first, after = month_days(period)
    if after > today():
        raise ConflictError("Hết tháng mới lập được hoá đơn phí nền tảng của tháng đó")
    if (await tax_year(db, first.year)).revenue_basis != "commission":
        raise ConflictError(
            f"Năm {first.year} ghi doanh thu theo cả cước nên không xuất hoá đơn phí cho tài xế"
        )
    rule = await tax_year(db, today().year)
    rate = int(rule.output_vat_rate) if rule.vat_method == "deduction" else None
    if rate is not None and (rate != rule.output_vat_rate or rate not in RATES):
        raise ConflictError(f"Thuế suất đầu ra năm {rule.year} phải là 0, 5, 8 hoặc 10%")
    await lock_ledger(db)
    start, end = month_instants(period)
    kept = func.coalesce(func.sum(Trip.platform_commission), 0)
    found = await db.execute(
        select(User, func.count(), kept)
        .join(Trip, Trip.driver_id == User.id)
        .where(
            Trip.status.in_(SETTLED_TRIP_STATUSES),
            Trip.completed_at >= start,
            Trip.completed_at < end,
        )
        .group_by(User.id)
    )
    done = set(
        await db.scalars(
            select(CompanyInvoice.source_key).where(
                CompanyInvoice.source_key.startswith(f"commission:{period}:")
            )
        )
    )
    out = CommissionOut(made=0, skipped=0)
    for driver, trips, total in found.tuples():
        key = f"commission:{period}:{driver.id}"
        total = vnd(total or 0)
        if total <= 0 or key in done:
            out.skipped += 1
            continue
        vat = output_vat(Move(first, "", "", "commission", True, total, sale=True), rule)
        line = InvoiceLine(
            name=f"Phí sử dụng nền tảng GoAn tháng {first:%m/%Y}, {trips} chuyến",
            quantity=Decimal(1),
            price=total - vat,
            vat_rate=rate,
        )
        db.add(
            CompanyInvoice(
                status="draft",
                kind="original",
                buyer_name=None if is_erased(driver) else driver.full_name,
                buyer_user_id=driver.id,
                lines=[line.model_dump(mode="json") | {"vat": int(vat)}],
                amount=total - vat,
                vat_amount=vat,
                total=total,
                paid=True,
                source_key=key,
                created_by=staff.id,
            )
        )
        out.made += 1
    await db.commit()
    return out


def _dialable(value: str | None) -> str:
    digits = _digits(value or "")
    return digits if len(digits) <= PHONE_DIGITS else ""


def _ms(at: datetime) -> int:
    return int(at.timestamp()) * 1000


def payload(row: CompanyInvoice, original: CompanyInvoice | None) -> dict[str, Any]:
    assert row.sent_at and row.template_code
    general: dict[str, Any] = {
        "transactionUuid": str(row.transaction_uuid),
        "invoiceType": row.template_code[0],
        "templateCode": row.template_code,
        "invoiceSeries": row.series,
        "invoiceIssuedDate": _ms(ensure_utc(row.sent_at)),
        "currencyCode": "VND",
        "adjustmentType": "1",
        "paymentStatus": row.paid,
        "cusGetInvoiceRight": True,
        "validation": 1,
    }
    if original is not None:
        assert original.issued_at
        agreed = datetime.combine(row.agreement_on or today(), time(), ZoneInfo(settings.LOCAL_TZ))
        general |= {
            "adjustmentType": WAYS[row.kind][0],
            "adjustmentInvoiceType": "1",
            "originalInvoiceId": original.invoice_no,
            "originalInvoiceIssueDate": _ms(ensure_utc(original.issued_at)),
            "adjustedNote": (row.note or WAYS[row.kind][1])[:REASON_MAX],
            "invoiceNote": _text(row, original),
            "additionalReferenceDesc": (row.agreement_name or row.note or _text(row, original))[
                :REFERENCE_MAX
            ],
            "additionalReferenceDate": _ms(agreed),
        }
    up = row.increase is not False
    items: list[dict[str, Any]] = []
    by_rate: dict[int | None, list[int]] = {}
    for line, stored in zip(_lines(row), row.lines, strict=True):
        tax = int(stored["vat"])
        amount, whole = int(line.amount), line.quantity == line.quantity.to_integral_value()
        item: dict[str, Any] = {
            "itemCode": "",
            "itemName": line.name,
            "unitName": line.unit,
            "unitPrice": int(line.price) if up else -int(line.price),
            "quantity": int(line.quantity) if whole else float(line.quantity),
            "itemTotalAmountWithoutTax": amount,
            "taxPercentage": NO_TAX_LINE if line.vat_rate is None else line.vat_rate,
            "taxAmount": tax,
            "discount": 0,
            "itemTotalAmountAfterDiscount": amount,
            "itemTotalAmountWithTax": amount + tax,
            "selection": 1,
        }
        if row.kind == "adjust":
            item |= {"adjustmentTaxAmount": tax, "isIncreaseItem": up}
        items.append(item)
        both = by_rate.setdefault(line.vat_rate, [0, 0])
        both[0] += amount
        both[1] += tax
    email = settings.COMPANY_EMAIL
    return {
        "generalInvoiceInfo": general,
        "buyerInfo": {
            "buyerName": row.buyer_name or ("" if row.buyer_company else CONSUMER),
            "buyerLegalName": row.buyer_company or "",
            "buyerTaxCode": row.buyer_tax_code or "",
            "buyerAddressLine": row.buyer_address or "",
            "buyerPhoneNumber": _dialable(row.buyer_phone),
            "buyerEmail": row.buyer_email or "",
            "buyerCountryCode": "VN",
            "buyerNotGetInvoice": int(
                not (row.buyer_address and (row.buyer_name or row.buyer_company))
            ),
        },
        "sellerInfo": {
            "sellerLegalName": settings.COMPANY_NAME,
            "sellerTaxCode": settings.COMPANY_TAX_CODE,
            "sellerAddressLine": settings.COMPANY_ADDRESS,
            "sellerPhoneNumber": _dialable(settings.COMPANY_HOTLINE),
            "sellerEmail": email
            if len(email) <= SELLER_EMAIL_MAX and EMAIL.fullmatch(email)
            else "",
        },
        "payments": [{"paymentMethodName": "TM/CK"}],
        "itemInfo": items,
        "taxBreakdowns": [
            {
                "taxPercentage": NO_TAX_LINE if rate is None else rate,
                "taxableAmount": amount,
                "taxAmount": tax,
                "taxableAmountPos": up,
                "taxAmountPos": up,
            }
            for rate, (amount, tax) in by_rate.items()
        ],
    }


def _done(found: einvoice.Issued, at: datetime, error: str | None = None) -> dict[str, Any]:
    return {
        "status": "issued",
        "issued_at": at,
        "accepted": False,
        "error": error,
        "settled_by": None,
        "settled_at": None,
        "settled_reason": None,
        **vars(found),
    }


def _unsure(exc: einvoice.EinvoiceError) -> dict[str, Any]:
    if exc.accepted:
        error = f"{str(exc).rstrip('.')}. Đợi ít phút rồi bấm Kiểm tra, đừng lập hoá đơn khác"
        return {"status": "unsure", "accepted": True, "error": error[:300]}
    error = f"Bấm Kiểm tra, đừng lập hoá đơn khác. {exc}"
    return {"status": "unsure", "error": error[:300]}


async def _number_bill(db: AsyncSession, row: CompanyInvoice, old: str | None) -> None:
    if row.bill_id is None or row.kind == "adjust":
        return
    bill = await db.get(CompanyBill, row.bill_id, populate_existing=True)
    if bill is None or bill.issued_on < await closed_after(db):
        return
    if old and bill.invoice_no == old:
        original = await db.get(CompanyInvoice, row.original_id) if row.original_id else None
        bill.invoice_no = original.invoice_no if original else None
    if row.status == "issued" and (row.kind == "replace" or not bill.invoice_no):
        bill.invoice_no = row.invoice_no


async def _put(db: AsyncSession, row: CompanyInvoice, values: dict[str, Any]) -> None:
    old = row.invoice_no
    for key, value in values.items():
        setattr(row, key, value)
    if row.status == "issued":
        same = select(CompanyInvoice).where(
            CompanyInvoice.invoice_no == row.invoice_no,
            CompanyInvoice.id != row.id,
            CompanyInvoice.settled_at.is_not(None),
        )
        for other in list(await db.scalars(same.with_for_update())):
            other.status, other.invoice_no, other.issued_at = "unsure", None, None
            other.settled_by, other.settled_at, other.settled_reason = None, None, None
            other.error = (
                f"Số {row.invoice_no} gõ tay ở đây là của hoá đơn khác. "
                "Xem lại trang S-Invoice rồi chốt lại"
            )
            await _number_bill(db, other, row.invoice_no)
    if row.status == "issued" or old:
        await _number_bill(db, row, old)


async def _settle(
    db: AsyncSession, invoice_id: uuid.UUID, sent_at: datetime, values: dict[str, Any]
) -> None:
    if values["status"] == "issued":
        await lock_ledger(db)
    row = await _locked(db, invoice_id)
    waiting = row.status in ("sending", "unsure")
    known = values["status"] == "issued" or bool(values.get("accepted"))
    if (
        ensure_utc(row.sent_at) != sent_at
        or row.status == "issued"
        or not (waiting or known)
        or (row.accepted and values["status"] == "failed")
    ):
        await db.rollback()
        return
    await _put(db, row, values)
    await db.commit()
    log_event(logger, "company_invoice_settled", id=str(row.id), status=row.status)


async def send(db: AsyncSession, staff: StaffUser, invoice_id: uuid.UUID, seen: str) -> None:
    await lock_ledger(db)
    row = await _editable(db, invoice_id)
    if seen != version(row):
        raise ConflictError("Hoá đơn này vừa được sửa. Xem lại rồi gửi")
    missing = (await status(db)).missing
    if missing:
        raise ConflictError("Chưa gửi được, còn thiếu: " + "; ".join(missing))
    rule = await tax_year(db, today().year)
    original = await db.get(CompanyInvoice, row.original_id) if row.original_id else None
    if original is not None:
        if original.status != "issued":
            raise ConflictError("Hoá đơn gốc chưa rõ số. Chốt hoá đơn gốc rồi hãy gửi bản sửa này")
        _assert_form(original, rule)
    elif row.bill_id:
        await _claim_bill(db, row, row.bill_id)
    _assert_rates(_lines(row), rule)
    earlier = {k: getattr(row, k) for k in SENDING}
    row.status, row.error, row.sent_at, row.sent_by = "sending", None, now(), staff.id
    row.maybe_sent, row.ended_at = True, None
    row.settled_by, row.settled_at, row.settled_reason = None, None, None
    if not earlier["maybe_sent"]:
        row.template_code, row.series = settings.EINVOICE_TEMPLATE, settings.EINVOICE_SERIES
    body = payload(row, original)
    await db.commit()
    values: dict[str, Any]
    if earlier["sent_at"] is not None:
        try:
            found = await einvoice.lookup(row.transaction_uuid)
        except einvoice.EinvoiceError as exc:
            if exc.accepted:
                await _settle(db, row.id, row.sent_at, _unsure(exc) | earlier)
                return
            if earlier["settled_at"] is None:
                error = f"Chưa gửi lại vì chưa hỏi được S-Invoice về lần gửi trước. {exc}"[:300]
                values = {"status": "failed", "error": error} | earlier
                await _settle(db, row.id, row.sent_at, values)
                return
            found = None
        if found is not None:
            error = "Lần gửi trước đã xuất hoá đơn này. Mở PDF so lại với nội dung ở đây"
            values = earlier | _done(found, earlier["sent_at"], error)
            await _settle(db, row.id, row.sent_at, values)
            return
        row.sent_at = now()
        body = payload(row, original)
        await db.commit()
    try:
        values = _done(await einvoice.create(body), row.sent_at)
    except einvoice.EinvoiceError as exc:
        if exc.unsure:
            values = _unsure(exc)
        elif exc.codes:
            error = str(exc)
            if earlier["maybe_sent"]:
                error = f"{error.rstrip('.')}. Lần gửi trước chưa rõ nên chỉ xoá rồi lập tờ khác"
            values = {"status": "failed", "error": error, "maybe_sent": earlier["maybe_sent"]}
        else:
            values = {"status": "failed", "error": str(exc)} | earlier
    await _settle(db, row.id, row.sent_at, {"ended_at": now()} | values)


async def _has_fix(db: AsyncSession, invoice_id: uuid.UUID) -> bool:
    fixes = select(CompanyInvoice.id).where(CompanyInvoice.original_id == invoice_id)
    return await db.scalar(fixes.limit(1)) is not None


async def check(db: AsyncSession, invoice_id: uuid.UUID) -> None:
    row = await db.get(CompanyInvoice, invoice_id)
    if row is None:
        raise NotFoundError("Không tìm thấy hoá đơn này")
    sent_at, asked = ensure_utc(row.sent_at), now()
    if row.status == "sending" and sent_at and asked - sent_at <= STUCK:
        raise ConflictError("Hoá đơn đang gửi, đợi 3 phút rồi kiểm tra")
    if row.status not in ("sending", "unsure") or sent_at is None:
        raise ConflictError("Hoá đơn này đã rõ kết quả, không cần kiểm tra")
    ended_at, accepted = ensure_utc(row.ended_at) or sent_at + STUCK, row.accepted
    await db.commit()
    values: dict[str, Any]
    try:
        found = await einvoice.lookup(row.transaction_uuid)
    except einvoice.EinvoiceError as exc:
        error = f"Chưa kiểm tra được. {exc}"[:300]
        values = _unsure(exc) if exc.accepted else {"status": "unsure", "error": error}
    else:
        if found is not None:
            values = _done(found, sent_at)
        elif accepted:
            error = "S-Invoice đã nhận, đang cấp số. Đợi ít phút rồi kiểm tra lại"
            values = {"status": "unsure", "error": error}
        elif await _has_fix(db, invoice_id):
            error = "S-Invoice không trả lời hoá đơn này mà nó đã có bản sửa. Boss xem rồi chốt số"
            values = {"status": "unsure", "error": error}
        elif asked - ended_at >= SURE_AFTER:
            error = "S-Invoice không có hoá đơn này. Gửi lại y nguyên, hoặc xoá"
            values = {"status": "failed", "error": error}
        else:
            error = "S-Invoice chưa thấy hoá đơn này. Đợi đủ 15 phút từ lúc gửi rồi kiểm tra lại"
            values = {"status": "unsure", "error": error}
    await _settle(db, invoice_id, sent_at, values)


async def _settleable(db: AsyncSession, invoice_id: uuid.UUID, *, out: bool) -> CompanyInvoice:
    row = await _locked(db, invoice_id)
    sent_at = ensure_utc(row.sent_at)
    if row.status == "sending" and sent_at and now() - sent_at <= STUCK:
        raise ConflictError("Hoá đơn đang gửi, đợi 3 phút rồi chốt")
    if (
        sent_at is None
        or row.status == "draft"
        or (row.status == "failed" and not row.maybe_sent)
        or (row.status == "issued" and row.settled_at is None)
    ):
        raise ConflictError("Hoá đơn này đã rõ kết quả, không cần chốt tay")
    if out:
        return row
    if now() - (ensure_utc(row.ended_at) or sent_at + STUCK) < SURE_AFTER:
        raise ConflictError(
            "S-Invoice có thể còn đang cấp số. Đợi đủ 15 phút từ lúc gửi rồi hãy chốt là không có"
        )
    if await _has_fix(db, row.id):
        raise ConflictError("Hoá đơn này đã có bản sửa nên phải có số. Gõ đúng số hoá đơn")
    return row


async def settle(
    db: AsyncSession, staff: StaffUser, invoice_id: uuid.UUID, body: InvoiceSettle
) -> None:
    out = bool(body.invoice_no)
    row = await _settleable(db, invoice_id, out=out)
    sent_at, number = row.sent_at, None
    if body.invoice_no:
        typed = re.fullmatch(
            rf"{re.escape(row.series or '')}0*([1-9][0-9]{{0,7}})",
            "".join(body.invoice_no.split()).upper(),
        )
        if not typed:
            raise AppError(f"Số hoá đơn phải là ký hiệu rồi tới dãy số, ví dụ {row.series}12")
        number = f"{row.series}{typed[1]}"
    await db.commit()
    found = None
    try:
        found = await einvoice.lookup(row.transaction_uuid)
    except einvoice.EinvoiceError as exc:
        if exc.accepted and not out:
            raise ConflictError(f"Chưa chốt là không có được. {exc}") from exc
    await lock_ledger(db)
    row = await _settleable(db, invoice_id, out=out)
    if row.sent_at != sent_at:
        raise ConflictError("Hoá đơn này vừa được gửi lại, tải lại trang rồi xem")
    if found is not None and found.invoice_no != number:
        assert row.sent_at
        await _put(db, row, _done(found, row.sent_at))
        await db.commit()
        raise ConflictError(
            f"S-Invoice trả lời hoá đơn này đã xuất, số {found.invoice_no}. Máy đã ghi số đó"
        )
    values: dict[str, Any] = {
        "status": "failed",
        "accepted": False,
        "invoice_no": None,
        "issued_at": None,
        "error": "Đã xem trang S-Invoice, không có hoá đơn này. Gửi lại y nguyên, hoặc xoá",
    }
    if number:
        taken = select(CompanyInvoice.id).where(
            CompanyInvoice.invoice_no == number, CompanyInvoice.id != row.id
        )
        if await db.scalar(taken.limit(1)):
            raise ConflictError(
                f"Số {number} đã thuộc về một hoá đơn khác, xem lại trang S-Invoice"
            )
        values |= {
            "status": "issued",
            "invoice_no": number,
            "issued_at": row.sent_at,
            "error": None,
        }
    by = {"settled_by": staff.id, "settled_at": now(), "settled_reason": body.reason}
    await _put(db, row, values | by)
    await db.commit()
    log_event(logger, "company_invoice_settled_by_hand", id=str(row.id), status=row.status)


async def pdf(db: AsyncSession, invoice_id: uuid.UUID) -> tuple[str, bytes]:
    row = await db.get(CompanyInvoice, invoice_id)
    if row is None:
        raise NotFoundError("Không tìm thấy hoá đơn này")
    if row.status != "issued" or not row.template_code or not row.invoice_no:
        raise ConflictError("Hoá đơn chưa xuất nên chưa có bản PDF")
    await db.commit()
    try:
        return row.invoice_no, await einvoice.pdf(row.template_code, row.invoice_no)
    except einvoice.EinvoiceError as exc:
        raise UnavailableError(str(exc)) from exc
