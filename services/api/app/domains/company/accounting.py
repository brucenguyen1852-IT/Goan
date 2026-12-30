import re
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Form, Path, Query, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import AppError
from app.database import get_db
from app.deps import get_current_staff, require_permission
from app.domains.approvals import service as approvals
from app.domains.company import bills, books, ledger, periods, requests, statements
from app.domains.company.models import CompanyBankLine, CompanyBill, CompanyEntry, CompanyFund
from app.domains.company.router import LEDGER_READ, LEDGER_WRITE, entries_out
from app.domains.company.schemas import (
    PERIOD,
    BankLineEntry,
    BankLineOut,
    BankLineUpdate,
    BillIn,
    BillOut,
    BillPay,
    BookInfo,
    BookOut,
    DebtBoard,
    EntryOut,
    FundIn,
    FundOut,
    FundTransferIn,
    PayFrom,
    PeriodDetail,
    PeriodOut,
    RequestApprove,
    RequestIn,
    RequestOut,
    RequestReject,
    StatementOut,
    TaxYearIn,
    TaxYearOut,
    VoidRequest,
)
from app.domains.iam.models import StaffUser

router = APIRouter(prefix="/ops/company", tags=["ops-company"])

APPROVE = "company:request:approve"
REOPEN = "company:period:reopen"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
BookCode = Literal["s1", "s2a", "s2b", "s2c", "s2d", "s3a", "s3b", "b01", "b02"]

TaxYear = Annotated[int, Path(ge=ledger.FIRST_DAY.year, le=2100)]
Year = Query(ge=ledger.FIRST_DAY.year, le=2100)
YearOrNext = Query(default=None, ge=ledger.FIRST_DAY.year, le=2100)
Read = Depends(require_permission(LEDGER_READ))
Write = Depends(require_permission(LEDGER_WRITE))
Db = Depends(get_db)


@router.get("/funds", response_model=list[FundOut])
async def list_funds(db: AsyncSession = Db, _: StaffUser = Read) -> list[FundOut]:
    """Các quỹ và số dư trên sổ. Quỹ đã ngừng dùng đứng cuối."""
    await ledger.sync(db)
    held = await ledger.fund_balances(db)
    rows = await db.scalars(
        select(CompanyFund).order_by(
            CompanyFund.archived_at.is_not(None), CompanyFund.created_at, CompanyFund.name
        )
    )
    return [_fund_out(f, held) for f in rows]


def _fund_out(row: CompanyFund, held: dict) -> FundOut:
    out = FundOut.model_validate(row)
    out.balance = held.get(row.id, out.balance)
    return out


@router.post("/funds", response_model=FundOut, status_code=status.HTTP_201_CREATED)
async def add_fund(body: FundIn, db: AsyncSession = Db, _: StaffUser = Write) -> FundOut:
    return _fund_out(await ledger.save_fund(db, body), {})


@router.put("/funds/{fund_id}", response_model=FundOut)
async def edit_fund(
    fund_id: uuid.UUID, body: FundIn, db: AsyncSession = Db, _: StaffUser = Write
) -> FundOut:
    """Đổi tên, đặt làm mặc định, hoặc ngừng dùng khi số dư bằng 0."""
    row = await ledger.save_fund(db, body, fund_id)
    return _fund_out(row, await ledger.fund_balances(db))


@router.post("/transfers", response_model=list[EntryOut], status_code=status.HTTP_201_CREATED)
async def add_transfer(
    body: FundTransferIn, db: AsyncSession = Db, staff: StaffUser = Write
) -> list[EntryOut]:
    """Chuyển tiền giữa hai quỹ của công ty: hai phiếu cùng `pair_id`, không tính vào lãi lỗ."""
    return await entries_out(db, await ledger.transfer(db, staff, body), warn=True)


@router.get("/periods", response_model=list[PeriodOut])
async def list_periods(
    year: int | None = YearOrNext, db: AsyncSession = Db, _: StaffUser = Read
) -> list[PeriodOut]:
    """Từng tháng trong năm: đã khoá sổ chưa, số lúc khoá và số bây giờ.

    Không nói năm nào thì trả năm có tháng cũ nhất đang chờ khoá.
    """
    await ledger.sync(db)
    return await periods.list_periods(db, year)


@router.get("/periods/{period}", response_model=PeriodDetail)
async def get_period(period: str, db: AsyncSession = Db, _: StaffUser = Read) -> PeriodDetail:
    """Kèm những việc nên xem lại trước khi khoá."""
    await ledger.sync(db)
    return await periods.period_detail(db, _period(period))


def _period(period: str) -> str:
    if not re.fullmatch(PERIOD, period):
        raise AppError("Tháng phải ở dạng 2027-01")
    return period


@router.post("/periods/{period}/close", response_model=PeriodDetail)
async def close_period(
    period: str, db: AsyncSession = Db, staff: StaffUser = Write
) -> PeriodDetail:
    """Khoá sổ một tháng đã hết. Sau đó không ghi, sửa, huỷ gì trong tháng này được nữa."""
    return await periods.close(db, staff, _period(period))


@router.post("/periods/{period}/reopen", response_model=PeriodDetail)
async def reopen_period(
    period: str,
    body: VoidRequest,
    db: AsyncSession = Db,
    staff: StaffUser = Depends(require_permission(REOPEN)),
) -> PeriodDetail:
    """Chỉ mở lại được tháng khoá gần nhất, và phải ghi lý do."""
    return await periods.reopen(db, staff, _period(period), body.reason)


@router.get("/tax-years/{year}", response_model=TaxYearOut)
async def get_tax_year(year: TaxYear, db: AsyncSession = Db, _: StaffUser = Read) -> TaxYearOut:
    return await periods.tax_year(db, year)


@router.put("/tax-years/{year}", response_model=TaxYearOut)
async def save_tax_year(
    year: TaxYear, body: TaxYearIn, db: AsyncSession = Db, staff: StaffUser = Write
) -> TaxYearOut:
    """Phương pháp thuế của một năm. Lưu là xác nhận đã hỏi kế toán."""
    return await periods.save_tax_year(db, staff, year, body)


@router.get("/bills", response_model=list[BillOut])
async def list_bills(
    direction: Literal["receivable", "payable"] | None = None,
    unpaid: bool = False,
    db: AsyncSession = Db,
    _: StaffUser = Read,
) -> list[BillOut]:
    """Hoá đơn phải thu, phải trả. Tới hạn sớm đứng trước."""
    stmt = select(CompanyBill).order_by(
        CompanyBill.due_on.is_(None), CompanyBill.due_on, CompanyBill.issued_on
    )
    if direction:
        stmt = stmt.where(CompanyBill.direction == direction)
    out = await bills.bills_out(db, list(await db.scalars(stmt)))
    return [b for b in out if b.left > 0] if unpaid else out


@router.post("/bills", response_model=BillOut, status_code=status.HTTP_201_CREATED)
async def add_bill(body: BillIn, db: AsyncSession = Db, staff: StaffUser = Write) -> BillOut:
    """Hoá đơn tính vào lãi lỗ theo ngày hoá đơn, còn tiền ghi sổ khi thu hoặc trả."""
    return (await bills.bills_out(db, [await bills.add_bill(db, staff, body)]))[0]


@router.post("/bills/{bill_id}/pay", response_model=BillOut)
async def pay_bill(
    bill_id: uuid.UUID, body: BillPay, db: AsyncSession = Db, staff: StaffUser = Write
) -> BillOut:
    """Thu hoặc trả một phần hay hết hoá đơn. Không quá số còn lại."""
    return (await bills.bills_out(db, [await bills.pay_bill(db, staff, bill_id, body)]))[0]


@router.post("/bills/{bill_id}/void", response_model=BillOut)
async def void_bill(
    bill_id: uuid.UUID, body: VoidRequest, db: AsyncSession = Db, staff: StaffUser = Write
) -> BillOut:
    """Huỷ hoá đơn chưa trả. Tháng đã khoá thì ghi một bản điều chỉnh số âm vào hôm nay."""
    row = await bills.void_bill(db, staff, bill_id, body.reason)
    return (await bills.bills_out(db, [row]))[0]


@router.get("/debts", response_model=DebtBoard)
async def list_debts(db: AsyncSession = Db, _: StaffUser = Read) -> DebtBoard:
    """Ai đang nợ công ty và công ty đang nợ ai, tính cả hoá đơn, ví tài xế, ký quỹ, hoa hồng quán."""
    return await bills.debts(db)


@router.post("/funds/{fund_id}/statement", response_model=StatementOut)
async def import_statement(
    fund_id: uuid.UUID,
    file: UploadFile,
    preview: bool = Form(default=False),
    date_col: int | None = Form(default=None, ge=0, le=39),
    in_col: int | None = Form(default=None, ge=0, le=39),
    out_col: int | None = Form(default=None, ge=0, le=39),
    text_col: int | None = Form(default=None, ge=0, le=39),
    ref_col: int | None = Form(default=None, ge=0, le=39),
    db: AsyncSession = Db,
    _: StaffUser = Write,
) -> StatementOut:
    """Nhập sao kê .xlsx hoặc .csv. Nhập trùng kỳ không thêm hai lần. Không nhận ra cột thì lỗi kèm `headings` để chọn tay, cột đếm từ 0."""
    data = await file.read(settings.STATEMENT_MAX_BYTES + 1)
    columns = statements.Columns(date_col, in_col, out_col, text_col, ref_col)
    return await statements.import_statement(db, fund_id, data, columns, preview)


@router.get("/funds/{fund_id}/bank-lines", response_model=list[BankLineOut])
async def list_bank_lines(
    fund_id: uuid.UUID,
    period: str | None = Query(default=None, pattern=PERIOD),
    open_only: bool = False,
    db: AsyncSession = Db,
    _: StaffUser = Read,
) -> list[BankLineOut]:
    """Dòng sao kê của một tài khoản, mới nhất trước. `open_only` là chỉ dòng chưa khớp."""
    stmt = (
        select(CompanyBankLine, CompanyEntry.voucher_no)
        .outerjoin(CompanyEntry, CompanyEntry.id == CompanyBankLine.entry_id)
        .where(CompanyBankLine.fund_id == fund_id)
        .order_by(CompanyBankLine.occurred_on.desc(), CompanyBankLine.ref)
    )
    if period:
        first, after = ledger.month_days(period)
        stmt = stmt.where(CompanyBankLine.occurred_on >= first, CompanyBankLine.occurred_on < after)
    if open_only:
        stmt = stmt.where(
            CompanyBankLine.entry_id.is_(None), CompanyBankLine.ignored_reason.is_(None)
        )
    out = []
    for row, voucher_no in (await db.execute(stmt)).tuples():
        item = BankLineOut.model_validate(row)
        item.voucher_no = voucher_no
        out.append(item)
    return out


@router.put("/bank-lines/{line_id}", response_model=BankLineOut)
async def edit_bank_line(
    line_id: uuid.UUID, body: BankLineUpdate, db: AsyncSession = Db, _: StaffUser = Write
) -> CompanyBankLine:
    """Khớp với một phiếu, bỏ qua kèm lý do, hoặc gửi trống cả hai để gỡ ra."""
    return await statements.update_line(db, line_id, body)


@router.post("/bank-lines/{line_id}/entry", response_model=EntryOut, status_code=201)
async def book_bank_line(
    line_id: uuid.UUID, body: BankLineEntry, db: AsyncSession = Db, staff: StaffUser = Write
) -> EntryOut:
    """Ghi một phiếu mới từ dòng sao kê, cùng ngày, cùng số tiền, rồi khớp luôn."""
    row = await statements.book_line(db, staff, line_id, body)
    return (await entries_out(db, [row], warn=True))[0]


@router.get("/books", response_model=list[BookInfo])
async def list_books(
    year: int = Year, db: AsyncSession = Db, _: StaffUser = Read
) -> list[BookInfo]:
    """Sổ và báo cáo theo Thông tư 58/2026, kèm sổ nào phải giữ với cách tính thuế của năm."""
    return await books.list_books(db, year)


@router.get("/books/{code}.xlsx", response_class=Response)
async def export_book(
    code: BookCode,
    year: int = Year,
    month: int | None = Query(default=None, ge=1, le=12),
    fund_id: uuid.UUID | None = None,
    db: AsyncSession = Db,
    _: StaffUser = Read,
) -> Response:
    await ledger.sync(db)
    out = await books.book(db, code, year, month, fund_id)
    name = f"{code}-{year}{f'-{month:02d}' if month else ''}.xlsx"
    return Response(
        books.to_xlsx(out),
        media_type=XLSX,
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/books/{code}", response_model=BookOut)
async def get_book(
    code: BookCode,
    year: int = Year,
    month: int | None = Query(default=None, ge=1, le=12),
    fund_id: uuid.UUID | None = None,
    db: AsyncSession = Db,
    _: StaffUser = Read,
) -> BookOut:
    """Một sổ của cả năm hoặc một tháng. `fund_id` chỉ dùng cho S2d."""
    await ledger.sync(db)
    return await books.book(db, code, year, month, fund_id)


@router.get("/requests", response_model=list[RequestOut])
async def list_requests(
    state: Literal[
        "pending",
        "to_pay",
        "paid",
        "advanced",
        "settled",
        "approved",
        "rejected",
        "cancelled",
        "expired",
    ]
    | None = None,
    mine: bool = False,
    db: AsyncSession = Db,
    staff: StaffUser = Depends(get_current_staff),
) -> list[RequestOut]:
    """Người thường chỉ thấy đề xuất của mình, kế toán thấy thêm đề xuất tiền đã duyệt, người duyệt thấy hết."""
    return await requests.list_requests(db, staff, state, mine)


async def _request_out(db: AsyncSession, staff: StaffUser, request_id: uuid.UUID) -> RequestOut:
    row = await requests.get(db, staff, request_id)
    return (await requests.requests_out(db, staff, [row]))[0]


@router.post("/requests", response_model=RequestOut, status_code=status.HTTP_201_CREATED)
async def add_request(
    body: RequestIn, db: AsyncSession = Db, staff: StaffUser = Depends(get_current_staff)
) -> RequestOut:
    """Ai cũng tạo được: chi, mua, tạm ứng, nghỉ phép. Nghỉ phép cần tài khoản đã gắn với hồ sơ nhân viên."""
    row = await requests.create(db, staff, body)
    return (await requests.requests_out(db, staff, [row]))[0]


@router.get("/requests/{request_id}", response_model=RequestOut)
async def get_request(
    request_id: uuid.UUID, db: AsyncSession = Db, staff: StaffUser = Depends(get_current_staff)
) -> RequestOut:
    return await _request_out(db, staff, request_id)


@router.post("/requests/{request_id}/approve", response_model=RequestOut)
async def approve_request(
    request_id: uuid.UUID,
    body: RequestApprove,
    db: AsyncSession = Db,
    staff: StaffUser = Depends(require_permission(APPROVE)),
) -> RequestOut:
    """Duyệt. Kèm `fund_id` thì ghi phiếu chi luôn, không thì chờ kế toán chi. Không tự duyệt đề xuất của mình."""
    await requests.approve(db, staff, request_id, body)
    return await _request_out(db, staff, request_id)


@router.post("/requests/{request_id}/reject", response_model=RequestOut)
async def reject_request(
    request_id: uuid.UUID,
    body: RequestReject,
    db: AsyncSession = Db,
    staff: StaffUser = Depends(require_permission(APPROVE)),
) -> RequestOut:
    row = await requests.get(db, staff, request_id)
    await approvals.reject(db, row, staff, body.note)
    return await _request_out(db, staff, request_id)


@router.post("/requests/{request_id}/cancel", response_model=RequestOut)
async def cancel_request(
    request_id: uuid.UUID, db: AsyncSession = Db, staff: StaffUser = Depends(get_current_staff)
) -> RequestOut:
    """Rút lại đề xuất của chính mình khi chưa ai quyết."""
    await approvals.cancel(db, await requests.get(db, staff, request_id), staff)
    return await _request_out(db, staff, request_id)


@router.post("/requests/{request_id}/pay", response_model=RequestOut)
async def pay_request(
    request_id: uuid.UUID, body: PayFrom, db: AsyncSession = Db, staff: StaffUser = Write
) -> RequestOut:
    """Chi tiền cho đề xuất đã duyệt, đúng một lần. Tạm ứng thì tiền sang quỹ Tiền tạm ứng."""
    await requests.pay(db, staff, request_id, body)
    return await _request_out(db, staff, request_id)
