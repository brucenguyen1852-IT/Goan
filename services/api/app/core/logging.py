import json
import logging
import re
import sys
from datetime import datetime, timezone
from typing import Any

from app.config import settings
from app.core.pii import mask_phone

SENSITIVE_KEYS = {
    "national_id_number",
    "otp",
    "phone_otp",
    "ticket",
    "password",
    "qr_token",
    "access_token",
    "refresh_token",
    "handoff_code",
    "key_spot",
}


_PRIVATE_IN_URL = re.compile(r"([?&](?:token|access_token|q|lat|lng|s)=)[^&\s\"]+")
_PRIVATE_PATH = re.compile(r"(/t/(?:doi-tac/|q/|m/|ngung/)?)[^/?\s\"]+")


def hide_path(value: str) -> str:
    return _PRIVATE_PATH.sub(r"\1***", value)


def _hide(value: Any) -> Any:
    return hide_path(_PRIVATE_IN_URL.sub(r"\1***", value)) if isinstance(value, str) else value


class RedactUrlFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(_hide(a) for a in record.args)
        record.msg = _hide(record.msg)
        return True


class FailedOnlyFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        status = record.args[-1] if isinstance(record.args, tuple) and record.args else 0
        return not isinstance(status, int) or status >= 400


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        request_id = getattr(record, "request_id", None)
        if request_id and request_id != "-":
            payload["request_id"] = request_id
        for key, value in getattr(record, "extra_fields", {}).items():
            if key == "phone":
                value = mask_phone(str(value))
            payload[key] = "***" if key in SENSITIVE_KEYS else value
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def setup_logging() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        JsonFormatter()
        if settings.JSON_LOGS
        else logging.Formatter("%(levelname)s %(name)s %(message)s")
    )
    from app.core.observability import RequestIdLogFilter

    handler.addFilter(RequestIdLogFilter())
    handler.addFilter(RedactUrlFilter())
    for name in ("uvicorn.access", "uvicorn.error", "uvicorn"):
        logging.getLogger(name).addFilter(RedactUrlFilter())
    logging.getLogger("uvicorn.access").addFilter(FailedOnlyFilter())
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(logging.DEBUG if settings.DEBUG else logging.INFO)


def log_event(logger: logging.Logger, message: str, **fields: Any) -> None:
    logger.info(message, extra={"extra_fields": fields})
