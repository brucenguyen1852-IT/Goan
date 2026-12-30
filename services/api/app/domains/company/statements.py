import asyncio
import csv
import hashlib
import io
import re
import uuid
import zipfile
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from openpyxl import load_workbook
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.core.money import vnd
from app.domains.company.constants import CATEGORIES, INCOME
from app.domains.company.ledger import (
    CLOSING,
    get_fund,
    live,
    lock_ledger,
    logger,
    record_entry,
    signed,
    sync_entries,
)
from app.domains.company.models import CompanyBankLine, CompanyEntry
from app.domains.company.schemas import (
    BankLineEntry,
    BankLineUpdate,
    EntryIn,
    StatementLine,
    StatementOut,
)
from app.domains.contracts.service import fold_name
from app.domains.iam.models import StaffUser

PREVIEW = 200
MAX_COLUMNS = 40
TOO_BIG = Decimal(10**12)
HEADINGS = {
    "date_col": r"\bngay\b|\bdate\b",
    "in_col": r"ghi co|phat sinh co|tien vao|\bcredit\b|^co$",
    "out_col": r"ghi no|phat sinh no|tien ra|\bdebit\b|^no$",
    "amount_col": r"so tien|phat sinh|\bamount\b",
    "text_col": r"dien giai|noi dung|mo ta|description|remark",
    "ref_col": r"tham chieu|but toan|ma giao dich|so giao dich|so gd|chung tu|reference|transaction (no|id)",
}

RELABEL = select(CompanyEntry.id).where(
    CompanyEntry.pair_id.in_(
        select(CompanyEntry.pair_id).where(CompanyEntry.source_kind == CLOSING)
    )
)
SIDE = r"(no|d|debit) ?/ ?(co|c|credit)|loai (gd|giao dich)"


@dataclass
class Columns:
    date_col: int | None = None
    in_col: int | None = None
    out_col: int | None = None
    text_col: int | None = None
    ref_col: int | None = None

    def ready(self) -> bool:
        return None not in (self.date_col, self.in_col, self.text_col)


def _rows(data: bytes) -> Iterator[tuple[Any, ...]]:
    if not data.startswith(b"PK"):
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1258")
        mark = max(",;\t", key=text[:5000].count)
        yield from (tuple(r) for r in csv.reader(io.StringIO(text), delimiter=mark))
        return
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if sum(f.file_size for f in archive.infolist()) > settings.STATEMENT_MAX_UNZIPPED_BYTES:
            raise AppError("Tệp sao kê quá lớn. Tải lại sao kê theo từng tháng")
    book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    try:
        sheet = book.worksheets[0]
        sheet.reset_dimensions()
        yield from sheet.iter_rows(max_col=MAX_COLUMNS, values_only=True)
    finally:
        book.close()


def _width(cells: tuple[Any, ...]) -> int:
    return max((i for i, c in enumerate(cells, 1) if c not in (None, "")), default=0)


def _detect(row: tuple[Any, ...]) -> Columns:
    found: dict[str, int] = {}
    for i, cell in enumerate(row):
        heading = fold_name(str(cell or ""))
        if not heading or "so du" in heading or "balance" in heading or "tai khoan" in heading:
            continue
        for key, pattern in HEADINGS.items():
            if re.search(pattern, heading):
                found.setdefault(key, i)
                break
    amount = found.pop("amount_col", None)
    unsigned = any(re.fullmatch(SIDE, fold_name(str(c or ""))) for c in row)
    if not {"in_col", "out_col"} & set(found) and amount is not None and not unsigned:
        found["in_col"] = amount
    elif "in_col" not in found or "out_col" not in found:
        found.pop("in_col", None)
    return Columns(**found)


def _day(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value or "").strip()
    if m := re.match(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\b", text):
        d, mo, y = m.groups()
    elif m := re.match(r"(\d{4})-(\d{2})-(\d{2})", text):
        y, mo, d = m.groups()
    else:
        return None
    try:
        return date(int(y), int(mo), int(d))
    except ValueError:
        return None


def _money(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        if isinstance(value, int | float):
            return vnd(Decimal(str(value)))
        if re.search(r"\d[eE][+-]?\d", str(value)):
            return None
        text = re.sub(r"[^\d.,()+-]", "", str(value))
        m = re.fullmatch(r"([(+-]?)(\d{1,3}(?:[.,]\d{3})+|\d+)(?:[.,](\d{1,2}))?([)-]?)", text)
        if m is None:
            return None
        amount = vnd(Decimal(f"{re.sub(r'[.,]', '', m[2])}.{m[3] or 0}"))
        return -amount if m[1] in ("(", "-") or m[4] == "-" else amount
    except InvalidOperation:
        return None


def parse(data: bytes, chosen: Columns) -> tuple[list[StatementLine], int]:
    columns, seen = chosen, Counter[str]()
    lines: list[StatementLine] = []
    headings: list[list[str]] = []
    skipped = 0
    too_long = AppError(f"Tệp có hơn {settings.STATEMENT_MAX_ROWS} dòng. Chia nhỏ rồi gửi")
    for n, cells in enumerate(_rows(data)):
        if n > settings.STATEMENT_MAX_ROWS + 50:
            raise too_long
        if not _width(cells):
            continue
        if not columns.ready():
            columns = _detect(cells)
            if not columns.ready() and len(headings) < 30:
                headings.append([str(c or "")[:60] for c in cells[: _width(cells)]])
            continue

        def at(i: int | None, cells: tuple[Any, ...] = cells) -> Any:
            return cells[i] if i is not None and i < len(cells) else None

        day, came, went = _day(at(columns.date_col)), _money(at(columns.in_col)), None
        if columns.out_col is not None:
            went = _money(at(columns.out_col))
            came = (came or Decimal(0)) - abs(went or Decimal(0))
        if day is None or not came or abs(came) >= TOO_BIG:
            skipped += 1
            continue
        if len(lines) == settings.STATEMENT_MAX_ROWS:
            raise too_long
        text = " ".join(str(at(columns.text_col) or "").replace("\x00", "").split())[:500]
        bank_ref = " ".join(str(at(columns.ref_col) or "").replace("\x00", "").split())[:60]
        body = bank_ref or hashlib.sha256(text.encode()).hexdigest()[:32]
        ref = f"{day:%y%m%d} {body} {came}"
        seen[ref] += 1
        if seen[ref] > 1:
            ref = f"{ref} #{seen[ref]}"
        lines.append(
            StatementLine(ref=ref, occurred_on=day, amount=came, content=text, known=False)
        )
    if not columns.ready():
        raise AppError(
            "Không nhận ra cột ngày, số tiền, nội dung. Chọn cột bằng tay rồi gửi lại",
            details={"headings": headings},
        )
    return lines, skipped


async def import_statement(
    db: AsyncSession, fund_id: uuid.UUID, data: bytes, columns: Columns, preview: bool
) -> StatementOut:
    if len(data) > settings.STATEMENT_MAX_BYTES:
        raise AppError("Tệp sao kê lớn hơn 2 MB. Tải lại sao kê theo từng tháng")
    fund = await get_fund(db, fund_id)
    if fund.kind not in ("bank", "escrow"):
        raise AppError("Chỉ tài khoản ngân hàng mới có sao kê")
    try:
        lines, skipped = await asyncio.to_thread(parse, data, columns)
    except AppError:
        raise
    except Exception as exc:
        logger.warning("statement_unreadable kind=%s", type(exc).__name__)
        raise AppError("Không đọc được tệp này. Lưu lại thành .xlsx hoặc .csv rồi gửi") from exc
    await lock_ledger(db)
    old = set(
        await db.scalars(select(CompanyBankLine.ref).where(CompanyBankLine.fund_id == fund.id))
    )
    for line in lines:
        line.known = line.ref in old
    fresh = [x for x in lines if not x.known]
    out = StatementOut(
        lines=lines[:PREVIEW],
        total=len(lines),
        added=0 if preview else len(fresh),
        known=len(lines) - len(fresh),
        skipped=skipped,
        matched=0,
    )
    if preview:
        return out
    db.add_all(CompanyBankLine(fund_id=fund.id, **x.model_dump(exclude={"known"})) for x in fresh)
    await sync_entries(db)
    await db.flush()
    out.matched = await _match(db, fund.id)
    await db.commit()
    return out


async def _match(db: AsyncSession, fund_id: uuid.UUID) -> int:
    lines = list(
        await db.scalars(
            select(CompanyBankLine).where(
                CompanyBankLine.fund_id == fund_id,
                CompanyBankLine.entry_id.is_(None),
                CompanyBankLine.ignored_reason.is_(None),
            )
        )
    )
    linked = select(CompanyBankLine.entry_id).where(CompanyBankLine.entry_id.is_not(None))
    adjusted = select(CompanyEntry.adjusts_id).where(CompanyEntry.adjusts_id.is_not(None))
    found = await db.execute(
        select(CompanyEntry.id, CompanyEntry.occurred_on, signed).where(
            live,
            CompanyEntry.fund_id == fund_id,
            CompanyEntry.adjusts_id.is_(None),
            CompanyEntry.id.not_in(linked),
            CompanyEntry.id.not_in(adjusted),
            CompanyEntry.id.not_in(RELABEL),
        )
    )
    by_amount: dict[Decimal, list[tuple[uuid.UUID, date]]] = {}
    for entry_id, day, amount in found.tuples():
        by_amount.setdefault(vnd(amount), []).append((entry_id, day))
    near = timedelta(days=settings.STATEMENT_MATCH_DAYS)
    choices = [
        [i for i, day in by_amount.get(x.amount, []) if abs(day - x.occurred_on) <= near]
        for x in lines
    ]
    wanted = Counter(i for ids in choices for i in ids)
    matched = 0
    for line, ids in zip(lines, choices, strict=True):
        if len(ids) == 1 and wanted[ids[0]] == 1:
            line.entry_id = ids[0]
            matched += 1
    return matched


async def _line(db: AsyncSession, line_id: uuid.UUID) -> CompanyBankLine:
    await lock_ledger(db)
    row = await db.get(CompanyBankLine, line_id, populate_existing=True)
    if row is None:
        raise NotFoundError("Không tìm thấy dòng sao kê này")
    return row


async def update_line(
    db: AsyncSession, line_id: uuid.UUID, body: BankLineUpdate
) -> CompanyBankLine:
    row = await _line(db, line_id)
    if body.entry_id is not None:
        entry = await db.get(CompanyEntry, body.entry_id)
        if entry is None or entry.voided_at is not None or entry.fund_id != row.fund_id:
            raise ConflictError("Phiếu này đã huỷ hoặc thuộc quỹ khác")
        income = CATEGORIES[entry.category][0] == INCOME
        if (entry.amount if income else -entry.amount) != row.amount:
            raise ConflictError("Số tiền trên phiếu khác số tiền trên sao kê")
        if await db.scalar(RELABEL.where(CompanyEntry.id == entry.id)):
            raise ConflictError(
                "Phiếu này chỉ chuyển mục tiền về chưa khớp, không có tiền ra vào tài khoản. "
                "Khớp với phiếu Tiền về tài khoản"
            )
        if await db.scalar(
            select(CompanyBankLine.id).where(
                CompanyBankLine.entry_id == entry.id, CompanyBankLine.id != row.id
            )
        ):
            raise ConflictError("Phiếu này đã khớp với một dòng sao kê khác")
    row.entry_id, row.ignored_reason = body.entry_id, body.ignored_reason
    await db.commit()
    return row


async def book_line(
    db: AsyncSession, staff: StaffUser, line_id: uuid.UUID, body: BankLineEntry
) -> CompanyEntry:
    row = await _line(db, line_id)
    if row.entry_id is not None:
        raise ConflictError("Dòng này đã khớp với một phiếu rồi")
    if (CATEGORIES.get(body.category, ("",))[0] == INCOME) != (row.amount > 0):
        raise AppError("Loại thu chi không đúng chiều tiền của dòng sao kê")
    try:
        typed = EntryIn(
            occurred_on=row.occurred_on,
            amount=abs(row.amount),
            fund_id=row.fund_id,
            **body.model_dump(),
        )
    except ValidationError as exc:
        raise AppError(exc.errors()[0]["msg"].removeprefix("Value error, ")) from exc
    entry = await record_entry(db, staff, typed)
    row.entry_id, row.ignored_reason = entry.id, None
    await db.commit()
    return entry
