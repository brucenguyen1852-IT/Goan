import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Annotated

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    Field,
    field_validator,
    model_validator,
)

from app.config import settings
from app.core.phone import InvalidPhoneError, normalize_phone
from app.domains.company.schemas import Dong, Line, Optional, Vnd


class PartyIn(BaseModel):
    event_name: Line = Field(min_length=2, max_length=80)
    event_at: Annotated[AwareDatetime, AfterValidator(lambda v: v.astimezone(timezone.utc))]
    guests: Annotated[int | None, Field(ge=1, le=settings.PARTY_GUESTS_MAX)] = None
    cap: Vnd
    budget: Vnd


class PartyRequestIn(PartyIn):
    name: Line = Field(min_length=2, max_length=120)
    phone: str = Field(min_length=8, max_length=20)
    company: Optional = Field(default=None, max_length=160)

    @field_validator("phone")
    @classmethod
    def _phone(cls, value: str) -> str:
        try:
            return normalize_phone(value)
        except InvalidPhoneError as exc:
            raise ValueError(str(exc)) from exc


class OpsPartyIn(PartyIn):
    company_name: Optional = Field(default=None, max_length=300)
    tax_code: Optional = Field(default=None, pattern=r"^\d{10}(-\d{3})?$|^\d{12}$")
    address: Optional = Field(default=None, max_length=300)
    contact: Optional = Field(default=None, max_length=120)
    phone: Optional = Field(default=None, pattern=r"^\+?[\d .-]{8,18}$")
    email: Optional = Field(default=None, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=160)

    @model_validator(mode="after")
    def _someone(self) -> "OpsPartyIn":
        if not (self.company_name or self.contact):
            raise ValueError("Ghi tên công ty hoặc người liên hệ")
        if self.tax_code and not (self.company_name and self.address):
            raise ValueError("Có mã số thuế thì phải ghi tên và địa chỉ công ty")
        return self


class OpsPartyEdit(OpsPartyIn):
    seen: str = Field(max_length=64, description="`version` của bản đang mở để sửa")


class PartyOffer(BaseModel):
    open: bool = Field(description="Sai là chưa bán trên app, khách để lại thông tin")
    caps: list[Decimal]
    budget_min: Decimal
    budget_max: Decimal
    guests_max: int
    trips_per_guest: int
    valid_days: int
    hours_before: int


class PartyInvite(BaseModel):
    code: str
    event_name: str


class PartyRide(BaseModel):
    at: datetime | None
    amount: Dong


class PartyTransfer(BaseModel):
    transfer_note: str
    bank_bin: str
    account_no: str
    account_name: str
    qr_image_url: str


class PartyOut(BaseModel):
    id: uuid.UUID
    state: str = Field(
        description="waiting, expired (quá hạn mà chưa trả tiền), upcoming, active, spent, ended, void"
    )
    event_name: str
    event_at: datetime
    guests: int | None
    cap: Dong
    budget: Dong
    used: Dong
    held: Dong = Field(description="Đang giữ cho các chuyến chưa xong")
    left: Dong = Field(description="Bằng 0 khi chưa nhận tiền")
    trips: int
    starts_at: datetime
    ends_at: datetime
    code: str | None
    link: str | None
    poster: str | None
    transfer: PartyTransfer | None
    created_at: datetime


class PartyDetail(PartyOut):
    qr: str | None = Field(description="Ảnh mã QR để khách của tiệc quét")
    rides: list[PartyRide]


class OpsPartyOut(PartyOut):
    from_app: bool
    buyer: str
    company_name: str | None
    tax_code: str | None
    address: str | None
    contact: str | None
    phone: str | None
    email: str | None
    paid_at: datetime | None
    version: str = Field(description="Dấu của nội dung, gửi lại ở `seen` khi sửa")


class OpsPartyList(BaseModel):
    items: list[OpsPartyOut]
    total: int
    counts: dict[str, int] = Field(description="Số gói theo từng `state`, đã lọc theo `q`")


class PartyMoneyIn(BaseModel):
    amount: Vnd = Field(gt=0)
    fund_id: uuid.UUID | None = Field(default=None, description="Quỹ nhận hoặc chi tiền")
    paid_on: date | None = Field(default=None, description="Bỏ trống là hôm nay")
