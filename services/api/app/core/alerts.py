"""Báo lỗi máy chủ về email người vận hành, dùng chính hộp thư gửi mã đăng nhập.

Không cần tài khoản Sentry hay dịch vụ trả phí. Ba ràng buộc:

- Thư KHÔNG chứa nội dung lỗi: thông điệp của database hay nhắc lại số điện thoại, toạ độ vừa ghi.
  Chỉ có loại lỗi, chỗ xảy ra và mã tra cứu để tìm trong log.
- Cùng một lỗi chỉ báo một lần mỗi giờ, cả ngày không quá `ALERT_MAX_PER_DAY` thư: lỗi lặp nghìn lần
  mà gửi nghìn thư thì Gmail khoá luôn việc gửi mã đăng nhập.
- Báo lỗi hỏng thì chỉ ghi log. Nó không được làm hỏng thêm thứ gì.

Máy chủ tắt hẳn thì không tự gửi được: cần một dịch vụ bên ngoài gọi `/ready` đều đặn.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import time
import traceback
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formataddr
from pathlib import Path

from app.config import settings
from app.integrations import email as mailer

logger = logging.getLogger("goan.alerts")

APP_DIR = str(Path(__file__).resolve().parents[1])
REPEAT_SECONDS = 3600
_local_seen: dict[str, float] = {}
_tasks: set[asyncio.Task] = set()


def recipient() -> str:
    return settings.ALERT_EMAIL or settings.SMTP_USER


def enabled() -> bool:
    return settings.ALERTS_ENABLED and mailer.configured()


def _place(exc: BaseException) -> str:
    """Dòng code của GoAn gần chỗ nổ nhất; khung của thư viện không giúp tìm lỗi."""
    frames = traceback.extract_tb(exc.__traceback__)
    ours = [f for f in frames if f.filename.startswith(APP_DIR)] or list(frames)
    if not ours:
        return "không rõ"
    last = ours[-1]
    return f"{last.filename.removeprefix(APP_DIR).lstrip('/')}:{last.lineno} ({last.name})"


def _admit(fingerprint: str) -> int | None:
    """Số lần lỗi này đã bị nén từ thư trước, hoặc None nếu chưa tới lượt gửi."""
    import redis

    try:
        r = redis.Redis.from_url(settings.REDIS_URL, socket_timeout=2, socket_connect_timeout=2)
        with r:
            if not r.set(f"alert:seen:{fingerprint}", 1, nx=True, ex=REPEAT_SECONDS):
                r.incr(f"alert:held:{fingerprint}")
                r.expire(f"alert:held:{fingerprint}", 7 * 86400)
                return None
            day = f"alert:day:{datetime.now(timezone.utc):%Y%m%d}"
            sent = r.incr(day)
            r.expire(day, 2 * 86400)
            if int(sent) > settings.ALERT_MAX_PER_DAY:  # type: ignore[arg-type]
                return None
            return int(r.getdel(f"alert:held:{fingerprint}") or 0)  # type: ignore[arg-type]
    except redis.RedisError:
        # Redis chết là lúc cần báo nhất: nhớ tạm trong tiến trình.
        now = time.monotonic()
        if now - _local_seen.get(fingerprint, -REPEAT_SECONDS) < REPEAT_SECONDS:
            return None
        _local_seen[fingerprint] = now
        return 0


def _compose(kind: str, where: str, place: str, request_id: str | None, held: int) -> EmailMessage:
    at = datetime.now(timezone.utc) + timedelta(hours=7)
    msg = EmailMessage()
    msg["Subject"] = f"[GoAn] Máy chủ báo lỗi {kind}"
    msg["From"] = formataddr((settings.SMTP_FROM_NAME, settings.SMTP_USER))
    msg["To"] = recipient()
    lines = [
        f"Lúc: {at:%H:%M ngày %d/%m/%Y} (giờ Việt Nam)",
        f"Đang làm: {where}",
        f"Loại lỗi: {kind}",
        f"Chỗ lỗi: {place}",
        f"Mã tra cứu: {request_id or 'không có'}",
        f"Phiên bản: {settings.RELEASE or 'không ghi'} ({settings.ENV})",
    ]
    if held:
        lines.append(f"Đã lặp thêm {held} lần kể từ thư trước.")
    lines += [
        "",
        "Chuyển nguyên thư này cho người sửa code là đủ để tìm. Trong một giờ tới, lỗi giống hệt "
        "sẽ không gửi thêm thư.",
    ]
    msg.set_content("\n".join(lines))
    return msg


def deliver(kind: str, where: str, place: str, request_id: str | None) -> bool:
    """Bản đồng bộ, cho Celery và luồng phụ. Trả True nếu đã gửi thư."""
    try:
        if not enabled():
            return False
        fingerprint = hashlib.sha256(f"{kind}|{where}|{place}".encode()).hexdigest()[:16]
        held = _admit(fingerprint)
        if held is None:
            return False
        mailer._send(_compose(kind, where, place, request_id, held))
        return True
    except Exception as exc:
        logger.error("alert_send_failed kind=%s", type(exc).__name__)
        return False


def report_sync(exc: BaseException, where: str) -> bool:
    return deliver(type(exc).__name__, where, _place(exc), None)


def report(exc: BaseException, where: str, request_id: str | None = None) -> None:
    """Gửi ở luồng phụ, không bắt request đang lỗi phải chờ Gmail."""
    if not enabled():
        return
    task = asyncio.create_task(
        asyncio.to_thread(deliver, type(exc).__name__, where, _place(exc), request_id)
    )
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
