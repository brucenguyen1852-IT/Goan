from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, EmailStr, Field, field_validator

from app.core.constants import UserRole
from app.core.phone import InvalidPhoneError, normalize_phone


def _phone(value: str) -> str:
    try:
        return normalize_phone(value)
    except InvalidPhoneError as exc:
        raise ValueError(str(exc)) from exc


VietnamPhone = Annotated[str, BeforeValidator(_phone)]


class OtpRequest(BaseModel):
    phone: VietnamPhone = Field(
        description="Số điện thoại Việt Nam. Nhận cả 0912345678, +84912345678, 84912345678 "
        "và có khoảng trắng — hệ thống tự chuẩn hoá về dạng 0912345678.",
        examples=["0901000001"],
    )


class OtpRequestResponse(BaseModel):
    phone: str
    expires_in_sec: int
    debug_otp: str | None = None
    channel: Literal["zalo", "sms", "console"] = Field(
        default="console", description="Mã vừa đi đường nào: Zalo, SMS hay nằm ở Console"
    )


class OtpVerify(BaseModel):
    phone: VietnamPhone = Field(examples=["0901000001"])
    otp: str = Field(min_length=4, max_length=8, examples=["123456"])
    full_name: str | None = None
    role: UserRole = UserRole.RIDER
    license_number: str | None = None
    email: EmailStr | None = None
    accept_terms: bool = False


class AuthMethods(BaseModel):
    """Cách đăng nhập đang bật trên máy chủ này; app chỉ hiện nút của cách dùng được."""

    phone: bool = True
    email: bool = False
    sms: bool = Field(
        default=True,
        description="false: máy chủ chưa gửi mã qua Zalo hay SMS, mã chỉ hiện ở Console cho nhân viên đọc",
    )


class EmailCodeRequest(BaseModel):
    email: EmailStr = Field(max_length=254, examples=["ban@gmail.com"])


class EmailCodeResponse(BaseModel):
    expires_in_sec: int
    debug_otp: str | None = None


class EmailVerify(BaseModel):
    email: EmailStr = Field(max_length=254)
    otp: str = Field(min_length=4, max_length=8)
    role: UserRole = UserRole.RIDER


class EmailSignup(BaseModel):
    ticket: str = Field(
        min_length=20,
        max_length=100,
        description="Lấy từ `details.ticket` của lỗi `signup_required` khi xác nhận mã Gmail",
    )
    full_name: str = Field(max_length=120)
    phone: VietnamPhone | None = Field(
        default=None,
        description="Bỏ trống khi lỗi `signup_required` có `known_phone`: dùng lại số đã xác minh",
    )
    phone_otp: str | None = Field(default=None, min_length=4, max_length=8)
    accept_terms: Literal[True]

    @field_validator("full_name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 2:
            raise ValueError("Nhập họ tên của bạn")
        return v


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str
