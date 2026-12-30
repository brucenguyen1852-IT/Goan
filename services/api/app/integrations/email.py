from __future__ import annotations

import asyncio
import logging
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr

from app.config import settings

logger = logging.getLogger("goan.email")


WRONG_ADDRESS = re.compile(rb"5\.(?:1\.(?:1|2|3|6|10)|2\.\d+)\b")


class EmailError(Exception):
    def __init__(self, reason: str, *, unsent: bool = False, bad_address: bool = False) -> None:
        super().__init__(reason)
        self.unsent = unsent
        self.bad_address = bad_address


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


async def send_note(to: str, subject: str, body: str, *, unsubscribe: str = "") -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr((settings.SMTP_FROM_NAME, settings.SMTP_USER))
    msg["To"] = to
    if unsubscribe:
        msg["List-Unsubscribe"] = f"<{unsubscribe}>"
        msg["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
    msg.set_content(body)
    await _deliver(msg)


def _send(msg: EmailMessage) -> None:
    leaving = False
    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            smtp.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            leaving = True
            smtp.send_message(msg)
    except (OSError, smtplib.SMTPException) as exc:
        logger.error("email_send_failed kind=%s", type(exc).__name__)
        raise EmailError(
            "Chưa gửi được thư, vui lòng thử lại sau ít phút",
            unsent=not leaving or isinstance(exc, smtplib.SMTPSenderRefused),
            bad_address=isinstance(exc, smtplib.SMTPRecipientsRefused)
            and all(WRONG_ADDRESS.match(reply) for _, reply in exc.recipients.values()),
        ) from exc


async def send_code(to: str, code: str) -> None:
    await _deliver(_message(to, code))


async def _deliver(msg: EmailMessage) -> None:
    await asyncio.to_thread(_send, msg)
