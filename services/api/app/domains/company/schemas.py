from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    model_validator,
)

from app.core.money import MAX_VND, vnd
from app.domains.company.constants import BILLABLE, CATEGORIES, INCOME, NOT_PROFIT

NO_NUL = r"^[^\x00]*$"
PERIOD = r"^20\d\d-(0[1-9]|1[0-2])$"
PHONE = r"^\+?[\d .-]{8,18}$"


def _trim(v: object) -> object:
    return v.replace("\x00", "").strip() if isinstance(v, str) else v


def _blank(v: object) -> object:
    return _trim(v) or None if isinstance(v, str) else v


def _one_line(v: object) -> object:
    return " ".join(v.replace("\x00", "").split()) if isinstance(v, str) else v


Day = date
Text = Annotated[str, BeforeValidator(_trim)]
Line = Annotated[str, BeforeValidator(_one_line)]
Optional = Annotated[str | None, BeforeValidator(_blank)]
Vnd = Annotated[Decimal, Field(ge=0, le=MAX_VND, max_digits=12, decimal_places=0)]
Percent = Annotated[Decimal, Field(ge=0, lt=100, decimal_places=2)]
Dong = Annotated[Decimal, AfterValidator(vnd)]
Days = Annotated[Decimal, Field(ge=0, le=31, multiple_of=Decimal("0.5"))]
DayCount = Annotated[Decimal, AfterValidator(lambda v: v.quantize(Decimal("0.1")))]
Department = Literal[
    "management", "accounting", "people", "legal", "sales", "marketing", "call_center", "tech"
]

Channel = Literal["facebook", "zalo", "tiktok", "google", "print", "partner", "other"]


class _Row(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime


def _vat_inside(amount: Decimal, rate: Decimal | None, vat: Decimal | None) -> Decimal | None:
    if vat is None and rate is not None:
        return vnd(amount * rate / (100 + rate))
    if vat is not None and vat >= amount:
        raise ValueError("Tiền thuế GTGT phải nhỏ hơn tổng tiền")
    return vat


class _Vat(BaseModel):
    vat_rate: Percent | None = Field(default=None, description="Thuế suất GTGT trên hoá đơn, %")
    vat_amount: Vnd | None = Field(
        default=None, description="Tiền thuế nằm trong tổng; bỏ trống thì tính theo thuế suất"
    )


class EntryIn(_Vat):
    occurred_on: date
    category: str = Field(max_length=24)
    amount: Vnd = Field(gt=0)
    description: Text = Field(min_length=3, max_length=300)
    counterparty: Optional = Field(default=None, max_length=160)
    invoice_no: Optional = Field(default=None, max_length=60)
    channel: Channel | None = Field(default=None, description="Chỉ dùng cho loại Quảng cáo")
    fund_id: uuid.UUID | None = Field(default=None, description="Bỏ trống là tài khoản mặc định")
    request_id: uuid.UUID | None = Field(
        default=None, description="Đề xuất tạm ứng, bắt buộc khi chi từ quỹ Tiền tạm ứng"
    )

    @model_validator(mode="after")
    def _consistent(self) -> EntryIn:
        if self.channel and self.category != "marketing":
            raise ValueError("Chỉ khoản quảng cáo mới chọn kênh")
        self.vat_amount = _vat_inside(self.amount, self.vat_rate, self.vat_amount)
        if self.vat_amount and self.category in NOT_PROFIT:
            raise ValueError("Loại này không có thuế GTGT")
        return self


class EntryOut(_Row):
    voucher_no: str
    occurred_on: date
    category: str
    amount: Dong
    description: str
    counterparty: str | None
    invoice_no: str | None
    channel: str | None
    created_by: uuid.UUID | None
    created_by_name: str | None = None
    voided_at: datetime | None
    void_reason: str | None
    files: int = Field(default=0, description="Số tệp chứng từ đã đính kèm")
    fund_id: uuid.UUID
    fund_name: str = ""
    label: str = Field(default="", description="Tên loại thu chi")
    income: bool = Field(default=False, description="Tiền vào; số âm là phiếu điều chỉnh")
    vat_rate: Decimal | None
    vat_amount: Dong | None
    bill_id: uuid.UUID | None
    request_id: uuid.UUID | None
    pair_id: uuid.UUID | None = Field(description="Hai nửa của một lần chuyển quỹ có cùng mã")
    adjusts_id: uuid.UUID | None = Field(description="Phiếu gốc mà phiếu điều chỉnh này sửa")
    warning: str | None = Field(default=None, description="Ví dụ tài khoản đang âm trên sổ")
    can_void: bool = Field(
        default=False, description="Còn huỷ được: chưa huỷ, chưa điều chỉnh, không do ví tự ghi"
    )


class VoidRequest(BaseModel):
    reason: Text = Field(min_length=5, max_length=300)


class FundIn(BaseModel):
    name: Text = Field(min_length=2, max_length=80)
    kind: Literal["cash", "bank", "escrow"]
    bank_bin: Optional = Field(default=None, pattern=r"^\d{6}$")
    account_no: Optional = Field(default=None, pattern=r"^[0-9A-Za-z]{4,20}$")
    is_default: bool = False
    archived: bool = False


class FundOut(_Row):
    name: str
    kind: str
    bank_bin: str | None
    account_no: str | None
    is_default: bool
    archived_at: datetime | None
    balance: Dong = Decimal("0")


class FundTransferIn(BaseModel):
    from_fund_id: uuid.UUID
    to_fund_id: uuid.UUID
    amount: Vnd = Field(gt=0)
    occurred_on: date
    description: Optional = Field(default=None, max_length=300)
    request_id: uuid.UUID | None = Field(
        default=None, description="Đề xuất tạm ứng, bắt buộc khi trả lại tiền tạm ứng thừa"
    )


class PeriodTotals(BaseModel):
    income: Dong
    expense: Dong
    profit: Dong
    money: Dong = Field(description="Tổng số dư mọi quỹ cuối tháng")


class PeriodOut(BaseModel):
    period: str
    closed: bool
    closed_at: datetime | None = None
    closed_by_name: str | None = None
    snapshot: PeriodTotals | None = Field(default=None, description="Số lúc khoá sổ")
    now: PeriodTotals
    drift: bool = Field(default=False, description="Số bây giờ khác số lúc khoá")
    is_next: bool = Field(default=False, description="Tháng cũ nhất đang chờ khoá sổ")


class PeriodDetail(PeriodOut):
    warnings: list[str] = Field(description="Nên xem trước khi khoá, không chặn việc khoá")


class TaxYearIn(BaseModel):
    vat_method: Literal["percent", "deduction"]
    cit_method: Literal["percent", "income"]
    vat_percent: Percent
    cit_percent: Percent
    output_vat_rate: Percent
    cit_rate: Percent
    revenue_basis: Literal["commission", "fare"]


class TaxYearOut(TaxYearIn):
    model_config = ConfigDict(from_attributes=True)

    year: int
    confirmed: bool = Field(description="Sai là chưa ai hỏi kế toán, đang dùng số mặc định")
    confirmed_at: datetime | None = None
    confirmed_by_name: str | None = None


class BillIn(_Vat):
    direction: Literal["receivable", "payable"]
    counterparty: Line = Field(min_length=2, max_length=160)
    tax_code: Optional = Field(default=None, max_length=20)
    description: Text = Field(min_length=3, max_length=300)
    category: str = Field(max_length=24)
    amount: Vnd = Field(gt=0)
    invoice_no: Optional = Field(default=None, max_length=60)
    issued_on: date
    due_on: date | None = None

    @model_validator(mode="after")
    def _consistent(self) -> BillIn:
        self.vat_amount = _vat_inside(self.amount, self.vat_rate, self.vat_amount)
        way = "receivable" if CATEGORIES.get(self.category, ("",))[0] == INCOME else "payable"
        if self.category not in BILLABLE or way != self.direction:
            raise ValueError("Loại thu chi không hợp với hoá đơn này")
        if self.due_on and self.due_on < self.issued_on:
            raise ValueError("Hạn trả không được trước ngày hoá đơn")
        return self


class BillInvoice(BaseModel):
    id: uuid.UUID
    state: str
    invoice_no: str | None


class BillOut(_Row):
    direction: str
    counterparty: str
    tax_code: str | None
    description: str
    category: str
    label: str = ""
    amount: Dong
    vat_rate: Decimal | None
    vat_amount: Dong | None
    invoice_no: str | None
    issued_on: date
    due_on: date | None
    voided_at: datetime | None
    void_reason: str | None
    paid: Dong = Decimal("0")
    left: Dong = Decimal("0")
    overdue: bool = False
    adjusts_id: uuid.UUID | None = Field(description="Hoá đơn gốc mà bản điều chỉnh âm này sửa")
    invoice: BillInvoice | None = Field(
        default=None, description="Hoá đơn điện tử đang gắn, có rồi thì không lập thêm"
    )


class BillPay(BaseModel):
    amount: Vnd = Field(gt=0)
    paid_on: date
    fund_id: uuid.UUID | None = Field(default=None, description="Bỏ trống là tài khoản mặc định")


class DebtItem(BaseModel):
    kind: Literal[
        "bill", "driver_debt", "advance", "driver_wallet", "payout", "escrow", "partner", "loose"
    ]
    id: uuid.UUID | None = None
    name: str
    detail: str
    amount: Dong
    due_on: date | None = None
    overdue: bool = False


class DebtBoard(BaseModel):
    owed_to_us: list[DebtItem]
    we_owe: list[DebtItem]
    total_owed_to_us: Dong
    total_we_owe: Dong


class BankLineOut(_Row):
    fund_id: uuid.UUID
    ref: str
    occurred_on: date
    amount: Dong = Field(description="Dương là tiền vào, âm là tiền ra")
    content: str
    entry_id: uuid.UUID | None
    voucher_no: str | None = None
    ignored_reason: str | None


class StatementLine(BaseModel):
    ref: str
    occurred_on: date
    amount: Dong
    content: str
    known: bool = Field(description="Dòng này đã nhập từ lần trước")


class StatementOut(BaseModel):
    lines: list[StatementLine] = Field(description="Tối đa 200 dòng đầu, để xem trước")
    total: int
    added: int
    known: int
    skipped: int = Field(description="Dòng không có ngày hoặc số tiền, ví dụ dòng cộng")
    matched: int = Field(description="Số dòng vừa tự khớp với phiếu trên sổ")


class BankLineUpdate(BaseModel):
    entry_id: uuid.UUID | None = Field(default=None, description="Phiếu có cùng quỹ, cùng số tiền")
    ignored_reason: Optional = Field(default=None, min_length=5, max_length=300)

    @model_validator(mode="after")
    def _one_choice(self) -> BankLineUpdate:
        if self.entry_id and self.ignored_reason:
            raise ValueError("Khớp với phiếu hoặc bỏ qua, không làm cả hai")
        return self


class BankLineEntry(_Vat):
    category: str = Field(max_length=24)
    description: Text = Field(min_length=3, max_length=300)
    counterparty: Optional = Field(default=None, max_length=160)
    invoice_no: Optional = Field(default=None, max_length=60)
    channel: Channel | None = None


class BookColumn(BaseModel):
    key: str
    label: str


class BookRow(BaseModel):
    kind: Literal["open", "group", "entry", "sum", "tax", "close"]
    no: str = ""
    date: Day | None = None
    text: str
    cells: list[Dong | None] = Field(description="Theo đúng thứ tự `columns`")


class BookPart(BaseModel):
    code: str = Field(description="Mã số trên B01 mà khoản này nằm trong")
    label: str
    amount: Dong


class BookOut(BaseModel):
    code: str
    form: str = Field(description="Ví dụ Mẫu số S2b-DNSN")
    title: str
    period: str
    unit: str = "Đồng Việt Nam"
    company: CompanyProfile
    columns: list[BookColumn]
    rows: list[BookRow]
    signers: list[str]
    confirmed: bool = Field(description="Sai thì in chữ: phương pháp thuế chưa hỏi kế toán")
    notes: list[str] = []
    parts: list[BookPart] = Field(default=[], description="B01: từng khoản tạo nên các mã số")
    gap: Dong | None = Field(default=None, description="B01: tổng tài sản trừ tổng nguồn vốn")


class BookInfo(BaseModel):
    code: str
    form: str
    title: str
    applies: bool
    reason: str | None = Field(default=None, description="Vì sao năm nay không cần giữ sổ này")
    fund_id: uuid.UUID | None = None
    fund_name: str | None = None


RequestKind = Literal["expense", "purchase", "advance", "leave"]


class RequestIn(BaseModel):
    kind: RequestKind
    reason: Text = Field(min_length=10, max_length=1000)
    amount: Vnd | None = Field(default=None, gt=0)
    payee: Optional = Field(default=None, max_length=160)
    category: str | None = Field(default=None, max_length=24)
    needed_on: date | None = None
    from_on: date | None = None
    to_on: date | None = None
    days: Days | None = Field(default=None, gt=0, description="Số ngày nghỉ, có thể lẻ nửa ngày")
    leave_kind: Literal["paid", "unpaid", "sick"] | None = None

    @model_validator(mode="after")
    def _complete(self) -> RequestIn:
        if self.kind == "leave":
            if not (self.from_on and self.to_on and self.days and self.leave_kind):
                raise ValueError("Đơn nghỉ cần ngày bắt đầu, ngày kết thúc, số ngày và loại nghỉ")
            if not 0 <= (self.to_on - self.from_on).days < 366:
                raise ValueError("Ngày kết thúc phải sau ngày bắt đầu")
            if self.days > (self.to_on - self.from_on).days + 1:
                raise ValueError("Số ngày nghỉ nhiều hơn khoảng ngày đã chọn")
            return self
        if self.amount is None or self.payee is None:
            raise ValueError("Đề xuất tiền cần số tiền và người nhận")
        if self.kind != "advance" and (
            self.category not in BILLABLE or CATEGORIES[self.category][0] == INCOME
        ):
            raise ValueError("Chọn loại chi cho đề xuất này")
        return self


class RequestOut(BaseModel):
    id: uuid.UUID
    kind: str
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
    mine: bool
    requested_by_name: str
    reason: str
    amount: Dong | None
    payee: str | None = None
    category: str | None = None
    label: str | None = None
    needed_on: date | None = None
    from_on: date | None = None
    to_on: date | None = None
    days: Decimal | None = None
    leave_kind: str | None = None
    decided_by_name: str | None
    decided_at: datetime | None
    decision_note: str | None
    created_at: datetime
    expires_at: datetime
    files: int = 0
    advanced: Dong = Field(default=Decimal("0"), description="Tạm ứng: đã đưa")
    spent: Dong = Field(default=Decimal("0"), description="Tạm ứng: đã chi có chứng từ")
    returned: Dong = Field(default=Decimal("0"), description="Tạm ứng: đã trả lại")
    left: Dong = Field(default=Decimal("0"), description="Tạm ứng: còn phải quyết toán")


class PayFrom(BaseModel):
    fund_id: uuid.UUID
    paid_on: date


class RequestApprove(BaseModel):
    note: Optional = Field(default=None, max_length=1000)
    fund_id: uuid.UUID | None = Field(
        default=None, description="Chọn quỹ là chi luôn; bỏ trống thì chờ kế toán chi"
    )
    paid_on: date | None = None


class RequestReject(BaseModel):
    note: Text = Field(min_length=5, max_length=1000)


class ReportLine(BaseModel):
    code: str
    label: str
    amount: Dong


class HeldMoney(BaseModel):
    escrow: Dong = Field(description="Ký quỹ của tài xế, GoAn giữ hộ")
    driver_wallets: Dong = Field(description="GoAn còn phải trả tài xế")
    driver_debts: Dong = Field(description="Tài xế còn nợ GoAn")
    partner_commissions: Dong = Field(description="Hoa hồng còn nợ quán")


class CompanyReport(BaseModel):
    period: str
    trips: int
    fares: Dong
    income: list[ReportLine]
    expense: list[ReportLine]
    total_income: Dong
    total_expense: Dong
    profit: Dong = Field(description="Trước thuế, chưa trừ dự phòng bảo hiểm")
    insurance_reserve: Dong
    outside: list[ReportLine] = Field(description="Tiền vào ra nhưng không phải lãi lỗ")
    held: HeldMoney = Field(description="Số dư ngay lúc này, không theo tháng")


class MonthTotal(BaseModel):
    period: str
    income: Dong
    expense: Dong
    profit: Dong


class CompanyProfile(BaseModel):
    """Tiêu đề in trên phiếu và báo cáo, lấy từ các dòng COMPANY_ trên máy chủ."""

    name: str
    tax_code: str
    address: str
    email: str
    hotline: str
    website: str


class TodayItem(BaseModel):
    code: str
    label: str
    count: int
    to: str = Field(description="Trang Console để xử lý")


class NightTotal(BaseModel):
    day: date = Field(description="Ngày bắt đầu, tính từ 6 giờ sáng")
    trips: int
    kept: Dong = Field(description="Hoa hồng còn lại sau khi trừ voucher GoAn bù")


class InboxItem(BaseModel):
    kind: Literal["payslip", "campaign", "voucher", "payout", "request"]
    id: str
    title: str
    detail: str
    amount: Dong | None = None
    at: datetime
    seen: str | None = Field(default=None, description="Gửi lại khi duyệt voucher")
    blocked: str | None = Field(default=None, description="Vì sao người đang xem không tự duyệt")


Contract = Literal["probation", "fixed", "indefinite", "part_time", "service"]
Exempt = Literal["pension", "elsewhere"]


class PayTerms(BaseModel):
    before: str
    contract_type: Contract
    contract_ends_on: date | None
    base_salary: Decimal | None
    insurance_salary: Decimal | None
    dependants: int
    insurance_exempt: Exempt | None
    tax_commitment: bool
    work_week: str


class EmployeeIn(BaseModel):
    full_name: Text = Field(min_length=2, max_length=120)
    department: Department
    position: Text = Field(min_length=2, max_length=120)
    phone: Optional = Field(default=None, pattern=PHONE)
    contract_type: Contract
    start_on: date
    contract_ends_on: date | None = None
    left_on: date | None = None
    base_salary: Vnd | None = Field(default=None, description="Bỏ trống là giữ mức đang có")
    note: Optional = Field(default=None, max_length=500)
    staff_id: uuid.UUID | None = Field(default=None, description="Tài khoản Console của người này")
    insurance_salary: Vnd | None = Field(
        default=None, description="Lương đóng bảo hiểm; null là theo mức lương, bỏ trống là giữ"
    )
    dependants: int = Field(default=0, ge=0, le=20, description="Bỏ trống là giữ số đang có")
    insurance_exempt: Exempt | None = Field(
        default=None, description="Đang hưởng lương hưu, hoặc đã đóng bảo hiểm ở công ty khác"
    )
    tax_commitment: bool = Field(default=False, description="Đã nộp cam kết 08/CK-TNCN")
    work_week: str = Field(
        default="1111110", pattern=r"^[01]{7}$", description="Thứ hai tới chủ nhật, 1 là đi làm"
    )
    terms_from: str | None = Field(
        default=None,
        pattern=PERIOD,
        description="Hợp đồng, lương mới áp dụng từ tháng nào. Không đổi mức mà gửi tháng khác là "
        "dời lần đổi gần nhất sang tháng đó; bỏ trống là tháng này",
    )
    seen: datetime | None = Field(
        default=None, description="`updated_at` của bản người sửa đang xem"
    )

    @model_validator(mode="after")
    def _dates(self) -> EmployeeIn:
        for end in (self.contract_ends_on, self.left_on):
            if end is not None and end < self.start_on:
                raise ValueError("Ngày kết thúc phải sau ngày vào làm")
        if "1" not in self.work_week:
            raise ValueError("Chọn ít nhất một ngày làm việc trong tuần")
        return self


class EmployeeOut(_Row):
    updated_at: datetime
    full_name: str
    department: str
    position: str
    phone: str | None
    contract_type: str
    start_on: date
    contract_ends_on: date | None
    left_on: date | None
    base_salary: Dong | None
    note: str | None
    staff_id: uuid.UUID | None
    insurance_salary: Dong | None
    dependants: int
    insurance_exempt: str | None
    tax_commitment: bool
    work_week: str
    terms_since: str | None = Field(default=None, description="Mức đang ghi áp dụng từ tháng này")
    files: int = 0


class AccountOut(_Row):
    full_name: str


class PayslipIn(BaseModel):
    employee_id: uuid.UUID
    period: str = Field(pattern=PERIOD)
    standard_days: Days | None = Field(
        default=None, gt=0, description="Bỏ trống là đếm theo lịch làm việc trong tuần"
    )
    work_days: Days | None = Field(default=None, description="Bỏ trống là lấy từ bảng chấm công")
    allowance: Vnd = Decimal("0")
    exempt_pay: Vnd = Field(
        default=Decimal("0"), description="Làm thêm giờ, ca đêm, tiền ăn: không tính thuế"
    )
    insurance: Vnd | None = Field(
        default=None, description="Phần người lao động đóng; bỏ trống là máy tính"
    )
    income_tax: Vnd | None = Field(
        default=None, description="Thuế thu nhập cá nhân; bỏ trống là máy tính"
    )
    deduction: Vnd = Decimal("0")
    employer_insurance: Vnd | None = Field(
        default=None, description="Phần công ty đóng; bỏ trống là máy tính"
    )
    union_fee: Vnd | None = Field(
        default=None, description="Kinh phí công đoàn; bỏ trống là máy tính"
    )
    note: Optional = Field(default=None, max_length=300)
    pay_on: date | None = Field(
        default=None,
        description="Ngày trả, chỉ đổi thuế của người đã nghỉ việc; bỏ trống là hôm nay",
    )


class PayLine(BaseModel):
    code: Literal["bhxh", "tnld", "bhyt", "bhtn", "union"]
    label: str
    rate: Decimal = Field(description="Phần trăm")
    amount: Dong
    payer: Literal["worker", "company"]


class PayCalc(BaseModel):
    rates_from: date
    pay_on: date | None = Field(
        description="Ngày trả do người lập phiếu chọn; trống là tính như trả hôm nay"
    )
    insured: bool
    tax: Literal["progressive", "flat", "commitment", "none"]
    base: Dong = Field(description="Mức đóng BHXH, BHYT, tai nạn lao động, công đoàn")
    bhtn_base: Dong
    lines: list[PayLine]
    taxable: Dong = Field(
        description="Số đem nhân thuế suất: đã trừ bảo hiểm và gia cảnh khi `tax` là `progressive`"
    )
    notes: list[str]


class PayslipPreview(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID | None = None
    created_at: datetime | None = None
    employee_id: uuid.UUID
    employee_name: str = ""
    period: str
    base_salary: Dong
    standard_days: DayCount
    work_days: DayCount
    allowance: Dong
    exempt_pay: Dong
    insurance: Dong
    income_tax: Dong
    deduction: Dong
    employer_insurance: Dong
    union_fee: Dong
    gross: Dong
    net: Dong
    calc: PayCalc | None = Field(description="Máy tính ra sao; trống khi chưa có mức chính thức")
    manual: list[str] = Field(description="Tên các số do người gõ, máy không tính lại")
    note: str | None
    paid_on: date | None = None
    voucher_no: str | None = None


class PayslipOut(PayslipPreview):
    id: uuid.UUID
    created_at: datetime


class PayrollRow(BaseModel):
    employee_id: uuid.UUID
    full_name: str
    department: str
    position: str
    left_on: date | None
    base_salary: Dong | None
    standard_days: DayCount
    paid_days: DayCount
    unmarked: int = Field(description="Ngày làm việc đã qua mà chưa chấm công")
    slip: PayslipOut | None
    stale: bool = Field(description="Phiếu chưa trả khác với số máy tính ra lúc này")
    problem: str | None


class PayrollTotals(BaseModel):
    gross: Dong
    net: Dong
    insurance: Dong
    income_tax: Dong
    employer_insurance: Dong
    union_fee: Dong


class PayrollOut(BaseModel):
    period: str
    rates: bool = Field(description="Đã có mức bảo hiểm và thuế chính thức của tháng này")
    rows: list[PayrollRow]
    totals: PayrollTotals


class PayrollSkipped(BaseModel):
    full_name: str
    why: str


class PayrollBuilt(BaseModel):
    made: int
    updated: int = Field(description="Số phiếu chưa trả có số thay đổi")
    skipped: list[PayrollSkipped]


class MarkIn(BaseModel):
    employee_id: uuid.UUID
    day: date
    worked: Annotated[Decimal, Field(ge=0, le=1, multiple_of=Decimal("0.5"))] | None = Field(
        description="Phần ngày đi làm: 0, 0.5 hoặc 1; null là xoá ô"
    )
    leave: Literal["paid", "unpaid", "sick", "holiday"] | None = Field(
        default=None, description="Phần còn lại của ngày là nghỉ gì"
    )
    note: Optional = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _whole_day(self) -> MarkIn:
        if (self.worked is not None and self.worked < 1) != (self.leave is not None):
            raise ValueError(
                "Ngày làm chưa đủ thì chọn loại nghỉ; làm cả ngày hoặc xoá ô thì không"
            )
        return self


class MarksIn(BaseModel):
    marks: list[MarkIn] = Field(min_length=1, max_length=400)


class MarksSaved(BaseModel):
    saved: int


class MarkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    day: date
    worked: Annotated[Decimal, AfterValidator(Decimal.normalize)]
    leave: str | None
    note: str | None
    from_request: bool = Field(description="Ghi từ đơn nghỉ đã duyệt")


class LeaveWaiting(BaseModel):
    from_on: date
    to_on: date
    days: Decimal
    leave_kind: str


class AttendancePerson(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    department: str
    position: str
    start_on: date
    left_on: date | None
    workdays: list[date] = Field(default=[], description="Ngày phải đi làm theo lịch của tháng đó")
    paid_months: list[str] = Field(default=[], description="Tháng đã trả lương, không sửa công")
    marks: list[MarkOut] = []
    waiting: list[LeaveWaiting] = Field(default=[], description="Đơn nghỉ chờ duyệt")


class AttendanceOut(BaseModel):
    start: date
    end: date
    people: list[AttendancePerson]


class MyWork(BaseModel):
    linked: bool = Field(description="Tài khoản đã gắn với hồ sơ nhân viên")
    full_name: str | None = None
    position: str | None = None
    department: str | None = None
    contract_type: str | None = None
    start_on: date | None = None
    contract_ends_on: date | None = None
    leave_total: DayCount | None = Field(default=None, description="Phép cả năm của `period`")
    leave_used: DayCount | None = None
    leave_left: DayCount | None = None
    marks: list[MarkOut] = []
    paid_days: DayCount | None = None
    standard_days: DayCount | None = None
    payslips: list[PayslipOut] = Field(default=[], description="Chỉ phiếu đã trả, mới nhất trước")


class PayRequest(BaseModel):
    paid_on: date
    net: Decimal = Field(description="Số vừa chuyển; phải đúng bằng số trên phiếu")
    fund_id: uuid.UUID | None = Field(default=None, description="Bỏ trống là tài khoản mặc định")


class DocumentIn(BaseModel):
    kind: Literal["license", "contract", "insurance", "tax", "policy", "other"]
    title: Text = Field(min_length=3, max_length=200)
    number: Optional = Field(default=None, max_length=80)
    party: Optional = Field(default=None, max_length=160)
    signed_on: date | None = None
    expires_on: date | None = None
    kept_at: Text = Field(min_length=2, max_length=300, description="Bản gốc cất ở đâu")
    note: Optional = Field(default=None, max_length=500)
    archived: bool = False


class DocumentOut(_Row):
    kind: str
    title: str
    number: str | None
    party: str | None
    signed_on: date | None
    expires_on: date | None
    kept_at: str
    note: str | None
    archived_at: datetime | None
    files: int = 0


class LeadIn(BaseModel):
    kind: Literal["restaurant", "garage", "hotel", "company", "other"]
    name: Text = Field(min_length=2, max_length=160)
    contact: Optional = Field(default=None, max_length=120)
    phone: Optional = Field(default=None, pattern=PHONE)
    address: Optional = Field(default=None, max_length=255)
    stage: Literal["new", "contacted", "meeting", "won", "lost"] = "new"
    next_on: date | None = None
    note: Optional = Field(default=None, max_length=1000)


class LeadEdit(LeadIn):
    seen: datetime = Field(description="`updated_at` của bản người sửa đang xem")


class LeadOut(_Row):
    kind: str
    name: str
    contact: str | None
    phone: str | None
    address: str | None
    stage: str
    next_on: date | None
    note: str | None
    source: str = Field(description="`site` là họ tự điền trên website")
    updated_at: datetime
    files: int = 0


class TaskIn(BaseModel):
    department: Department
    title: Text = Field(min_length=3, max_length=200)
    detail: Optional = Field(default=None, max_length=1000)
    assignee: Optional = Field(default=None, max_length=120)
    due_on: date | None = None
    done: bool = False


class TaskOut(_Row):
    code: str | None
    department: str
    title: str
    detail: str | None
    assignee: str | None
    due_on: date | None
    done_at: datetime | None


class TaskBoard(BaseModel):
    departments: list[str] = Field(description="Phòng ban người đang xem được phép xem và sửa")
    items: list[TaskOut]
    starter_left: int = Field(description="Số việc mẫu mở công ty chưa thêm vào danh sách")
