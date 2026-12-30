from __future__ import annotations

import asyncio
import base64
import logging
import re
import time
import uuid
from dataclasses import dataclass
from typing import Any

import httpx

from app.config import settings

logger = logging.getLogger("goan.einvoice")

API = "/services/einvoiceapplication/api/InvoiceAPI"
CONNECT_SECONDS = 5
QUICK_SECONDS = 10
PDF_SECONDS = 30
RETRY_WITHIN_SECONDS = 10
EARLY_SECONDS = 60
BUSINESS_CODE = re.compile(r"[A-Z][A-Z0-9]*(_[A-Z0-9]+)+")
UNCLEAR_CODE = re.compile(
    r"TIME_?OUT|INTERNAL|SERVER|SYSTEM|GENERAL|UNKNOWN|UNAVAILABLE|EXCEPTION|CONNECT|PROCESSING"
    r"|DUPLICATE|(?<!NOT_)EXIST"
)

_session: tuple[str, float] | None = None


class EinvoiceError(Exception):
    def __init__(
        self,
        reason: str,
        *,
        unsure: bool = False,
        accepted: bool = False,
        codes: frozenset[str] = frozenset(),
    ) -> None:
        super().__init__(reason)
        self.unsure = unsure
        self.accepted = accepted
        self.codes = codes


@dataclass
class Issued:
    invoice_no: str
    reservation_code: str | None
    tax_code_given: str | None


async def _post(path: str, seconds: float, **kwargs: Any) -> httpx.Response:
    limits = httpx.Timeout(seconds, connect=CONNECT_SECONDS)
    try:
        async with (
            asyncio.timeout(CONNECT_SECONDS + seconds),
            httpx.AsyncClient(timeout=limits) as client,
        ):
            return await client.post(f"{settings.EINVOICE_URL.rstrip('/')}{path}", **kwargs)
    except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
        raise EinvoiceError("Máy chủ chưa nối được tới S-Invoice") from exc
    except (httpx.HTTPError, TimeoutError) as exc:
        raise EinvoiceError("Mất kết nối với S-Invoice giữa chừng", unsure=True) from exc


def _json(resp: httpx.Response) -> dict[str, Any]:
    try:
        body = resp.json()
    except (ValueError, RecursionError):
        return {}
    return body if isinstance(body, dict) else {}


def _clean(value: object) -> str:
    return "".join(c for c in str(value) if c.isprintable()).strip()


async def _token() -> str:
    global _session
    if _session is not None and time.monotonic() < _session[1]:
        return _session[0]
    try:
        resp = await _post(
            "/auth/login",
            QUICK_SECONDS,
            json={"username": settings.EINVOICE_USERNAME, "password": settings.EINVOICE_PASSWORD},
        )
    except EinvoiceError as exc:
        raise EinvoiceError("Máy chủ chưa đăng nhập được S-Invoice, mạng đang lỗi") from exc
    body = _json(resp)
    token = body.get("access_token")
    if not resp.is_success or not isinstance(token, str) or not token.isascii():
        logger.warning("einvoice_login_failed status=%s", resp.status_code)
        raise EinvoiceError(
            f"S-Invoice không cho đăng nhập (mã {resp.status_code}). Xem lại tài khoản, mật khẩu "
            "và địa chỉ IP máy chủ đã được mở chưa"
        )
    try:
        life = float(body.get("expires_in") or 0)
    except (TypeError, ValueError):
        life = 0
    _session = token, time.monotonic() + life - EARLY_SECONDS
    return _session[0]


async def _call(path: str, seconds: float = QUICK_SECONDS, **kwargs: Any) -> dict[str, Any]:
    global _session
    headers = kwargs.pop("headers", {})
    started = time.monotonic()
    for last in (False, True):
        cookie = {"Cookie": f"access_token={await _token()}"}
        resp = await _post(API + path, seconds, headers=headers | cookie, **kwargs)
        if resp.status_code != 401:
            break
        _session = None
        if last or time.monotonic() - started > RETRY_WITHIN_SECONDS:
            raise EinvoiceError("S-Invoice không nhận phiên đăng nhập, chưa làm gì cả")
    body = _json(resp)
    if not body:
        raise EinvoiceError(
            f"S-Invoice trả lời không đọc được (mã {resp.status_code})", unsure=True
        )
    code = _clean(body.get("code") or body.get("error") or body.get("errorCode") or "")
    if resp.is_success and code in ("", "200"):
        return body
    logger.warning("einvoice_refused status=%s", resp.status_code)
    texts = {k: _clean(body[k]) for k in ("data", "message", "description") if body.get(k)}
    if "GENERAL" in (code, texts.get("message")):
        _session = None
    codes = frozenset(x for x in (code, *texts.values()) if BUSINESS_CODE.fullmatch(x))
    refused = (
        resp.status_code in (200, 400)
        and bool(codes)
        and not (code.isdigit() and code not in ("200", "400"))
        and not any(UNCLEAR_CODE.search(x) for x in codes)
        and not body.get("result")
    )
    raise EinvoiceError(
        f"S-Invoice {'không nhận' if refused else 'báo lỗi'} (mã {code or resp.status_code}). "
        f"{next(iter(texts.values()), '')}"[:290].strip(),
        unsure=not refused,
        accepted=bool(body.get("result")),
        codes=codes if refused else frozenset(),
    )


def _issued(row: Any) -> Issued:
    row = row if isinstance(row, dict) else {}
    number, secret, given = (
        _clean(row.get(k) or "") for k in ("invoiceNo", "reservationCode", "codeOfTax")
    )
    if not number:
        raise EinvoiceError("S-Invoice đã nhận, đang cấp số", unsure=True, accepted=True)
    return Issued(
        invoice_no=number[:60],
        reservation_code=secret[:100] or None,
        tax_code_given=given[:100] or None,
    )


async def create(payload: dict[str, Any]) -> Issued:
    body = await _call(
        f"/InvoiceWS/createInvoice/{settings.COMPANY_TAX_CODE}",
        settings.EINVOICE_READ_TIMEOUT,
        json=payload,
    )
    return _issued(body.get("result"))


async def lookup(transaction_uuid: uuid.UUID) -> Issued | None:
    try:
        body = await _call(
            "/InvoiceWS/searchInvoiceByTransactionUuid",
            params={
                "supplierTaxCode": settings.COMPANY_TAX_CODE,
                "transactionUuid": str(transaction_uuid),
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
    except EinvoiceError as exc:
        if "NOT_FOUND_DATA" in exc.codes:
            return None
        raise
    found = body.get("result")
    if found is None or found == []:
        return None
    if not isinstance(found, list):
        raise EinvoiceError("S-Invoice trả lời không rõ là có hoá đơn hay chưa", unsure=True)
    if len(found) > 1:
        numbers = ", ".join(_clean(x.get("invoiceNo")) for x in found if isinstance(x, dict))
        raise EinvoiceError(
            f"S-Invoice có {len(found)} hoá đơn cho cùng một lần gửi: {numbers}. "
            "Gọi kế toán xử lý trên trang S-Invoice"[:290],
            unsure=True,
            accepted=True,
        )
    return _issued(found[0])


async def pdf(template_code: str, invoice_no: str) -> bytes:
    body = await _call(
        "/InvoiceUtilsWS/getInvoiceRepresentationFile",
        PDF_SECONDS,
        json={
            "supplierTaxCode": settings.COMPANY_TAX_CODE,
            "templateCode": template_code,
            "invoiceNo": invoice_no,
            "fileType": "PDF",
        },
    )
    try:
        data = base64.b64decode(str(body.get("fileToBytes") or ""))
    except ValueError:
        data = b""
    if not data.startswith(b"%PDF"):
        raise EinvoiceError("S-Invoice đang tạo tệp PDF, đợi ít giây rồi mở lại")
    return data


async def templates() -> set[tuple[str, str]]:
    body = await _call(
        "/InvoiceUtilsWS/getAllInvoiceTemplates",
        json={"taxCode": settings.COMPANY_TAX_CODE, "invoiceType": "all"},
    )
    rows = body.get("template")
    return {
        (str(x.get("templateCode")), str(x.get("invoiceSeri")))
        for x in (rows if isinstance(rows, list) else [])
        if isinstance(x, dict)
    }
