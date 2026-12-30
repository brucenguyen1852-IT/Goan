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

from app.core.money import vnd

NO_NUL = r"^[^\x00]*$"
PERIOD = r"^20\d\d-(0[1-9]|1[0-2])$"
MAX_VND = 100_000_000_000
PHONE = r"^\+?[\d .-]{8,18}$"


def _trim(v: object) -> object:
    return v.replace("\x00", "").strip() if isinstance(v, str) else v


def _blank(v: object) -> object:
    return _trim(v) or None if isinstance(v, str) else v


def _one_line(v: object) -> object:
    return " ".join(v.replace("\x00", "").split()) if isinstance(v, str) else v


Text = Annotated[str, BeforeValidator(_trim)]
Line = Annotated[str, BeforeValidator(_one_line)]
Optional = Annotated[str | None, BeforeValidator(_blank)]
Vnd = Annotated[Decimal, Field(ge=0, le=MAX_VND, max_digits=12, decimal_places=0)]
Dong = Annotated[Decimal, AfterValidator(vnd)]
Days = Annotated[Decimal, Field(ge=0, le=31, multiple_of=Decimal("0.5"))]
Department = Literal[
    "management", "accounting", "people", "legal", "sales", "marketing", "call_center", "tech"
]

Channel = Literal["facebook", "zalo", "tiktok", "google", "print", "partner", "other"]


class _Row(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime


class EntryIn(BaseModel):
    occurred_on: date
    category: str = Field(max_length=24)
    amount: Vnd = Field(gt=0)
    description: Text = Field(min_length=3, max_length=300)
    counterparty: Optional = Field(default=None, max_length=160)
    invoice_no: Optional = Field(default=None, max_length=60)
    channel: Channel | None = Field(default=None, description="Chỉ dùng cho loại Quảng cáo")

    @model_validator(mode="after")
    def _channel_of_ads(self) -> EntryIn:
        if self.channel and self.category != "marketing":
            raise ValueError("Chỉ khoản quảng cáo mới chọn kênh")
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


class VoidRequest(BaseModel):
    reason: Text = Field(min_length=5, max_length=300)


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
    kind: Literal["payslip", "campaign", "voucher", "payout"]
    id: str
    title: str
    detail: str
    amount: Dong | None = None
    at: datetime
    seen: str | None = Field(default=None, description="Gửi lại khi duyệt voucher")
    blocked: str | None = Field(default=None, description="Vì sao người đang xem không tự duyệt")


class EmployeeIn(BaseModel):
    full_name: Text = Field(min_length=2, max_length=120)
    department: Department
    position: Text = Field(min_length=2, max_length=120)
    phone: Optional = Field(default=None, pattern=PHONE)
    contract_type: Literal["probation", "fixed", "indefinite", "part_time", "service"]
    start_on: date
    contract_ends_on: date | None = None
    left_on: date | None = None
    base_salary: Vnd | None = Field(default=None, description="Bỏ trống là giữ mức đang có")
    note: Optional = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _dates(self) -> EmployeeIn:
        for end in (self.contract_ends_on, self.left_on):
            if end is not None and end < self.start_on:
                raise ValueError("Ngày kết thúc phải sau ngày vào làm")
        return self


class EmployeeOut(_Row):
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
    files: int = 0


class PayslipIn(BaseModel):
    employee_id: uuid.UUID
    period: str = Field(pattern=PERIOD)
    standard_days: Days = Field(gt=0)
    work_days: Days
    allowance: Vnd = Decimal("0")
    insurance: Vnd = Field(description="Phần người lao động đóng, kế toán tính")
    income_tax: Vnd = Field(description="Thuế thu nhập cá nhân, kế toán tính")
    deduction: Vnd = Decimal("0")
    employer_insurance: Vnd = Field(description="Phần công ty đóng, kế toán tính")
    note: Optional = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def _within_month(self) -> PayslipIn:
        if self.work_days > self.standard_days:
            raise ValueError("Ngày làm nhiều hơn ngày công chuẩn: phần làm thêm ghi vào phụ cấp")
        return self


class PayslipOut(_Row):
    employee_id: uuid.UUID
    employee_name: str = ""
    period: str
    base_salary: Dong
    standard_days: Decimal
    work_days: Decimal
    allowance: Dong
    insurance: Dong
    income_tax: Dong
    deduction: Dong
    employer_insurance: Dong
    gross: Dong
    net: Dong
    note: str | None
    paid_on: date | None = None
    voucher_no: str | None = None


class PayRequest(BaseModel):
    paid_on: date
    net: Decimal = Field(description="Số vừa chuyển; phải đúng bằng số trên phiếu")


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
