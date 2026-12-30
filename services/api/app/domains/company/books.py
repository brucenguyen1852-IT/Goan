import io
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font
from sqlalchemy import ColumnElement, and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute
from sqlalchemy.sql.elements import SQLCoreOperations

from app.core.constants import EscrowTransactionType, PaymentMethod, WalletTransactionType
from app.core.exceptions import AppError
from app.core.money import vnd
from app.domains.company.bills import paid_amounts
from app.domains.company.constants import CATEGORIES, COST_GROUPS, INCOME
from app.domains.company.flows import Move, flows
from app.domains.company.ledger import (
    CLOSING,
    FIRST_DAY,
    TRANSFER,
    WALLET,
    day_start,
    dong,
    fund_balances,
    get_fund,
    live,
    month_days,
    today,
)
from app.domains.company.models import CompanyBill, CompanyEntry, CompanyFund
from app.domains.company.periods import tax_year
from app.domains.company.schemas import (
    BookColumn,
    BookInfo,
    BookOut,
    BookPart,
    BookRow,
    TaxYearOut,
)
from app.domains.company.service import company_profile
from app.domains.escrow.models import EscrowTransaction
from app.domains.partners.models import PartnerCommission
from app.domains.payments.models import BankTransfer, DriverWallet, Payment, WalletTransaction
from app.domains.users.models import DriverProfile

ZERO = Decimal(0)
TITLES: dict[str, str] = {
    "s1": "Sổ doanh thu bán hàng hoá, dịch vụ",
    "s2a": "Sổ doanh thu bán hàng hoá, dịch vụ",
    "s2b": "Sổ chi tiết doanh thu, chi phí",
    "s2c": "Sổ chi tiết vật liệu, dụng cụ, sản phẩm, hàng hoá",
    "s2d": "Sổ chi tiết tiền",
    "s3a": "Sổ doanh thu bán hàng hoá, dịch vụ",
    "s3b": "Sổ theo dõi nghĩa vụ thuế giá trị gia tăng",
    "b01": "Báo cáo tình hình tài chính",
    "b02": "Báo cáo kết quả hoạt động kinh doanh",
}
APPLIES: dict[tuple[str, str], tuple[str, ...]] = {
    ("percent", "percent"): ("s1",),
    ("percent", "income"): ("s2a", "s2b", "s2d", "b01", "b02"),
    ("deduction", "percent"): ("s3a", "s3b"),
    ("deduction", "income"): ("s2b", "s2d", "s3b", "b01", "b02"),
}
INTERNAL = ("s2d", "b01", "b02")
SIGNERS = ["Người lập biểu", "Kế toán trưởng", "Người đại diện theo pháp luật"]
VAT_LESS = "Thuế GTGT tính theo tỷ lệ, trừ vào doanh thu"


@dataclass
class Month:
    period: str
    moves: list[Move] = field(default_factory=list)
    sales: Decimal = ZERO
    income: Decimal = ZERO
    cost: Decimal = ZERO
    vat_out: Decimal = ZERO
    vat_in: Decimal = ZERO
    vat: Decimal = ZERO
    cit: Decimal = ZERO


@dataclass
class Data:
    rules: dict[int, TaxYearOut]
    months: list[Month]
    paid: dict[tuple[str, str], Decimal]

    def total(self, key: str, first: str, after: str) -> Decimal:
        return sum((getattr(m, key) for m in self.months if first <= m.period < after), ZERO)

    def tax_paid(self, tax: str, first: str, after: str) -> Decimal:
        rows = self.paid.items()
        return sum((v for (code, p), v in rows if code == tax and first <= p < after), ZERO)

    def tax_owed(self, tax: str, before: str) -> Decimal:
        return self.total(tax, "", before) - self.tax_paid(f"{tax}_tax", "", before)


def percent(amount: Decimal, rate: Decimal) -> Decimal:
    return max(ZERO, vnd(amount * rate / 100))


def output_vat(m: Move, rule: TaxYearOut) -> Decimal:
    if not m.sale or rule.vat_method == "percent":
        return ZERO
    if m.vat is not None:
        return m.vat
    return vnd(m.amount * rule.output_vat_rate / (100 + rule.output_vat_rate))


def input_vat(m: Move, rule: TaxYearOut) -> Decimal:
    return m.vat if m.vat is not None and not m.income and rule.vat_method == "deduction" else ZERO


def net(m: Move, rule: TaxYearOut) -> Decimal:
    return m.amount - output_vat(m, rule) - input_vat(m, rule)


async def load(db: AsyncSession, after: date) -> Data:
    rules = {y: await tax_year(db, y) for y in range(FIRST_DAY.year - 1, after.year + 1)}
    fare = [y for y, r in rules.items() if r.revenue_basis == "fare"]
    months: dict[str, Month] = {}
    for m in await flows(db, FIRST_DAY, after, fare):
        period = f"{m.day:%Y-%m}"
        months.setdefault(period, Month(period)).moves.append(m)
    year, sales, profit, vat, cit = "", ZERO, ZERO, ZERO, ZERO
    for period, month in sorted(months.items()):
        rule = rules[int(period[:4])]
        if period[:4] != year:
            year, sales, profit, vat, cit = period[:4], ZERO, ZERO, ZERO, ZERO
        for m in month.moves:
            out, into, left = output_vat(m, rule), input_vat(m, rule), net(m, rule)
            month.vat_out += out
            month.vat_in += into
            month.sales += left if m.sale else ZERO
            month.income += left if m.income else ZERO
            month.cost += ZERO if m.income else left
        sales += month.sales
        if rule.vat_method == "percent":
            month.vat = percent(sales, rule.vat_percent) - vat
            month.income -= month.vat
            vat += month.vat
        else:
            month.vat = month.vat_out - month.vat_in
        profit += month.income - month.cost
        base, rate = (
            (sales, rule.cit_percent) if rule.cit_method == "percent" else (profit, rule.cit_rate)
        )
        month.cit = percent(base, rate) - cit
        cit += month.cit
    rows = await db.execute(
        select(CompanyEntry.category, CompanyEntry.occurred_on, CompanyEntry.amount).where(
            live,
            CompanyEntry.category.in_(("vat_tax", "cit_tax")),
            CompanyEntry.occurred_on < after,
        )
    )
    paid: dict[tuple[str, str], Decimal] = {}
    for code, day, amount in rows.tuples():
        key = (code, f"{day:%Y-%m}")
        paid[key] = paid.get(key, ZERO) + amount
    return Data(rules, [months[p] for p in sorted(months)], paid)


def row(
    kind: str, text: str, *cells: Decimal | None, no: str = "", day: date | None = None
) -> BookRow:
    return BookRow(kind=kind, no=no, date=day, text=text, cells=list(cells))


@dataclass
class Span:
    data: Data
    rule: TaxYearOut
    first: str
    after: str

    def moves(self) -> list[Move]:
        return [m for x in self.data.months if self.first <= x.period < self.after for m in x.moves]

    def total(self, key: str) -> Decimal:
        return self.data.total(key, self.first, self.after)

    def tax_rows(self, tax: str, name: str) -> tuple[BookRow, list[BookRow]]:
        opening = self.data.tax_owed(tax, self.first)
        due, paid = self.total(tax), self.data.tax_paid(f"{tax}_tax", self.first, self.after)
        return row("open", f"Thuế {name} chưa nộp đầu kỳ (1)", opening), [
            row("tax", f"Thuế {name} phải nộp trong kỳ (2)", due),
            row("tax", f"Thuế {name} đã nộp trong kỳ (3)", paid),
            row(
                "close", f"Thuế {name} chưa nộp cuối kỳ (4) = (1) + (2) - (3)", opening + due - paid
            ),
        ]

    def entries(
        self, wanted: Callable[[Move], bool], value: Callable[[Move, TaxYearOut], Decimal] = net
    ) -> list[BookRow]:
        return [
            row("entry", m.text, value(m, self.rule), no=m.no, day=m.day)
            for m in self.moves()
            if wanted(m)
        ]


def _rate(rate: Decimal) -> str:
    return f"{rate.normalize():f}%".replace(".", ",")


def _sales_rows(span: Span, group: str) -> list[BookRow]:
    return [
        row("group", group, None),
        *span.entries(lambda m: m.sale),
        row("sum", "Tổng cộng", span.total("sales")),
    ]


def s1(span: Span) -> list[BookRow]:
    vat, cit = span.total("vat"), span.total("cit")
    rates = _rate(span.rule.vat_percent), _rate(span.rule.cit_percent)
    return [
        *_sales_rows(span, f"Hoạt động chịu thuế GTGT {rates[0]}, thuế TNDN {rates[1]}"),
        row("tax", "Thuế GTGT", vat),
        row("tax", "Thuế TNDN", cit),
        row("close", "Tổng số thuế GTGT phải nộp", vat),
        row("close", "Tổng số thuế TNDN phải nộp", cit),
    ]


def s2a(span: Span) -> list[BookRow]:
    opening, rest = span.tax_rows("vat", "GTGT")
    return [
        opening,
        *_sales_rows(span, f"Hoạt động chịu thuế GTGT {_rate(span.rule.vat_percent)}"),
        row("tax", "Thuế GTGT", span.total("vat")),
        *rest,
    ]


def s3a(span: Span) -> list[BookRow]:
    opening, rest = span.tax_rows("cit", "TNDN")
    return [
        opening,
        *_sales_rows(span, f"Hoạt động chịu thuế TNDN {_rate(span.rule.cit_percent)}"),
        row("tax", "Thuế TNDN", span.total("cit")),
        *rest,
    ]


def s2b(span: Span) -> list[BookRow]:
    opening, rest = span.tax_rows("cit", "TNDN")
    rows = [
        opening,
        row("group", "1. Doanh thu và thu nhập", None),
        *span.entries(lambda m: m.income),
    ]
    if span.rule.vat_method == "percent":
        rows.append(row("tax", VAT_LESS, -span.total("vat")))
    rows += [
        row("sum", "Tổng doanh thu và thu nhập", span.total("income")),
        row("group", "2. Chi phí", None),
    ]
    for letter, (label, codes) in COST_GROUPS.items():
        entries = span.entries(lambda m, codes=codes: not m.income and m.code in codes)  # type: ignore[misc]
        rows += [
            row("group", f"{letter}) {label}", None),
            *entries,
            row("sum", f"Cộng nhóm {letter}", sum((r.cells[0] or ZERO for r in entries), ZERO)),
        ]
    return [*rows, row("sum", "Tổng chi phí", span.total("cost")), *rest]


def s3b(span: Span) -> list[BookRow]:
    def sides(net_owed: Decimal) -> tuple[Decimal, Decimal]:
        return max(ZERO, -net_owed), max(ZERO, net_owed)

    opening = span.data.tax_owed("vat", span.first)
    into, out = span.total("vat_in"), span.total("vat_out")
    paid = span.data.tax_paid("vat_tax", span.first, span.after)
    taxed = [(m, input_vat(m, span.rule), output_vat(m, span.rule)) for m in span.moves()]
    entries = [
        row("entry", m.text, a or None, b or None, no=m.no, day=m.day)
        for m, a, b in taxed
        if a or b
    ]
    return [
        row("open", "Số thuế GTGT còn được khấu trừ, còn phải nộp đầu kỳ", *sides(opening)),
        *entries,
        row("sum", "Cộng phát sinh trong kỳ", into, out),
        row(
            "tax",
            "Số thuế GTGT phải nộp trong kỳ",
            None,
            max(ZERO, out - into + min(ZERO, opening)),
        ),
        row("tax", "Số thuế GTGT đã nộp trong kỳ", None, paid),
        row("tax", "Số thuế GTGT đã được hoàn trong kỳ", ZERO, None),
        row(
            "close",
            "Số thuế GTGT còn được khấu trừ, còn phải nộp cuối kỳ",
            *sides(opening + out - into - paid),
        ),
    ]


async def s2d(db: AsyncSession, fund: CompanyFund, first: date, after: date) -> list[BookRow]:
    opening = (await fund_balances(db, first)).get(fund.id, ZERO)
    entries = await db.scalars(
        select(CompanyEntry)
        .where(
            live,
            CompanyEntry.fund_id == fund.id,
            CompanyEntry.occurred_on >= first,
            CompanyEntry.occurred_on < after,
        )
        .order_by(CompanyEntry.occurred_on, CompanyEntry.created_at)
    )
    rows, came, went = [], ZERO, ZERO
    for e in entries:
        into = CATEGORIES[e.category][0] == INCOME
        came, went = (came + e.amount, went) if into else (came, went + e.amount)
        cells = (e.amount, None) if into else (None, e.amount)
        rows.append(row("entry", e.description, *cells, no=e.voucher_no, day=e.occurred_on))
    return [
        row("open", "Số dư đầu kỳ", opening, None),
        *rows,
        row("sum", "Cộng thu, chi trong kỳ", came, went),
        row("close", "Số dư cuối kỳ", opening + came - went, None),
    ]


def result(data: Data, year: int) -> list[Decimal]:
    first, after = f"{year}-01", f"{year + 1}-01"
    income, cost, cit = (data.total(k, first, after) for k in ("income", "cost", "cit"))
    return [income, cost, income - cost, cit, income - cost - cit]


async def _signed_groups(
    db: AsyncSession,
    key: InstrumentedAttribute,
    value: SQLCoreOperations,
    *where: ColumnElement[bool],
) -> tuple[Decimal, Decimal]:
    each = select(func.sum(value).label("left")).where(*where).group_by(key).subquery()
    left = each.c.left
    plus, minus = (
        await db.execute(
            select(
                func.coalesce(func.sum(case((left > 0, left), else_=0)), 0),
                func.coalesce(func.sum(case((left < 0, -left), else_=0)), 0),
            )
        )
    ).one()
    return vnd(plus), vnd(minus)


async def _sum(db: AsyncSession, value: SQLCoreOperations, *where: ColumnElement[bool]) -> Decimal:
    return vnd(await db.scalar(select(func.coalesce(func.sum(value), 0)).where(*where)) or 0)


async def balance(
    db: AsyncSession, data: Data, after: date
) -> tuple[dict[str, Decimal], list[BookPart]]:
    end = day_start(after)
    last = after - timedelta(days=1)
    before = f"{month_days(f'{last:%Y-%m}')[1]:%Y-%m}"
    parts: list[BookPart] = []

    def add(code: str, label: str, amount: Decimal) -> None:
        if amount:
            parts.append(BookPart(code=code, label=label, amount=amount))

    held = await fund_balances(db, after)
    for fund in await db.scalars(select(CompanyFund).order_by(CompanyFund.created_at)):
        add("120" if fund.kind == "advance" else "110", fund.name, held.get(fund.id, ZERO))

    by_category = {
        code: vnd(total)
        for code, total in (
            await db.execute(
                select(CompanyEntry.category, func.sum(CompanyEntry.amount))
                .where(live, CompanyEntry.occurred_on < after)
                .group_by(CompanyEntry.category)
            )
        ).tuples()
    }

    def ledger(code: str) -> Decimal:
        return by_category.get(code, ZERO)

    tx = WalletTransaction
    minus = (WalletTransactionType.CASH_COLLECTED, WalletTransactionType.PAYOUT_WITHDRAWAL)
    settled = select(CompanyEntry.source_id).where(CompanyEntry.source_kind == WALLET)
    owed, debts = await _signed_groups(
        db,
        tx.driver_id,
        case((tx.type.in_(minus), -tx.amount), else_=tx.amount),
        or_(
            and_(tx.created_at < end, tx.id.not_in(settled)),
            tx.id.in_(settled.where(CompanyEntry.occurred_on < after)),
        ),
    )
    add("310", "Tiền trong ví tài xế", owed)
    add("120", "Tài xế còn nợ hoa hồng", debts)

    es = EscrowTransaction
    escrow, over = await _signed_groups(
        db,
        es.driver_id,
        case((es.type == EscrowTransactionType.ACCRUAL, es.amount), else_=-es.amount),
        case((es.type == EscrowTransactionType.REFUND, es.processed_at), else_=es.created_at) < end,
    )
    add("310", "Ký quỹ giữ hộ tài xế", escrow)
    add("120", "Tài xế bị phạt quá số ký quỹ", over)
    withdrawn = await _sum(
        db, tx.amount, tx.type == WalletTransactionType.PAYOUT_WITHDRAWAL, tx.created_at < end
    )
    add("310", "Tài xế rút ví, chờ chuyển khoản", withdrawn - ledger("driver_payout"))
    refunded = await _sum(
        db, es.amount, es.type == EscrowTransactionType.REFUND, es.processed_at < end
    )
    add("310", "Hoàn ký quỹ, chờ chuyển khoản", refunded - ledger("escrow_refund"))
    add(
        "120",
        "Cước thu qua cổng thanh toán, chưa về tài khoản",
        await _sum(
            db,
            Payment.amount,
            Payment.method != PaymentMethod.CASH_TO_DRIVER,
            Payment.created_at < end,
        ),
    )

    paid = await paid_amounts(db, before=after)
    billed: dict[uuid.UUID, Decimal] = {}
    bills = (await db.scalars(select(CompanyBill).where(CompanyBill.voided_at.is_(None)))).all()
    for b in bills:
        if b.issued_on < after:
            billed[b.adjusts_id or b.id] = billed.get(b.adjusts_id or b.id, ZERO) + b.amount
    for b in bills:
        left = ZERO if b.adjusts_id else billed.get(b.id, ZERO) - paid.get(b.id, ZERO)
        ours = (b.direction == "receivable") == (left > 0)
        add("120" if ours else "310", f"{b.description}, {b.counterparty}", abs(left))
    add(
        "310",
        "Hoa hồng chưa trả cho quán",
        await _sum(
            db,
            PartnerCommission.amount,
            PartnerCommission.created_at < end,
            or_(PartnerCommission.paid_at.is_(None), PartnerCommission.paid_at >= end),
        ),
    )
    closed = select(CompanyEntry.source_id).where(
        live, CompanyEntry.source_kind == CLOSING, CompanyEntry.occurred_on < after
    )
    bank = BankTransfer
    add(
        "310",
        "Tiền về chưa khớp",
        await _sum(
            db,
            bank.amount,
            bank.created_at < end,
            or_(
                and_(bank.matched, bank.handled_at >= end),
                and_(~bank.matched, bank.id.not_in(closed)),
            ),
        ),
    )
    late = select(CompanyEntry.amount).join(bank, bank.id == CompanyEntry.source_id)
    late = late.where(
        CompanyEntry.source_kind == TRANSFER,
        CompanyEntry.occurred_on >= after,
        bank.created_at < end,
    )
    waiting = sum((await db.scalars(late)).all(), ZERO)
    add("120", "Tiền về nhưng ghi sổ ở tháng sau vì tháng đã khoá", waiting)
    add("310", "Tiền vay", ledger("loan") - ledger("loan_repay"))

    vat, cit = data.tax_owed("vat", before), data.tax_owed("cit", before)
    deducts = data.rules[last.year].vat_method == "deduction"
    add("320", "Thuế GTGT phải nộp", max(ZERO, vat))
    add("120" if deducts else "150", "Thuế GTGT còn được khấu trừ, nộp thừa", max(ZERO, -vat))
    add("320", "Thuế TNDN phải nộp", max(ZERO, cit))
    add("150", "Thuế TNDN nộp thừa", max(ZERO, -cit))
    add("410", "Vốn góp trừ vốn đã trả lại", ledger("capital") - ledger("capital_out"))
    income, cost, tax = (data.total(k, "", before) for k in ("income", "cost", "cit"))
    add("420", "Lãi lỗ sau thuế cộng dồn", income - cost - tax)

    codes = dict.fromkeys(
        ("110", "120", "130", "140", "150", "310", "320", "410", "420", "430"), ZERO
    )
    for p in parts:
        codes[p.code] += p.amount
    codes["200"] = sum((codes[c] for c in ("110", "120", "130", "140", "150")), ZERO)
    codes["300"] = codes["310"] + codes["320"]
    codes["400"] = codes["410"] + codes["420"] + codes["430"]
    codes["500"] = codes["300"] + codes["400"]
    return codes, parts


B01_LINES = (
    ("110", "Tiền"),
    ("120", "Các khoản nợ phải thu"),
    ("130", "Hàng tồn kho"),
    ("140", "Tài sản cố định"),
    ("150", "Tài sản khác"),
    ("200", "TỔNG CỘNG TÀI SẢN"),
    ("300", "Nợ phải trả (300 = 310 + 320)"),
    ("310", "Các khoản nợ phải trả"),
    ("320", "Thuế và các khoản phải nộp Nhà nước"),
    ("400", "Vốn chủ sở hữu (400 = 410 + 420 + 430)"),
    ("410", "Vốn đầu tư của chủ sở hữu"),
    ("420", "Lợi nhuận sau thuế chưa phân phối"),
    ("430", "Các quỹ thuộc vốn chủ sở hữu"),
    ("500", "TỔNG CỘNG NGUỒN VỐN (500 = 300 + 400)"),
)
B02_LINES = (
    ("01", "Doanh thu và thu nhập thuần"),
    ("02", "Các khoản chi phí"),
    ("03", "Lợi nhuận kế toán trước thuế (03 = 01 - 02)"),
    ("10", "Chi phí thuế thu nhập doanh nghiệp"),
    ("20", "Lợi nhuận sau thuế thu nhập doanh nghiệp (20 = 03 - 10)"),
)
MONTHLY: dict[str, Callable[[Span], list[BookRow]]] = {
    "s1": s1,
    "s2a": s2a,
    "s2b": s2b,
    "s3a": s3a,
    "s3b": s3b,
}
COLUMNS: dict[str, tuple[str, ...]] = {
    "s2d": ("Thu, gửi vào", "Chi, rút ra"),
    "s3b": ("Thuế GTGT đầu vào", "Thuế GTGT đầu ra"),
    "b01": ("Số cuối năm", "Số đầu năm"),
    "b02": ("Năm nay", "Năm trước"),
}


def _applies(code: str, rule: TaxYearOut) -> bool:
    return code in APPLIES[rule.vat_method, rule.cit_method]


async def list_books(db: AsyncSession, year: int) -> list[BookInfo]:
    rule = await tax_year(db, year)
    out = []
    for code, title in TITLES.items():
        info = BookInfo(code=code, form=_form(code), title=title, applies=_applies(code, rule))
        if code == "s2c":
            info.reason = "GoAn không có hàng tồn kho"
        elif not info.applies:
            info.reason = (
                "Không bắt buộc với cách tính thuế năm này, chỉ để xem nội bộ"
                if code in INTERNAL
                else "Cách tính thuế năm này không dùng sổ này"
            )
        if code != "s2d":
            out.append(info)
            continue
        funds = await db.scalars(
            select(CompanyFund)
            .where(CompanyFund.kind != "advance")
            .order_by(CompanyFund.is_default.desc(), CompanyFund.created_at)
        )
        out += [info.model_copy(update={"fund_id": f.id, "fund_name": f.name}) for f in funds]
    return out


def _form(code: str) -> str:
    return f"Mẫu số {code[0].upper()}{code[1:]}-DNSN"


async def _journal_notes(db: AsyncSession) -> list[str]:
    tx, es = WalletTransaction, EscrowTransaction
    minus = (WalletTransactionType.CASH_COLLECTED, WalletTransactionType.PAYOUT_WITHDRAWAL)
    wallets = await _sum(db, DriverWallet.available_balance + DriverWallet.pending_balance)
    wallets -= await _sum(db, case((tx.type.in_(minus), -tx.amount), else_=tx.amount))
    escrow = await _sum(db, DriverProfile.escrow_balance)
    escrow -= await _sum(
        db,
        case((es.type == EscrowTransactionType.ACCRUAL, es.amount), else_=-es.amount),
        or_(es.type != EscrowTransactionType.REFUND, es.processed_at.is_not(None)),
    )
    return [
        f"Số dư {name} lệch {dong(off)} so với lịch sử giao dịch. Bảng này tính theo lịch sử"
        for name, off in (("ví tài xế", wallets), ("ký quỹ", escrow))
        if off
    ]


async def book(
    db: AsyncSession, code: str, year: int, month: int | None, fund_id: uuid.UUID | None
) -> BookOut:
    rule = await tax_year(db, year)
    if code == "s2c" or not (_applies(code, rule) or code in INTERNAL):
        raise AppError(f"Cách tính thuế năm {year} không dùng sổ này")
    if year > today().year:
        raise AppError("Năm này chưa tới nên chưa có sổ")
    if code in ("b01", "b02"):
        month = None
    out = BookOut(
        code=code,
        form=_form(code),
        title=TITLES[code],
        period=f"Tháng {month:02d} năm {year}" if month else f"Năm {year}",
        company=company_profile(),
        columns=[
            BookColumn(key=str(i), label=label)
            for i, label in enumerate(COLUMNS.get(code, ("Số tiền",)), 1)
        ],
        rows=[],
        signers=SIGNERS,
        confirmed=rule.confirmed,
    )
    first, after = date(year, 1, 1), date(year + 1, 1, 1)
    if month:
        first, after = month_days(f"{year}-{month:02d}")
    until = min(after, today() + timedelta(days=1))
    if code == "s2d":
        fund = await get_fund(db, fund_id)
        if fund.kind == "advance":
            raise AppError("Sổ này chỉ theo dõi tiền mặt và tiền gửi ngân hàng")
        out.title += f": {fund.name}"
        out.rows = await s2d(db, fund, first, after)
        return out
    data = await load(db, until)
    if code in MONTHLY:
        out.rows = MONTHLY[code](Span(data, rule, f"{first:%Y-%m}", f"{after:%Y-%m}"))
        return out
    if code == "b02":
        pairs = zip(B02_LINES, result(data, year), result(data, year - 1), strict=True)
        out.rows = [row("sum", text, now, then, no=no) for (no, text), now, then in pairs]
        return out
    ends, out.parts = await balance(db, data, until)
    starts, _ = await balance(db, data, first)
    out.rows = [
        row("sum" if no[1:] == "00" else "entry", text, ends[no], starts[no], no=no)
        for no, text in B01_LINES
    ]
    out.gap = ends["200"] - ends["500"]
    out.notes = await _journal_notes(db)
    if until < after:
        out.notes.insert(0, f"Năm chưa hết, số cuối năm là số tới ngày {today():%d/%m/%Y}")
    return out


def to_xlsx(out: BookOut) -> bytes:
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet(out.code.upper())
    sheet.column_dimensions["A"].width = 16
    sheet.column_dimensions["B"].width = 12
    sheet.column_dimensions["C"].width = 70
    for letter in "DE"[: len(out.columns)]:
        sheet.column_dimensions[letter].width = 20
    bold = Font(bold=True)

    def line(*values: str | date | Decimal | None, strong: bool = False) -> None:
        cells = []
        for value in values:
            if isinstance(value, str):
                cell = WriteOnlyCell(sheet, ILLEGAL_CHARACTERS_RE.sub("", value))
                cell.data_type = "s"
                cell.quotePrefix = True
            elif isinstance(value, Decimal):
                cell = WriteOnlyCell(sheet, int(value))
                cell.number_format = "#,##0"
            else:
                cell = WriteOnlyCell(sheet, value)
                cell.number_format = "dd/mm/yyyy"
            if strong:
                cell.font = bold
            cells.append(cell)
        sheet.append(cells)

    line(out.company.name, None, None, out.form, strong=True)
    line(out.company.address, None, None, "Kèm theo Thông tư số 58/2026/TT-BTC")
    line(f"Mã số thuế: {out.company.tax_code}")
    line(None)
    line(None, None, out.title.upper(), strong=True)
    line(None, None, out.period)
    line(None, None, f"Đơn vị tính: {out.unit}")
    if not out.confirmed:
        line(None, None, "Phương pháp thuế của năm này chưa hỏi kế toán", strong=True)
    line(None)
    number = "Mã số" if out.code[0] == "b" else "Số hiệu"
    line(number, "Ngày, tháng", "Diễn giải", *(c.label for c in out.columns), strong=True)
    for r in out.rows:
        line(r.no, r.date, r.text, *r.cells, strong=r.kind != "entry")
    line(None)
    for note in out.notes:
        line(None, None, note)
    line(None, None, None, "Ngày .... tháng .... năm ....")
    line(*(x for name in out.signers for x in (name, None)), strong=True)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
