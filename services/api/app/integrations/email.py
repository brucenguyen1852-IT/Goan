"""Gửi mã đăng nhập qua email bằng SMTP (mặc định là một hộp thư Gmail có mật khẩu ứng dụng).

Không tốn phí: Gmail thường gửi được khoảng 500 thư mỗi ngày. Trống `SMTP_USER`/`SMTP_PASSWORD`
nghĩa là chưa bật; app hỏi `/auth/methods` rồi mới hiện nút.
"""

from __future__ import annotations

import asyncio
import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr

from app.config import settings

logger = logging.getLogger("goan.email")


class EmailError(Exception):
    pass


def configured() -> bool:
    return bool(settings.SMTP_HOST and settings.SMTP_USER and settings.SMTP_PASSWORD)


def _message(to: str, code: str) -> EmailMessage:
    minutes = settings.OTP_TTL_SECONDS // 60
    msg = EmailMessage()
    msg["Subject"] = f"{code} là mã đăng nhập GoAn"
    msg["From"] = formataddr((settings.SMTP_FROM_NAME, settings.SMTP_USER))
    msg["To"] = to
    msg.set_content(
        f"Mã đăng nhập GoAn của bạn: {code}\n\n"
        f"Mã dùng được trong {minutes} phút. Không đưa mã này cho bất kỳ ai, kể cả người tự nhận "
        "là nhân viên GoAn.\n\n"
        "Bạn không yêu cầu mã? Cứ bỏ qua thư này, không ai vào được tài khoản nếu thiếu mã."
    )
    return msg


def _send(msg: EmailMessage) -> None:
    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        smtp.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        smtp.send_message(msg)


async def send_code(to: str, code: str) -> None:
    try:
        # smtplib chặn luồng: chạy ở luồng phụ để không đứng cả máy chủ trong lúc chờ Gmail.
        await asyncio.to_thread(_send, _message(to, code))
    except (OSError, smtplib.SMTPException) as exc:
        # Không ghi địa chỉ nhận: lỗi của SMTP hay nhắc lại nó.
        logger.error("email_send_failed kind=%s", type(exc).__name__)
        raise EmailError("Chưa gửi được thư, vui lòng thử lại sau ít phút") from exc
