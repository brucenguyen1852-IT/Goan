import asyncio
import base64
import json
import os
import re
import secrets
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx
from sqlalchemy import make_url

from app import models_registry  # noqa: F401
from app.config import settings
from app.core.constants import TripStatus, UserRole
from app.core.idempotency import is_protected
from app.database import SessionFactory
from app.domains.company import invoices, ledger
from app.domains.iam.constants import ROLES
from app.domains.trips.models import Trip
from app.domains.users import erasure
from app.domains.users.models import User
from scripts.books_e2e import admin, ok, refused, run, serve, setup, sql
from scripts.company_audit import check, results

TAX_CODE = "0401234567"
PASSWORD = "Mat khau#Gia$1"
SELLER = {
    "sellerLegalName": "Công ty TNHH GoAn Thử",
    "sellerTaxCode": TAX_CODE,
    "sellerAddressLine": "1 Bạch Đằng, Đà Nẵng",
    "sellerPhoneNumber": "0236123456",
    "sellerEmail": "",
}
PREFIX = "/services/einvoiceapplication/api/InvoiceAPI"
READ_TIMEOUT = 2
GENERAL = {
    "transactionUuid",
    "invoiceType",
    "templateCode",
    "invoiceSeries",
    "invoiceIssuedDate",
    "currencyCode",
    "adjustmentType",
    "paymentStatus",
    "cusGetInvoiceRight",
    "validation",
}
CORRECTION = {
    "adjustmentInvoiceType",
    "originalInvoiceId",
    "originalInvoiceIssueDate",
    "adjustedNote",
    "invoiceNote",
    "additionalReferenceDesc",
    "additionalReferenceDate",
}
BUYER = {
    "buyerName",
    "buyerLegalName",
    "buyerTaxCode",
    "buyerAddressLine",
    "buyerPhoneNumber",
    "buyerEmail",
    "buyerCountryCode",
    "buyerNotGetInvoice",
}
ITEM = {
    "itemCode",
    "itemName",
    "unitName",
    "unitPrice",
    "quantity",
    "itemTotalAmountWithoutTax",
    "taxPercentage",
    "taxAmount",
    "discount",
    "itemTotalAmountAfterDiscount",
    "itemTotalAmountWithTax",
    "selection",
}
MONEY = (
    "unitPrice",
    "itemTotalAmountWithoutTax",
    "taxAmount",
    "itemTotalAmountAfterDiscount",
    "itemTotalAmountWithTax",
)
BREAKDOWN = {"taxPercentage", "taxableAmount", "taxAmount", "taxableAmountPos", "taxAmountPos"}


EMPTY = {"errorCode": None, "description": None}
GONE = "Không tìm thấy bản ghi."
SHAPES: dict[str, tuple[int, dict]] = {
    "trống": (200, EMPTY | {"result": []}),
    "null": (200, EMPTY | {"result": None}),
    "thiếu": (200, EMPTY),
    "NOT_FOUND_DATA 200": (200, {"errorCode": "NOT_FOUND_DATA", "description": GONE}),
    "NOT_FOUND_DATA 400": (400, {"code": 400, "message": "NOT_FOUND_DATA", "data": GONE}),
    "chuỗi": (200, EMPTY | {"result": "không có"}),
    "NOT_FOUND_DATA 500": (500, {"code": 500, "message": "NOT_FOUND_DATA", "data": GONE}),
    "404": (404, {"status": 404, "error": "Not Found"}),
    "400 lạ": (400, {"code": 400, "message": "TAX_CODE_INVALID", "data": "Sai mã số thuế"}),
    "GENERAL": (500, {"error": "Internal Server Error", "message": "GENERAL"}),
}


class Fake:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.tokens: set[str] = set()
        self.logins = 0
        self.life: object = "3600"
        self.login_open = True
        self.creates: list[dict] = []
        self.lookups = 0
        self.issued: dict[str, list[dict]] = {}
        self.busy: set[str] = set()
        self.hidden: set[str] = set()
        self.wrong: list[str] = []
        self.plan: list[str] = []
        self.lookup_plan: list[str] = []
        self.pdf_plan: list[str] = []
        self.gate = threading.Event()
        self.held = threading.Event()

    def expect(self, fine: object, what: object) -> None:
        if not fine:
            self.wrong.append(str(what))

    def issue(self, body: dict) -> dict:
        general = body["generalInvoiceInfo"]
        with self.lock:
            number = 100 + sum(len(x) for x in self.issued.values())
            made = {
                "supplierTaxCode": TAX_CODE,
                "invoiceNo": f"{general['invoiceSeries']}{number}",
                "transactionID": secrets.token_hex(9),
                "reservationCode": secrets.token_hex(8).upper(),
                "codeOfTax": f"M2-27-{number:011d}",
            }
            self.issued.setdefault(general["transactionUuid"], []).append(made | {"body": body})
        return made

    def verify(self, body: dict) -> None:
        self.expect(
            list(body)
            == [
                "generalInvoiceInfo",
                "buyerInfo",
                "sellerInfo",
                "payments",
                "itemInfo",
                "taxBreakdowns",
            ],
            list(body),
        )
        general = body["generalInvoiceInfo"]
        fixing = general["adjustmentType"] != "1"
        self.expect(set(general) == GENERAL | (CORRECTION if fixing else set()), sorted(general))
        dates = ["invoiceIssuedDate"]
        dates += ["originalInvoiceIssueDate", "additionalReferenceDate"] if fixing else []
        for key in dates:
            value = general[key]
            self.expect(
                type(value) is int and value % 1000 == 0 and value > 1_500_000_000_000, (key, value)
            )
        self.expect(abs(general["invoiceIssuedDate"] / 1000 - time.time()) < 20, "ngày lập xa giờ")
        self.expect(general["invoiceType"] == general["templateCode"][0], general)
        self.expect(general["adjustmentType"] in ("1", "3", "5"), general)
        self.expect(general["currencyCode"] == "VND" and general["validation"] == 1, general)
        self.expect(
            type(general["paymentStatus"]) is bool and general["cusGetInvoiceRight"] is True,
            general,
        )
        if fixing:
            self.expect(general["adjustmentInvoiceType"] == "1", general)
            self.expect(0 < len(general["additionalReferenceDesc"]) <= 225, general)
            self.expect(0 < len(general["adjustedNote"]) <= 255, general)
            verb = "Thay thế" if general["adjustmentType"] == "3" else "Điều chỉnh"
            start = f"{verb} cho hóa đơn Mẫu số {general['invoiceType']} ký hiệu "
            self.expect(general["invoiceNote"].startswith(start), general["invoiceNote"])
            self.expect(len(general["invoiceNote"]) <= 500, len(general["invoiceNote"]))
            self.expect(re.fullmatch("[A-Za-z0-9]{7,15}", general["originalInvoiceId"]), general)
        self.expect(set(body["buyerInfo"]) == BUYER, body["buyerInfo"])
        self.expect(body["sellerInfo"] == SELLER, body["sellerInfo"])
        for part in ("buyerInfo", "sellerInfo"):
            self.expect(
                all(type(v) is str for k, v in body[part].items() if k != "buyerNotGetInvoice"),
                body[part],
            )
        buyer = body["buyerInfo"]
        self.expect(bool(buyer["buyerName"] or buyer["buyerLegalName"]), buyer)
        self.expect(buyer["buyerNotGetInvoice"] == int(not buyer["buyerAddressLine"]), buyer)
        self.expect(re.fullmatch("[0-9]{0,15}", buyer["buyerPhoneNumber"]), buyer)
        self.expect(body["payments"] == [{"paymentMethodName": "TM/CK"}], body["payments"])
        sums: dict[object, list[int]] = {}
        adjusting = general["adjustmentType"] == "5"
        up = True
        for item in body["itemInfo"]:
            extra = {"adjustmentTaxAmount", "isIncreaseItem"} if adjusting else set()
            self.expect(set(item) == ITEM | extra, sorted(item))
            self.expect(all(type(item[k]) is int for k in MONEY), item)
            up = item.get("isIncreaseItem", True)
            self.expect(item["discount"] == 0 and item["selection"] == 1, item)
            self.expect(item["itemCode"] == "", item)
            self.expect((item["unitPrice"] < 0) == (not up) or item["unitPrice"] == 0, item)
            self.expect(all(item[k] >= 0 for k in MONEY[1:]), item)
            quantity = Decimal(str(item["quantity"]))
            self.expect(quantity > 0 and quantity == round(quantity, 3), item)
            whole = abs(quantity * item["unitPrice"])
            self.expect(abs(whole - item["itemTotalAmountWithoutTax"]) <= Decimal("0.5"), item)
            self.expect(
                item["itemTotalAmountWithoutTax"] == item["itemTotalAmountAfterDiscount"]
                and item["itemTotalAmountWithoutTax"] + item["taxAmount"]
                == item["itemTotalAmountWithTax"],
                item,
            )
            self.expect(not adjusting or item["adjustmentTaxAmount"] == item["taxAmount"], item)
            form, rate = general["invoiceType"], item["taxPercentage"]
            exact = Decimal(item["itemTotalAmountWithoutTax"] * max(rate, 0)) / 100
            self.expect(abs(item["taxAmount"] - exact) <= Decimal("1.5"), ("lệch thuế", item))
            self.expect(rate == -2 if form == "2" else rate in (0, 5, 8, 10), item)
            both = sums.setdefault(rate, [0, 0])
            both[0] += item["itemTotalAmountWithoutTax"]
            both[1] += item["taxAmount"]
        for part in body["taxBreakdowns"]:
            self.expect(set(part) == BREAKDOWN, sorted(part))
            self.expect(part["taxableAmountPos"] is up and part["taxAmountPos"] is up, part)
            exact = Decimal(part["taxableAmount"] * max(part["taxPercentage"], 0)) / 100
            self.expect(abs(part["taxAmount"] - exact) <= Decimal("1.5"), ("lệch thuế", part))
        said = {
            p["taxPercentage"]: [p["taxableAmount"], p["taxAmount"]] for p in body["taxBreakdowns"]
        }
        self.expect(said == sums, (said, sums))


fake = Fake()


class Provider(BaseHTTPRequestHandler):
    def log_message(self, *_: object) -> None:
        pass

    def _reply(self, code: int, body: object, raw: bytes | None = None) -> None:
        data = raw if raw is not None else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        fake.wrong.append(f"GET {self.path}")
        self._reply(405, {"code": 405})

    def do_POST(self) -> None:
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        url = urlsplit(self.path)
        if url.path == "/auth/login":
            self._login(raw)
            return
        cookie = self.headers.get("Cookie", "")
        fake.expect(cookie.startswith("access_token=") and ";" not in cookie, "cookie")
        fake.expect("Authorization" not in self.headers, "Authorization")
        if cookie.removeprefix("access_token=") not in fake.tokens:
            if url.path.startswith(f"{PREFIX}/InvoiceWS/createInvoice"):
                fake.creates.append({"refused": 401})
            self._reply(401, None, b"Unauthorized")
            return
        route = url.path.removeprefix(PREFIX)
        if route == "/InvoiceWS/searchInvoiceByTransactionUuid":
            self._lookup(parse_qs(url.query), raw)
            return
        fake.expect(url.query == "", url.query)
        fake.expect(self.headers["Content-Type"] == "application/json", "Content-Type")
        body = json.loads(raw)
        if route == f"/InvoiceWS/createInvoice/{TAX_CODE}":
            self._create(body)
        elif route == "/InvoiceUtilsWS/getInvoiceRepresentationFile":
            self._pdf(body)
        elif route == "/InvoiceUtilsWS/getAllInvoiceTemplates":
            fake.expect(body == {"taxCode": TAX_CODE, "invoiceType": "all"}, body)
            self._reply(200, {"template": [{"templateCode": "2/001", "invoiceSeri": "C27TGA"}]})
        else:
            fake.wrong.append(self.path)
            self._reply(404, {"code": 404})

    def _login(self, raw: bytes) -> None:
        body = json.loads(raw)
        fake.logins += 1
        fake.expect(body == {"username": "0401234567-1", "password": PASSWORD}, "login")
        if not fake.login_open:
            self._reply(401, {"message": f"Sai mật khẩu {body['password']}"})
            return
        token = f"tok-{secrets.token_hex(12)}"
        fake.tokens.add(token)
        self._reply(200, {"access_token": token, "expires_in": fake.life})

    def _create(self, body: dict) -> None:
        key = body["generalInvoiceInfo"]["transactionUuid"]
        with fake.lock:
            fake.expect(key not in fake.busy, f"hai yêu cầu cùng lúc {key}")
            fake.busy.add(key)
        try:
            fake.creates.append(body)
            fake.verify(body)
            self._answer(fake.plan.pop(0) if fake.plan else "ok", body)
        finally:
            fake.busy.discard(key)

    def _answer(self, plan: str, body: dict) -> None:
        if plan == "refuse":
            said = "Ký hiệu hoá đơn chưa đăng ký"
            self._reply(200, {"errorCode": "INVOICE_SERIES_NOT_FOUND", "description": said})
        elif plan == "refuse400":
            self._reply(400, {"code": 400, "message": "BAD_REQUEST", "data": "Hết số hoá đơn"})
        elif plan == "500":
            self._reply(500, {"code": 500, "message": "INTERNAL_SERVER_ERROR"})
        elif plan == "502 mã chữ":
            self._reply(502, {"code": "BAD_REQUEST_TAX", "message": "BAD_REQUEST_TAX"})
        elif plan == "hết hạn GENERAL":
            fake.tokens.clear()
            self._reply(500, {"error": "Internal Server Error", "message": "GENERAL"})
        elif plan.startswith("200 mã "):
            self._reply(200, {"errorCode": plan.removeprefix("200 mã "), "description": "Có lỗi"})
        elif plan == "400 hết giờ":
            self._reply(400, {"code": 400, "message": "READ_TIME_OUT", "data": "Hết giờ"})
        elif plan == "JSON lồng":
            self._reply(200, None, b"[" * 200000)
        elif plan == "NUL":
            said = "Sai\x00 ký hiệu \ud800"
            self._reply(400, {"code": 400, "message": "INVOICE_SERIAL_NOT_FOUND", "data": said})
        elif plan == "200 số 500":
            self._reply(200, {"code": 500, "message": "INTERNAL_SERVER_ERROR"})
        elif plan == "408":
            self._reply(408, {"code": 408, "message": "TIMEOUT"})
        elif plan == "400 trống":
            self._reply(400, {})
        else:
            made = fake.issue(body)
            if plan == "ok":
                self._reply(200, {"errorCode": None, "description": None, "result": made})
            elif plan == "mã 200":
                self._reply(200, {"errorCode": 200, "description": None, "result": made})
            elif plan == "lỗi kèm số":
                self._reply(200, {"errorCode": "MAIL_FAILED", "result": made})
            elif plan == "chậm":
                time.sleep(READ_TIMEOUT + 1)
            elif plan == "rác":
                self._reply(200, None, b"<html>OK</html>")
            elif plan == "nhận chưa có số":
                fake.hidden.add(body["generalInvoiceInfo"]["transactionUuid"])
                self._reply(200, {"errorCode": "", "result": made | {"invoiceNo": ""}})
            elif plan == "giữ":
                fake.held.set()
                fake.gate.wait(10)
                self.close_connection = True

    def _lookup(self, query: dict, raw: bytes) -> None:
        fake.lookups += 1
        fake.expect(raw == b"", "tra cứu có thân")
        kind = self.headers["Content-Type"]
        fake.expect(kind == "application/x-www-form-urlencoded", kind)
        fake.expect(set(query) == {"supplierTaxCode", "transactionUuid"}, query)
        fake.expect(query["supplierTaxCode"] == [TAX_CODE], query)
        found = [
            {k: v for k, v in x.items() if k != "body"}
            for x in fake.issued.get(query["transactionUuid"][0], [])
            if query["transactionUuid"][0] not in fake.hidden
        ]
        plan = fake.lookup_plan.pop(0) if fake.lookup_plan else "thật"
        if plan == "lỗi":
            self._reply(500, {"code": 500, "message": "INTERNAL_SERVER_ERROR"})
        elif plan == "chờ":
            fake.held.set()
            fake.gate.wait(10)
            self._reply(200, {"errorCode": None, "description": None, "result": []})
        elif plan == "dòng chưa có số":
            self._reply(200, {"errorCode": None, "result": [{"invoiceNo": "", "status": None}]})
        elif plan in SHAPES:
            self._reply(*SHAPES[plan])
        else:
            self._reply(200, {"errorCode": None, "description": None, "result": found})

    def _pdf(self, body: dict) -> None:
        numbers = [x["invoiceNo"] for rows in fake.issued.values() for x in rows]
        fake.expect(set(body) == {"supplierTaxCode", "templateCode", "invoiceNo", "fileType"}, body)
        fake.expect(body["invoiceNo"] in numbers and body["fileType"] == "PDF", body)
        fake.expect(
            body["supplierTaxCode"] == TAX_CODE and body["templateCode"][1:] == "/001", body
        )
        empty = bool(fake.pdf_plan) and fake.pdf_plan.pop(0) == "trống"
        data = b"" if empty else b"%PDF-1.7 " + body["invoiceNo"].encode()
        self._reply(
            200,
            {
                "errorCode": 200,
                "fileName": f"{body['invoiceNo']}.pdf",
                "fileToBytes": base64.b64encode(data).decode(),
            },
        )


class Api:
    def __init__(self, port: int) -> None:
        self.port = port
        self.logs: list[Path] = []
        self.server: subprocess.Popen | None = None

    def start(self, **env: str) -> None:
        log = Path(tempfile.gettempdir()) / f"{os.environ['INVOICES_INNER']}-{len(self.logs)}.log"
        self.logs.append(log)
        self.server = serve(self.port, os.environ | env, log)

    def stop(self, how: int = signal.SIGTERM) -> None:
        assert self.server is not None
        self.server.send_signal(how)
        self.server.wait(timeout=30)

    def text(self) -> str:
        return "\n".join(x.read_text() for x in self.logs)


said: list[str] = []


def listen(client: httpx.Client) -> None:
    def keep(response: httpx.Response) -> None:
        said.append(response.read().decode("utf-8", "replace") + str(response.headers))

    client.event_hooks["response"].append(keep)
    client.timeout = httpx.Timeout(30)


def line(price: int | str, quantity: str = "1", rate: int | None = None, name: str = "Phí") -> dict:
    return {"name": name, "quantity": quantity, "price": str(price), "vat_rate": rate}


def draft(client: httpx.Client, *lines: dict, **extra: object) -> dict:
    return ok(client.post("/invoices", json={"lines": list(lines) or [line(100000)], **extra}), 201)


def send(client: httpx.Client, row: dict, plan: str = "ok", **kwargs: object) -> dict:
    fake.plan = [plan]
    out = ok(client.post(f"/invoices/{row['id']}/send", json={"seen": row["version"]}, **kwargs))
    fake.plan = []
    return out


def issue(client: httpx.Client, *lines: dict, **extra: object) -> dict:
    return send(client, draft(client, *lines, **extra))


def ago(row: dict, seconds: int) -> None:
    run(
        sql(
            "UPDATE company_invoices SET sent_at = now() - make_interval(secs => :s) WHERE id = :i",
            s=seconds,
            i=uuid.UUID(row["id"]),
        )
    )


def ended(row: dict, seconds: int) -> None:
    run(
        sql(
            "UPDATE company_invoices SET sent_at = sent_at + (now() - make_interval(secs => :s) "
            "- ended_at), ended_at = now() - make_interval(secs => :s) WHERE id = :i",
            s=seconds,
            i=uuid.UUID(row["id"]),
        )
    )


def put(client: httpx.Client, row: dict, **body: object) -> httpx.Response:
    return client.put(f"/invoices/{row['id']}", json={"seen": row["version"], **body})


def every(client: httpx.Client, query: str = "") -> dict:
    out = ok(client.get(f"/invoices?limit=100{query}"))
    while len(out["items"]) < out["total"]:
        more = ok(client.get(f"/invoices?limit=100&offset={len(out['items'])}{query}"))["items"]
        assert more
        out["items"] += more
    return out


def verify(client: httpx.Client, row: dict) -> dict:
    return ok(client.post(f"/invoices/{row['id']}/check"))


def fetch(client: httpx.Client, row: dict) -> dict:
    return next(x for x in every(client)["items"] if x["id"] == row["id"])


def copies(row: dict) -> int:
    return len(fake.issued.get(row["transaction_uuid"], []))


def sent_total(row: dict) -> int:
    items = fake.issued[row["transaction_uuid"]][0]["body"]["itemInfo"]
    return sum(x["itemTotalAmountWithTax"] for x in items)


def states(rows: list[dict]) -> list[str]:
    return [x["state"] for x in rows]


def tax(client: httpx.Client, year: int, vat: str, basis: str = "commission") -> None:
    body = {
        "vat_method": vat,
        "cit_method": "income",
        "vat_percent": "5",
        "cit_percent": "5",
        "output_vat_rate": "10",
        "cit_rate": "15",
        "revenue_basis": basis,
    }
    ok(client.put(f"/tax-years/{year}", json=body))


async def missing(**changed: str) -> list[str]:
    old = {k: getattr(settings, k) for k in changed}
    for key, value in changed.items():
        setattr(settings, key, value)
    try:
        async with SessionFactory() as db:
            return (await invoices.status(db)).missing
    finally:
        for key, value in old.items():
            setattr(settings, key, value)


def ready(accountant: httpx.Client, years: set[int]) -> None:
    before = ok(accountant.get("/invoices/status"))
    check(
        "Chưa hỏi kế toán về thuế năm nay thì chỉ thiếu đúng việc đó",
        before["on"] and len(before["missing"]) == 1 and "xác nhận" in before["missing"][0],
        before,
    )
    row = draft(accountant)
    refused(
        "Còn thiếu thì không gửi",
        accountant.post(f"/invoices/{row['id']}/send", json={"seen": row["version"]}),
    )
    check("Không gửi thì S-Invoice không nhận gì", not fake.creates and not fake.logins)
    ok(accountant.delete(f"/invoices/{row['id']}"), 204)
    for year in years:
        tax(accountant, year, "percent")
    now = ok(accountant.get("/invoices/status"))
    check(
        "Đủ hết thì gửi được, thuế tỷ lệ dùng mẫu 2",
        (now["missing"], now["form"], now["template"], now["series"])
        == ([], "2", "2/001", "C27TGA"),
        now,
    )
    for key, value, word in (
        ("EINVOICE_PROVIDER", "off", "kết nối"),
        ("EINVOICE_USERNAME", "", "tài khoản"),
        ("EINVOICE_PASSWORD", "", "tài khoản"),
        ("EINVOICE_TEMPLATE", "", "mẫu số"),
        ("EINVOICE_TEMPLATE", "1/001", "mẫu số 2"),
        ("EINVOICE_SERIES", "", "ký hiệu"),
        ("COMPANY_NAME", "", "tên công ty"),
        ("COMPANY_TAX_CODE", "", "mã số thuế công ty"),
        ("COMPANY_ADDRESS", "", "địa chỉ công ty"),
    ):
        got = run(missing(**{key: value}))
        check(f"{key}={value or 'trống'} thì báo thiếu", len(got) == 1 and word in got[0], got)
    fresh = type(settings).model_fields
    check(
        "Mặc định là tắt, chờ S-Invoice 100 giây",
        (fresh["EINVOICE_PROVIDER"].default, fresh["EINVOICE_READ_TIMEOUT"].default)
        == ("off", 100),
    )


def drafting(accountant: httpx.Client) -> None:
    lines = [
        line(33333, "1.5", name="Phí tư vấn"),
        line(150000, "2", name="Đưa xe đi đăng kiểm"),
        line(1001, "0.125", name="Phí chờ"),
    ]
    row = draft(accountant, *lines, note="Thử")
    check(
        "Thuế tỷ lệ: tiền từng dòng làm tròn về đồng, không có thuế",
        (row["amount"], row["vat_amount"], row["total"], row["state"], row["lines"][0]["unit"])
        == ("350125", "0", "350125", "draft", "lần"),
        row,
    )
    bad = {
        "Không có dòng nào": {"lines": []},
        "Số lượng quá 3 số lẻ": {"lines": [line(1000, "1.0001")]},
        "Số lượng 0": {"lines": [line(1000, "0")]},
        "Đơn giá lẻ hơn đồng": {"lines": [line("1000.5")]},
        "Thuế suất lạ": {"lines": [line(1000, rate=7)]},
        "Có mã số thuế mà thiếu tên công ty": {
            "lines": [line(1000)],
            "buyer_tax_code": "0401234568",
        },
        "Mã số thuế sai số chữ số": {
            "lines": [line(1000)],
            "buyer_tax_code": "04012345",
            "buyer_company": "A",
            "buyer_address": "B",
        },
        "Quá 50 dòng": {"lines": [line(1000)] * 51},
    }
    for name, body in bad.items():
        refused(f"Từ chối: {name}", accountant.post("/invoices", json=body), 422)
    refused(
        "Thuế tỷ lệ thì không ghi thuế suất",
        accountant.post("/invoices", json={"lines": [line(1000, rate=10)]}),
        400,
    )
    refused(
        "Tổng quá lớn bị từ chối, không lỗi máy chủ",
        accountant.post("/invoices", json={"lines": [line(99999999999, "900000")]}),
        400,
    )
    refused(
        "Gắn khoản phải thu không có thật",
        accountant.post("/invoices", json={"lines": [line(1000)], "bill_id": str(uuid.uuid4())}),
        400,
    )
    edited = ok(put(accountant, row, lines=[line(50000)]))
    check("Sửa nháp thì tiền tính lại", edited["total"] == "50000", edited["total"])
    refused(
        "Nội dung trên màn hình đã cũ thì không gửi",
        accountant.post(f"/invoices/{row['id']}/send", json={"seen": row["version"]}),
    )
    check("Số cũ không tới S-Invoice", fake.creates == [], len(fake.creates))
    two_tabs(accountant, edited)
    ok(accountant.delete(f"/invoices/{row['id']}"), 204)
    refused("Xoá rồi thì không còn", accountant.delete(f"/invoices/{row['id']}"), 404)


def two_tabs(accountant: httpx.Client, row: dict) -> None:
    for change in ({"paid": False}, {"note": "Ghi chú mới"}):
        old = draft(accountant, paid=True, note="Ghi chú cũ")
        same = {"lines": old["lines"], "paid": True, "note": "Ghi chú cũ"}
        ok(put(accountant, old, **same | change))
        refused(
            f"Bản kia đổi {next(iter(change))} thì thẻ này chưa gửi được",
            accountant.post(f"/invoices/{old['id']}/send", json={"seen": old["version"]}),
        )
    here = ok(put(accountant, row, lines=row["lines"], buyer_name="Chị Lan"))
    stale = put(accountant, row, lines=row["lines"], buyer_name="Anh Nam")
    refused("Hai thẻ cùng sửa: thẻ mở trước không ghi đè", stale)
    got = accountant.post(f"/invoices/{row['id']}/send", json={"seen": row["version"]})
    check(
        "Đổi người mua mà cùng tổng tiền thì người chưa thấy không gửi được",
        got.status_code == 409
        and got.json()["error"]["message"] == "Hoá đơn này vừa được sửa. Xem lại rồi gửi"
        and not fake.creates
        and here["total"] == row["total"]
        and fetch(accountant, row)["buyer_name"] == "Chị Lan",
        got.text,
    )
    refused(
        "Sửa mà không kèm dấu bản đang xem",
        accountant.put(f"/invoices/{row['id']}", json={"lines": [line(1)]}),
        422,
    )
    for field, value, word in (
        ("buyer_phone", "gọi 0905", "Số điện thoại người mua"),
        ("buyer_phone", "1234567", "Số điện thoại người mua"),
        ("buyer_phone", "+84 905 123 456 789 01", "Số điện thoại người mua"),
        ("buyer_email", "lan@", "Email người mua"),
        ("buyer_email", "a" * 170 + "@goan.vn", "Email người mua"),
    ):
        bad = accountant.post("/invoices", json={"lines": [line(1)], field: value})
        said_ = bad.json()["error"]["message"]
        check(
            f"{field}={value[:20]}: báo đúng ô sai", bad.status_code == 422 and word in said_, said_
        )


def sending(who: dict) -> dict:
    accountant, boss = who["accountant"], who["super_admin"]
    row = draft(
        accountant,
        line(33333, "1.5", name="Phí tư vấn"),
        line(150000, "2", name='Đưa xe "đi" đăng kiểm'),
        line(1001, "0.125", name="Phí chờ"),
        paid=True,
    )
    done = send(accountant, row)
    body = fake.creates[-1]
    check(
        "Gửi được: có số, mã tra cứu, mã cơ quan thuế, ai gửi, ngày xuất",
        done["state"] == "issued"
        and done["invoice_no"] == fake.issued[row["transaction_uuid"]][0]["invoiceNo"]
        and bool(done["reservation_code"] and done["tax_code_given"] and done["sent_by_name"])
        and done["issued_at"] == done["sent_at"]
        and done["error"] is None,
        done,
    )
    items = [
        [x["quantity"], x["unitPrice"], x["itemTotalAmountWithoutTax"], x["taxPercentage"]]
        for x in body["itemInfo"]
    ]
    check(
        "Nội dung gửi đi đúng từng số",
        items == [[1.5, 33333, 50000, -2], [2, 150000, 300000, -2], [0.125, 1001, 125, -2]]
        and body["taxBreakdowns"]
        == [
            {
                "taxPercentage": -2,
                "taxableAmount": 350125,
                "taxAmount": 0,
                "taxableAmountPos": True,
                "taxAmountPos": True,
            }
        ],
        body,
    )
    general = body["generalInvoiceInfo"]
    issued_ms = int(datetime.fromisoformat(done["issued_at"]).timestamp()) * 1000
    check(
        "Mẫu 2, ký hiệu, đã trả tiền, người tiêu dùng, ngày trên hoá đơn khớp ngày lưu",
        (general["invoiceType"], general["templateCode"], general["invoiceSeries"])
        == ("2", "2/001", "C27TGA")
        and general["paymentStatus"] is True
        and general["invoiceIssuedDate"] == issued_ms
        and body["buyerInfo"]["buyerName"] == "Bán cho người tiêu dùng",
        general,
    )
    where = f"/invoices/{row['id']}"
    refused(
        "Đã xuất: không gửi lại", accountant.post(f"{where}/send", json={"seen": done["version"]})
    )
    refused("Đã xuất: không sửa", put(accountant, done, lines=[line(1)]))
    refused("Đã xuất: không xoá", accountant.delete(where))
    refused("Đã xuất: không cần kiểm tra", accountant.post(f"{where}/check"))
    check("Bấm lại sau khi xuất vẫn một hoá đơn", copies(row) == 1, copies(row))

    for name, clients in (("Bấm đúp", (accountant,) * 5), ("Hai người", (accountant, boss) * 2)):
        row, before = draft(accountant), len(fake.creates)

        def press(client: httpx.Client, row: dict = row) -> int:
            url = f"/invoices/{row['id']}/send"
            return client.post(url, json={"seen": row["version"]}).status_code

        with ThreadPoolExecutor(len(clients)) as pool:
            codes = sorted(pool.map(press, clients))
        check(
            f"{name} cùng lúc: một lần gửi, một hoá đơn",
            codes == [200] + [409] * (len(clients) - 1)
            and (copies(row), len(fake.creates) - before) == (1, 1),
            (codes, copies(row)),
        )
    row = draft(accountant)
    key = {"Idempotency-Key": secrets.token_hex(8)}
    first, again = (send(accountant, row, headers=key) for _ in range(2))
    check("Gửi lại cùng khoá trả đúng kết quả cũ", first == again and copies(row) == 1)
    check(
        "Các thao tác tạo hoá đơn đều nằm trong danh sách chống trùng",
        all(
            is_protected("POST", f"/api/v1/ops/company/invoices{x}")
            for x in ("", "/x/send", "/x/fix", "/x/settle", "/from-commission")
        ),
    )
    logins = fake.logins
    issue(accountant)
    check("Khoá đăng nhập dùng lại, không đăng nhập mỗi lần", fake.logins == logins, fake.logins)
    return done


def add_bill(client: httpx.Client, day: date | None = None, number: str | None = None) -> str:
    body = {
        "direction": "receivable",
        "counterparty": "Quán thử",
        "description": "Thu phí dịch vụ",
        "category": "other_income",
        "amount": "100000",
        "issued_on": str(day or ledger.today()),
        "invoice_no": number,
    }
    return ok(client.post("/bills", json=body), 201)["id"]


def shown(client: httpx.Client, bill_id: str, month: str | None = None) -> dict:
    rows = ok(client.get(f"/bills?period={month or f'{ledger.today():%Y-%m}'}"))
    return next(x for x in rows if x["id"] == bill_id)


def bills(accountant: httpx.Client) -> None:
    today = ledger.today()

    month = f"{today:%Y-%m}"
    a, typed = add_bill(accountant), add_bill(accountant, number="AB123")
    closed = add_bill(accountant, date(2025, 1, 15))
    ok(accountant.post("/periods/2025-01/close"))
    check("Khoản phải thu mới chưa gắn hoá đơn nào", shown(accountant, a, month)["invoice"] is None)
    refused(
        "Khoản đã ghi số hoá đơn thì không lập thêm",
        accountant.post("/invoices", json={"lines": [line(1)], "bill_id": typed}),
    )

    def press(_: int) -> httpx.Response:
        return accountant.post("/invoices", json={"lines": [line(100000)], "bill_id": a})

    with ThreadPoolExecutor(4) as pool:
        got = sorted(pool.map(press, range(4)), key=lambda x: x.status_code)
    first = got[0].json()
    check(
        "Bốn người cùng lập cho một khoản phải thu: một bản, ba người được chỉ bản đang có",
        [x.status_code for x in got] == [201, 409, 409, 409]
        and "hoá đơn nháp 100.000" in got[1].json()["error"]["message"],
        [x.text for x in got[1:]],
    )
    check(
        "Khoản phải thu chỉ ra bản nháp đang gắn",
        shown(accountant, a, month)["invoice"]
        == {"id": first["id"], "state": "draft", "invoice_no": None},
        shown(accountant, a, month)["invoice"],
    )
    other = draft(accountant)
    refused(
        "Chuyển bản nháp khác sang khoản đã có hoá đơn",
        put(accountant, other, lines=other["lines"], bill_id=a),
    )
    failed = send(accountant, first, "refuse")
    taken = ok(put(accountant, other, lines=other["lines"], bill_id=a))
    check(
        "Bản bị từ chối nhả khoản phải thu ra", taken["bill_id"] == a and failed["can_edit"], failed
    )
    refused(
        "Bản bị từ chối gửi lại thì phải chịu thua bản đang giữ khoản",
        accountant.post(f"/invoices/{first['id']}/send", json={"seen": first["version"]}),
    )
    ok(accountant.delete(f"/invoices/{first['id']}"), 204)
    first = send(accountant, taken)
    now = shown(accountant, a, month)
    check(
        "Xuất xong: khoản phải thu mang số hoá đơn",
        now["invoice_no"] == first["invoice_no"] == now["invoice"]["invoice_no"]
        and now["invoice"]["state"] == "issued",
        now,
    )
    again = accountant.post("/invoices", json={"lines": [line(1)], "bill_id": a})
    check(
        "Đã xuất rồi thì báo đúng số đang có",
        again.status_code == 409 and first["invoice_no"] in again.text,
        again.text,
    )
    fixed = ok(
        accountant.post(
            f"/invoices/{first['id']}/fix", json={"way": "replace", "reason": "Sai tên"}
        ),
        201,
    )
    fixed = ok(put(accountant, fixed, lines=[line(90000)], bill_id=None))
    held = shown(accountant, a, month)["invoice"]["id"]
    done = send(accountant, fixed)
    now = shown(accountant, a, month)
    check(
        "Thay thế: khoản phải thu theo số mới, bản đang soạn chưa chiếm chỗ bản gốc",
        held == first["id"]
        and now["invoice_no"] == done["invoice_no"] == now["invoice"]["invoice_no"]
        and now["invoice"]["id"] == done["id"],
        now,
    )
    row = issue(accountant, bill_id=closed)
    now = shown(accountant, closed, "2025-01")
    check(
        "Tháng đã khoá: không ghi số vào khoản phải thu nhưng vẫn chỉ ra hoá đơn, không lập được cái thứ hai",
        now["invoice_no"] is None
        and now["invoice"]["invoice_no"] == row["invoice_no"]
        and accountant.post("/invoices", json={"lines": [line(1)], "bill_id": closed}).status_code
        == 409,
        now,
    )


def outcomes(accountant: httpx.Client, api: Api) -> None:
    row = draft(accountant, buyer_name="Chị Lan")
    failed = send(accountant, row, "refuse")
    check(
        "S-Invoice từ chối: ghi đúng lời họ, chưa có hoá đơn",
        failed["state"] == "failed"
        and "Ký hiệu hoá đơn chưa đăng ký" in failed["error"]
        and copies(row) == 0,
        failed["error"],
    )
    edited = ok(put(accountant, row, lines=[line(120000)], buyer_name="Chị Lan"))
    lookups = fake.lookups
    done = send(accountant, edited)
    check(
        "Sửa rồi gửi lại: giữ mã giao dịch, hỏi lại trước khi gửi, một hoá đơn đúng tiền",
        done["state"] == "issued"
        and done["transaction_uuid"] == row["transaction_uuid"]
        and fake.lookups == lookups + 1
        and (copies(row), sent_total(row)) == (1, 120000),
        done,
    )
    row = draft(accountant)
    failed = send(accountant, row, "refuse400")
    check(
        "Mã 400 có lời giải thích là từ chối rõ ràng",
        failed["state"] == "failed" and "Hết số hoá đơn" in failed["error"],
        failed["error"],
    )
    ok(accountant.delete(f"/invoices/{row['id']}"), 204)
    check("Bản bị từ chối xoá được", copies(row) == 0)

    done = send(accountant, draft(accountant), "mã 200")
    check("errorCode 200 kèm số hoá đơn là thành công", done["state"] == "issued", done["error"])

    for plan, real in (
        ("500", 0),
        ("200 số 500", 0),
        ("200 mã TIMEOUT", 0),
        ("200 mã GENERAL", 0),
        ("400 hết giờ", 0),
        ("502 mã chữ", 0),
        ("408", 0),
        ("400 trống", 0),
        ("JSON lồng", 0),
        ("chậm", 1),
        ("rác", 1),
        ("lỗi kèm số", 1),
    ):
        row, before = draft(accountant), len(fake.creates)
        began = time.monotonic()
        unsure = send(accountant, row, plan)
        fine = (
            unsure["state"] == "unsure"
            and "Kiểm tra" in unsure["error"]
            and copies(row) == real
            and len(fake.creates) == before + 1
            and time.monotonic() - began < READ_TIMEOUT + 3
        )
        check(f"Trả lời '{plan}': chưa rõ, không tự gửi lại", fine, unsure["error"])
        where = f"/invoices/{row['id']}"
        codes = [
            accountant.post(f"{where}/send", json={"seen": row["version"]}).status_code,
            put(accountant, row, lines=[line(1)]).status_code,
            accountant.delete(where).status_code,
            accountant.post(
                f"{where}/fix", json={"way": "replace", "reason": "Thử sửa"}
            ).status_code,
        ]
        early = verify(accountant, row)
        if real:
            number = fake.issued[row["transaction_uuid"]][0]["invoiceNo"]
            fine = (early["state"], early["invoice_no"], early["issued_at"]) == (
                "issued",
                number,
                unsure["sent_at"],
            )
        else:
            fine = early["state"] == "unsure" and early["error"] != unsure["error"]
            ended(row, 902)
            late = verify(accountant, row)
            fine = fine and late["state"] == "failed" and "Gửi lại y nguyên" in late["error"]
        check(
            f"Trả lời '{plan}': khoá mọi thao tác tới khi kiểm tra ra kết quả thật",
            fine and codes == [409] * 4 and len(fake.creates) == before + 1,
            (codes, early["state"], early["error"]),
        )
        if not real:
            again = send(accountant, row)
            fine = again["state"] == "issued" and copies(row) == 1
            check(f"Trả lời '{plan}': gửi lại sau đó được đúng một hoá đơn", fine, again)

    row = send(accountant, draft(accountant), "NUL")
    check(
        "Lời từ chối có ký tự NUL vẫn ghi được",
        row["state"] == "failed" and "Sai ký hiệu" in row["error"],
        row["error"],
    )

    row = draft(accountant)
    send(accountant, row, "500")
    ended(row, 897)
    longer = "UPDATE company_invoices SET sent_at = sent_at - interval '90 s' WHERE id = :i"
    run(sql(longer, i=uuid.UUID(row["id"])))
    early = verify(accountant, row)
    ended(row, 902)
    for plan in ("lỗi", "chuỗi", "404", "NOT_FOUND_DATA 500", "400 lạ", "GENERAL"):
        fake.lookup_plan = [plan]
        got = verify(accountant, row)
        check(f"Tra cứu trả '{plan}' thì vẫn chưa rõ", got["state"] == "unsure", got["error"])
    late = verify(accountant, row)
    check(
        "Mốc 15 phút tính từ lúc lần gửi kết thúc",
        (early["state"], late["state"]) == ("unsure", "failed") and "15 phút" in early["error"],
        (early["error"], late["error"]),
    )
    refused("Đã rõ thì không cần kiểm tra", accountant.post(f"/invoices/{row['id']}/check"))
    for plan in ("trống", "null", "thiếu", "NOT_FOUND_DATA 200", "NOT_FOUND_DATA 400"):
        row = draft(accountant)
        send(accountant, row, "500")
        ended(row, 902)
        fake.lookup_plan = [plan]
        got = verify(accountant, row)
        fake.lookup_plan = [plan]
        code = accountant.delete(f"/invoices/{row['id']}").status_code
        check(
            f"Tra cứu trả '{plan}' là không có hoá đơn",
            (got["state"], code) == ("failed", 204),
            (got["error"], code),
        )
    numbering(accountant)
    lost(accountant)
    row = draft(accountant)
    send(accountant, row, "refuse")
    ended(row, 3600)
    refused_at = fetch(accountant, row)["sent_at"]
    before, fake.lookup_plan = len(fake.creates), ["lỗi"]
    held = send(accountant, row)
    check(
        "Chưa hỏi được về lần trước thì không gửi lại, giữ giờ của lần gửi thật",
        (held["state"], len(fake.creates), held["sent_at"]) == ("failed", before, refused_at),
        held["error"],
    )
    row = draft(accountant)
    send(accountant, row, "chậm")
    fake.issued[row["transaction_uuid"]] *= 2
    twins = verify(accountant, row)
    check(
        "S-Invoice có hai hoá đơn một mã giao dịch: báo rõ cả hai, không chọn bừa",
        twins["state"] == "unsure" and "2 hoá đơn" in twins["error"],
        twins["error"],
    )
    fake.issued[row["transaction_uuid"]].pop()
    verify(accountant, row)
    tokens(accountant, api)


def numbering(accountant: httpx.Client) -> None:
    row, before = draft(accountant), len(fake.creates)
    got = send(accountant, row, "nhận chưa có số")
    key = row["transaction_uuid"]
    check(
        "S-Invoice nhận mà chưa cấp số: nói rõ là đã nhận",
        (got["state"], got["accepted"]) == ("unsure", True)
        and got["error"].startswith("S-Invoice đã nhận, đang cấp số"),
        got["error"],
    )
    seen = []
    for seconds in (85, 125, 902, 86400):
        ended(row, seconds)
        seen.append(verify(accountant, row)["state"])
    for plan in ("NOT_FOUND_DATA 400", "null", "lỗi"):
        fake.lookup_plan = [plan]
        seen.append(verify(accountant, row)["state"])
    codes = [
        accountant.post(f"/invoices/{row['id']}/send", json={"seen": row["version"]}).status_code,
        put(accountant, row, lines=[line(1)]).status_code,
        accountant.delete(f"/invoices/{row['id']}").status_code,
    ]
    check(
        "Đã nhận thì máy không bao giờ kết luận là hỏng, dù tra không ra cả ngày",
        seen == ["unsure"] * 7 and codes == [409] * 3,
        (seen, codes),
    )
    fake.hidden.discard(key)
    done = verify(accountant, row)
    check(
        "Có số thì Kiểm tra lấy về, vẫn một hoá đơn",
        (done["state"], done["accepted"], copies(row), len(fake.creates) - before)
        == ("issued", False, 1, 1),
        done,
    )
    row = draft(accountant)
    send(accountant, row, "500")
    fake.lookup_plan = ["dòng chưa có số"]
    first = verify(accountant, row)
    ended(row, 902)
    second = verify(accountant, row)
    check(
        "Tra ra dòng chưa có số cũng là đã nhận",
        (first["accepted"], second["state"]) == (True, "unsure"),
        second["error"],
    )
    run(sql("DELETE FROM company_invoices WHERE id = :i", i=uuid.UUID(row["id"])))


def lost(accountant: httpx.Client) -> None:
    def missed() -> dict:
        row = draft(accountant)
        send(accountant, row, "chậm")
        fake.hidden.add(row["transaction_uuid"])
        ended(row, 902)
        out = verify(accountant, row)
        fake.hidden.discard(row["transaction_uuid"])
        assert out["state"] == "failed"
        return out

    row, before = missed(), len(fake.creates)
    refused("Tra không ra thì không sửa nội dung", put(accountant, row, lines=[line(77000)]))
    check("Và nói cho giao diện biết là không sửa được", row["can_edit"] is False, row)
    old = "UPDATE company_invoices SET series = 'C26TGA' WHERE id = :i"
    run(sql(old, i=uuid.UUID(row["id"])))
    late = send(accountant, row)
    check(
        "Hoá đơn hiện ra muộn: gửi lại thì nhận số, ngày, ký hiệu cũ, không tạo cái thứ hai",
        (late["state"], copies(row), len(fake.creates)) == ("issued", 1, before)
        and (late["issued_at"], late["sent_at"], late["series"])
        == (row["sent_at"], row["sent_at"], "C26TGA")
        and "so lại" in late["error"],
        late,
    )
    row = missed()
    fake.hidden.add(row["transaction_uuid"])
    while fake.busy:
        time.sleep(0.05)
    out = send(accountant, row, "refuse")
    fake.hidden.clear()
    codes = [
        put(accountant, out, lines=[line(70000)]).status_code,
        accountant.delete(f"/invoices/{row['id']}").status_code,
    ]
    now = fetch(accountant, row)
    check(
        "Gửi lại bị từ chối: vẫn nhớ lần trước chưa rõ, không cho sửa, xoá thì hỏi lại",
        (out["state"], out["can_edit"], codes, now["state"], copies(row))
        == ("failed", False, [409, 409], "issued", 1),
        (out, codes, now["state"]),
    )
    row = draft(accountant)
    send(accountant, row, "500")
    ended(row, 902)
    verify(accountant, row)
    run(sql(old, i=uuid.UUID(row["id"])))
    out = send(accountant, row, "refuse")
    used = fake.creates[-1]["generalInvoiceInfo"]["invoiceSeries"]
    check(
        "Lần trước chưa rõ thì gửi lại đúng ký hiệu cũ",
        (used, out["series"]) == ("C26TGA", "C26TGA"),
        (used, out["series"]),
    )
    ok(accountant.delete(f"/invoices/{row['id']}"), 204)
    row = missed()
    fake.lookup_plan = ["lỗi"]
    codes = [accountant.delete(f"/invoices/{row['id']}").status_code]
    held = fetch(accountant, row)["state"]
    codes.append(accountant.delete(f"/invoices/{row['id']}").status_code)
    now = fetch(accountant, row)
    check(
        "Xoá bản tra không ra: hỏi lại ngay lúc xoá, có thật thì thành đã xuất chứ không mất",
        (codes, held, now["state"], now["invoice_no"])
        == ([409, 409], "failed", "issued", fake.issued[row["transaction_uuid"]][0]["invoiceNo"]),
        (codes, held, now["state"]),
    )
    row = draft(accountant)
    send(accountant, row, "500")
    ended(row, 902)
    verify(accountant, row)
    fake.held.clear()
    fake.gate.clear()
    fake.lookup_plan = ["chờ"]
    row_sent = fetch(accountant, row)
    with ThreadPoolExecutor(1) as pool:
        run(
            sql(
                "UPDATE company_invoices SET status = 'unsure' WHERE id = :i",
                i=uuid.UUID(row["id"]),
            )
        )
        stale = pool.submit(accountant.post, f"/invoices/{row['id']}/check")
        fake.held.wait(10)
        run(
            sql(
                "UPDATE company_invoices SET status = 'sending', sent_at = now(), ended_at = NULL WHERE id = :i",
                i=uuid.UUID(row["id"]),
            )
        )
        fake.gate.set()
        got = ok(stale.result(timeout=15))
    check(
        "Lời tra cứu của lần gửi trước không đụng vào lần đang gửi",
        (got["status"], row_sent["status"]) == ("sending", "failed"),
        got,
    )
    run(
        sql(
            "UPDATE company_invoices SET status = 'unsure', ended_at = now() - interval '1 hour' "
            "WHERE id = :i",
            i=uuid.UUID(row["id"]),
        )
    )
    fake.held.clear()
    fake.gate.clear()
    fake.lookup_plan = ["chờ"]
    accept = "UPDATE company_invoices SET accepted = :a WHERE id = :i"
    with ThreadPoolExecutor(1) as pool:
        stale = pool.submit(accountant.post, f"/invoices/{row['id']}/check")
        fake.held.wait(10)
        run(sql(accept, a=True, i=uuid.UUID(row["id"])))
        fake.gate.set()
        got = ok(stale.result(timeout=15))
    check(
        "S-Invoice vừa báo đã nhận thì lời tra cứu rỗng tới muộn không kết luận là hỏng",
        got["state"] == "unsure",
        got,
    )
    run(sql(accept, a=False, i=uuid.UUID(row["id"])))
    run(
        sql(
            "UPDATE company_invoices SET status = 'sending', ended_at = NULL WHERE id = :i",
            i=uuid.UUID(row["id"]),
        )
    )
    ago(row, 1000)
    early = verify(accountant, row)["state"]
    ago(row, 180 + 902)
    check(
        "Máy chủ chết không ghi được lúc kết thúc: tính 15 phút sau hạn 3 phút",
        (early, verify(accountant, row)["state"]) == ("unsure", "failed"),
        early,
    )
    ok(accountant.delete(f"/invoices/{row['id']}"), 204)
    row = draft(accountant)
    before, logins = len(fake.creates), fake.logins
    got = send(accountant, row, "hết hạn GENERAL")
    after = send(accountant, draft(accountant))
    check(
        "500 GENERAL: không tự gửi lại, lần gọi sau đăng nhập lại ngay",
        (got["state"], after["state"], fake.logins - logins, len(fake.creates) - before)
        == ("unsure", "issued", 1, 2),
        (got["error"], after["error"]),
    )
    ended(row, 902)
    verify(accountant, row)
    ok(accountant.delete(f"/invoices/{row['id']}"), 204)


def settling(who: dict) -> None:
    accountant, boss = who["accountant"], who["super_admin"]
    why = "Đã xem trang S-Invoice cùng Viettel"

    def press(row: dict, number: str | None, reason: str = why) -> httpx.Response:
        return boss.post(
            f"/invoices/{row['id']}/settle", json={"invoice_no": number, "reason": reason}
        )

    def unseen(plan: str, late: int = 902, **extra: object) -> tuple[dict, str]:
        row = draft(accountant, **extra)
        send(accountant, row, plan)
        fake.hidden.add(row["transaction_uuid"])
        ended(row, late)
        made = fake.issued.get(row["transaction_uuid"], [{"invoiceNo": ""}])
        return fetch(accountant, row), made[0]["invoiceNo"]

    def after(row: dict, answer: httpx.Response) -> tuple:
        now = fetch(accountant, row)
        return answer.status_code, now["state"], now["invoice_no"], now["settled_at"]

    taken = issue(accountant)
    refused("Bản nháp thì không có gì để chốt", press(draft(accountant), None))
    fake.lookup_plan = ["chuỗi"]
    refused("Hoá đơn S-Invoice đã trả số thì không chốt tay", press(taken, "C27TGA900"))
    fake.lookup_plan = []
    row, real = unseen("nhận chưa có số", 60)
    for number in ("C26TGA900", "900", "C27TGA", "C27TGA0", "C27TGA123456789", "C27TGA9x"):
        refused(f"Số '{number}' sai khuôn", press(row, number), 400)
    refused("Số của hoá đơn khác", press(row, taken["invoice_no"]))
    refused("Lý do quá ngắn", press(row, None, "ừ"), 422)
    refused("Chưa đủ 15 phút thì chưa chốt là không có", press(row, None))
    padded = f" c27tga {int(real.removeprefix('C27TGA')):08d} "
    done = ok(press(row, padded))
    check(
        "Boss chốt có số: thành đã xuất, ghi ai, lúc nào, vì sao",
        (
            done["state"],
            done["invoice_no"],
            done["issued_at"],
            done["accepted"],
            done["settled_reason"],
        )
        == ("issued", real, done["sent_at"], False, why)
        and bool(done["settled_by_name"] and done["settled_at"]),
        done,
    )
    row = draft(accountant)
    send(accountant, row, "500")
    run(
        sql(
            "UPDATE company_invoices SET status = 'sending', sent_at = now() WHERE id = :i",
            i=uuid.UUID(row["id"]),
        )
    )
    refused("Đang gửi thì chưa chốt", press(row, None))
    ago(row, 185)
    refused("Gửi xong chưa đủ 15 phút thì chưa chốt là không có", press(row, None))
    ended(row, 902)
    gone = ok(press(row, None))
    refused("Chốt là không có thì vẫn không sửa", put(accountant, row, lines=[line(1)]))
    fake.lookup_plan = ["chuỗi"]
    again = send(accountant, row)
    check(
        "Chốt là không có: gửi lại được dù S-Invoice trả lời tra cứu khó hiểu",
        (
            gone["state"],
            gone["settled_reason"],
            again["state"],
            again["settled_reason"],
            copies(row),
        )
        == ("failed", why, "issued", None, 1),
        (gone, again),
    )
    row, _ = unseen("500")
    ok(press(row, None))
    fake.lookup_plan = ["chuỗi"]
    ok(accountant.delete(f"/invoices/{row['id']}"), 204)
    row, real = unseen("chậm")
    ok(press(row, None))
    fake.hidden.clear()
    got = after(row, accountant.delete(f"/invoices/{row['id']}"))
    check(
        "Boss chốt nhầm là không có: lúc xoá hỏi lại thấy thật thì giữ, hết ghi là chốt tay",
        got == (409, "issued", real, None),
        got,
    )
    for typed, late in ((None, 902), ("C27TGA99999", 60)):
        row, real = unseen("chậm", late)
        fake.hidden.clear()
        got = after(row, press(row, typed))
        check(
            f"Chốt {typed or 'là không có'} mà S-Invoice trả lời số khác thì ghi số thật",
            got == (409, "issued", real, None),
            got,
        )
    row, real = unseen("nhận chưa có số")
    fake.lookup_plan = ["dòng chưa có số"]
    refused("S-Invoice đang giữ hoá đơn thì không chốt là không có", press(row, None))
    ok(press(row, real))
    retype(accountant, press, unseen)
    texts = "\n".join(
        r[0] for r in run(sql("SELECT payload::text FROM audit_logs WHERE path LIKE '%/settle'"))
    )
    check(
        "Nhật ký thao tác có lần chốt kèm lý do",
        why in texts or json.dumps(why)[1:-1] in texts,
        texts[:300],
    )


def retype(accountant: httpx.Client, press: Callable, unseen: Callable) -> None:
    def number() -> str | None:
        return shown(accountant, bill)["invoice_no"]

    bill = add_bill(accountant)
    row, real = unseen("chậm", bill_id=bill)
    typo = f"C27TGA{101 + sum(map(len, fake.issued.values()))}"
    got = [(ok(press(row, x))["invoice_no"], number()) for x in (typo, real, typo)]
    check(
        "Gõ nhầm số thì chốt lại được, khoản phải thu theo số mới",
        got == [(typo, typo), (real, real), (typo, typo)],
        got,
    )
    issue(accountant)
    owner, now = issue(accountant), fetch(accountant, row)
    check(
        "S-Invoice cấp đúng số đã gõ nhầm: tờ gõ nhầm về chưa rõ, khoản phải thu bỏ số đó",
        (owner["invoice_no"], owner["state"], now["state"], now["invoice_no"], now["settled_at"])
        == (typo, "issued", "unsure", None, None)
        and typo in now["error"]
        and number() is None,
        (owner["invoice_no"], typo, now),
    )
    refused(
        "Khoản phải thu của tờ đó vẫn không lập tờ thứ hai",
        accountant.post("/invoices", json={"lines": [line(100000)], "bill_id": bill}),
    )
    ok(press(row, real))
    fix = {"way": "adjust", "increase": False, "lines": [line(1000)], "reason": "Tính thừa"}
    child = ok(accountant.post(f"/invoices/{row['id']}/fix", json=fix), 201)
    refused("Đã có bản sửa thì phải có số", press(row, None))
    run(
        sql(
            "UPDATE company_invoices SET status = 'unsure', invoice_no = NULL WHERE id = :i",
            i=uuid.UUID(row["id"]),
        )
    )
    refused(
        "Hoá đơn gốc chưa rõ số thì chưa gửi bản sửa",
        accountant.post(f"/invoices/{child['id']}/send", json={"seen": child["version"]}),
    )
    check("Danh sách vẫn mở được", fetch(accountant, child)["text"] is None)
    got = verify(accountant, row)["state"]
    check("Đã có bản sửa thì tra không ra cũng không thành hỏng", got == "unsure", got)
    ok(accountant.delete(f"/invoices/{child['id']}"), 204)
    ok(press(row, real))
    ok(press(row, None))
    held = ok(accountant.get(f"/invoices?q={typo}"))["total"], number()
    refused(
        "Chốt là không có rồi thì khoản phải thu vẫn giữ chỗ cho tờ đó",
        accountant.post("/invoices", json={"lines": [line(100000)], "bill_id": bill}),
    )
    check("Chốt lại thành không có thì khoản phải thu bỏ số", held == (1, None), held)
    fake.hidden.clear()
    refused("Gỡ tờ đó thì hỏi lại S-Invoice", accountant.delete(f"/invoices/{row['id']}"))
    check("Và ghi lại số thật cho khoản phải thu", number() == real, number())


def tokens(accountant: httpx.Client, api: Api) -> None:
    row, before, logins = draft(accountant), len(fake.creates), fake.logins
    fake.tokens.clear()
    done = send(accountant, row)
    check(
        "Khoá hết hạn giữa chừng: đăng nhập lại rồi gửi đúng một lần nữa",
        (done["state"], copies(row), len(fake.creates) - before, fake.logins - logins)
        == ("issued", 1, 2, 1),
        done,
    )
    row, before = draft(accountant), len(fake.creates)
    fake.tokens.clear()
    fake.login_open = False
    out = send(accountant, row)
    fake.login_open = True
    check(
        "Không đăng nhập được: chưa gửi, lời báo không lộ mật khẩu",
        (out["state"], copies(row), len(fake.creates) - before) == ("failed", 0, 1)
        and PASSWORD not in out["error"],
        out["error"],
    )
    real, fake.tokens = fake.tokens, Blind()
    row, before = draft(accountant), len(fake.creates)
    out = send(accountant, row)
    fake.tokens = real
    check(
        "401 hai lần liền: dừng ở hai lần, chưa có hoá đơn",
        (out["state"], copies(row), len(fake.creates) - before) == ("failed", 0, 2),
        out["error"],
    )
    fake.life = "30"
    logins = fake.logins
    states_ = [issue(accountant)["state"] for _ in range(2)]
    fake.life = 3600
    check(
        "Khoá sắp hết hạn thì xin khoá mới trước khi gửi",
        states_ == ["issued"] * 2 and fake.logins == logins + 2,
        fake.logins - logins,
    )
    fake.tokens.clear()
    issue(accountant)
    api.stop()
    api.start(EINVOICE_URL="http://127.0.0.1:9")
    out = send(accountant, draft(accountant))
    check(
        "Không nối được: chưa gửi, còn sửa được",
        (out["state"], out["can_edit"], out["sent_at"]) == ("failed", True, None),
        out,
    )
    api.stop()
    api.start()


class Blind(set):
    def __contains__(self, _: object) -> bool:
        return False


def death(who: dict, api: Api) -> None:
    accountant = who["accountant"]
    for real in (True, False):
        row = draft(accountant)
        fake.held.clear()
        fake.gate.clear()
        fake.plan = ["giữ"]
        url = f"/invoices/{row['id']}"
        with ThreadPoolExecutor(1) as pool:
            going = pool.submit(accountant.post, f"{url}/send", json={"seen": row["version"]})
            fake.held.wait(10)
            if real:
                time.sleep(0.6)
                locks = run(
                    sql(
                        "SELECT id FROM company_invoices WHERE id = :i FOR UPDATE SKIP LOCKED",
                        i=uuid.UUID(row["id"]),
                    )
                )
                idle = run(
                    sql(
                        "SELECT query FROM pg_stat_activity WHERE datname = current_database() "
                        "AND pid <> pg_backend_pid() AND xact_start < now() - interval '0.4 s'"
                    )
                )
                check(
                    "Đang chờ S-Invoice thì không giữ khoá dòng, không giữ giao dịch nào",
                    len(locks) == 1 and not idle,
                    idle,
                )
            api.stop(signal.SIGKILL)
            died = going.exception(timeout=15)
        fake.gate.set()
        api.start()
        if not real:
            fake.issued.pop(row["transaction_uuid"])
        check("Máy chủ chết giữa chừng", isinstance(died, httpx.TransportError), died)
        now = fetch(accountant, row)
        codes = [
            accountant.post(f"{url}/{what}", json={"seen": row["version"]}).status_code
            for what in ("send", "check")
        ]
        check(
            "Khởi động lại: vẫn ghi đang gửi, chưa cho gửi lại hay kiểm tra sớm",
            (now["state"], codes) == ("sending", [409, 409]),
            (now["state"], codes),
        )
        ago(row, 185 if real else 180 + 902)
        board = {
            r: {x["code"]: x for x in ok(c.get("/today"))}.get("invoices") for r, c in who.items()
        }
        now = fetch(accountant, row)
        listed = ok(accountant.get("/invoices?state=unsure"))
        want = {
            "code": "invoices",
            "label": "Hoá đơn chưa rõ đã xuất hay chưa",
            "count": 1,
            "to": "/invoices?xem=unsure",
        }
        check(
            "Quá 3 phút thành chưa rõ, hiện ở Việc hôm nay của người giữ sổ",
            (now["state"], now["status"], listed["total"], listed["counts"]["unsure"])
            == ("unsure", "sending", 1, 1)
            and board == {r: want if r in ("super_admin", "accountant") else None for r in ROLES},
            board,
        )
        code = accountant.post(f"{url}/send", json={"seen": row["version"]}).status_code
        before = len(fake.creates)
        got = verify(accountant, row)
        check(
            f"Kiểm tra sau khi máy chủ sống lại, hoá đơn {'có' if real else 'không có'} thật",
            (code, got["state"], len(fake.creates))
            == (409, "issued" if real else "failed", before),
            got,
        )
        if not real:
            again = send(accountant, row)
            check("Rồi gửi lại được", again["state"] == "issued" and copies(row) == 1, again)
    left = {x["code"] for x in ok(accountant.get("/today"))}
    check("Rõ hết thì mục này biến mất", "invoices" not in left)


def correcting(accountant: httpx.Client) -> None:
    person = {"buyer_name": "Anh Bình", "buyer_email": "binh@goan.test"}
    first = issue(accountant, line(300000, name="Phí tháng"), line(50000), **person)
    url = f"/invoices/{first['id']}/fix"
    down = {"way": "adjust", "increase": False, "reason": "Tính dư hai lượt"}
    for name, body in (
        ("thiếu phần chênh lệch", {**down, "lines": None}),
        ("không nói tăng hay giảm", {**down, "increase": None, "lines": [line(1)]}),
        ("có tên văn bản mà thiếu ngày", {**down, "lines": [line(1)], "agreement_name": "BB 1"}),
    ):
        refused(f"Điều chỉnh {name}", accountant.post(url, json=body), 422)
    refused("Giảm quá số gốc", accountant.post(url, json={**down, "lines": [line(350001)]}))

    def press(_: int) -> int:
        return accountant.post(url, json={**down, "lines": [line(50000, "2")]}).status_code

    with ThreadPoolExecutor(4) as pool:
        codes = sorted(pool.map(press, range(4)))
    check("Bốn lần bấm sửa cùng lúc chỉ ra một bản", codes == [201, 409, 409, 409], codes)
    made = fetch(accountant, first)
    fixed = next(x for x in every(accountant)["items"] if x["id"] == made["corrections"][0]["id"])
    day = datetime.fromisoformat(first["issued_at"]).astimezone(timezone(timedelta(hours=7)))
    number = first["invoice_no"].removeprefix("C27TGA")
    text = (
        f"Điều chỉnh cho hóa đơn Mẫu số 2 ký hiệu C27TGA số {number} "
        f"ngày {day:%d} tháng {day:%m} năm {day:%Y}. Lý do: "
    )
    check(
        "Bản điều chỉnh nháp: câu chữ, số gốc, người mua, hoá đơn gốc chưa đổi trạng thái",
        (fixed["text"], fixed["original_no"], fixed["buyer_name"], fixed["total"], made["state"])
        == (text + down["reason"], first["invoice_no"], "Anh Bình", "100000", "issued"),
        fixed,
    )
    refused(
        "Sửa bản điều chỉnh cũng không giảm quá số gốc",
        put(accountant, fixed, **person, lines=[line(350001)]),
    )
    refused(
        "Điều chỉnh không đổi được người mua",
        put(accountant, fixed, buyer_name="Người khác", lines=[line(1)]),
    )
    edited = ok(put(accountant, fixed, **person, note="ă" * 300, lines=[line(50000, "3")]))
    done = send(accountant, edited)
    body = fake.creates[-1]
    general, item = body["generalInvoiceInfo"], body["itemInfo"][0]
    check(
        "Điều chỉnh giảm gửi đi: loại 5, trỏ đúng hoá đơn gốc, đơn giá âm, tổng dương",
        (general["adjustmentType"], general["originalInvoiceId"], general["invoiceNote"])
        == ("5", first["invoice_no"], text + "ă" * 300)
        and done["text"] == general["invoiceNote"]
        and general["adjustedNote"] == "ă" * 255
        and general["originalInvoiceIssueDate"]
        == int(datetime.fromisoformat(first["issued_at"]).timestamp()) * 1000
        and general["additionalReferenceDesc"] == "ă" * 225
        and (item["unitPrice"], item["itemTotalAmountWithTax"], item["isIncreaseItem"])
        == (-50000, 150000, False),
        body,
    )
    now = fetch(accountant, first)
    check(
        "Hoá đơn gốc thành đã điều chỉnh, kèm danh sách bản sửa",
        now["state"] == "adjusted"
        and [(x["kind"], x["invoice_no"], x["state"]) for x in now["corrections"]]
        == [("adjust", done["invoice_no"], "issued")],
        now,
    )
    refused(
        "Đã điều chỉnh thì không chuyển sang thay thế",
        accountant.post(url, json={"way": "replace", "reason": "Đổi cách sửa"}),
    )
    refused(
        "Lần sau chỉ giảm được phần còn lại",
        accountant.post(url, json={**down, "lines": [line(200001)]}),
    )
    up = ok(accountant.post(url, json={**down, "increase": True, "lines": [line(1000)]}), 201)
    refused("Một lúc một bản sửa", accountant.post(url, json={**down, "lines": [line(1)]}))
    up = send(accountant, up)
    item = fake.creates[-1]["itemInfo"][0]
    check("Điều chỉnh tăng", (item["unitPrice"], item["isIncreaseItem"]) == (1000, True), item)
    rest = ok(accountant.post(url, json={**down, "lines": [line(201000)]}), 201)
    ok(accountant.delete(f"/invoices/{rest['id']}"), 204)
    rest = send(accountant, ok(accountant.post(url, json={**down, "lines": [line(201000)]}), 201))
    check("Giảm hết phần còn lại sau khi đã tăng", rest["state"] == "issued", rest["error"])
    refused("Hết để giảm", accountant.post(url, json={**down, "lines": [line(1)]}))
    refused(
        "Hoá đơn điều chỉnh không sửa trực tiếp",
        accountant.post(f"/invoices/{up['id']}/fix", json={**down, "lines": [line(1)]}),
    )
    replacing(accountant)


def replacing(accountant: httpx.Client) -> None:
    firm = {
        "buyer_company": "Công ty Nhà hàng Biển",
        "buyer_tax_code": "0401999888-001",
        "buyer_address": "2 Trần Phú, Đà Nẵng",
        "buyer_phone": "+84 (905) 123-456",
    }
    first = issue(accountant, line(400000, name="Quảng cáo"), **firm)
    sent = fake.creates[-1]["buyerInfo"]
    check(
        "Người mua là công ty: tên pháp lý, mã số thuế, địa chỉ",
        (sent["buyerName"], sent["buyerLegalName"], sent["buyerTaxCode"], sent["buyerAddressLine"])
        == ("", firm["buyer_company"], firm["buyer_tax_code"], firm["buyer_address"])
        and (sent["buyerPhoneNumber"], sent["buyerNotGetInvoice"]) == ("84905123456", 0),
        sent,
    )
    url = f"/invoices/{first['id']}/fix"
    body = {"way": "replace", "reason": "Ghi sai dịch vụ"}
    refused("Công ty mà không có văn bản thoả thuận", accountant.post(url, json=body))
    late = str(ledger.today() + timedelta(days=1))
    paper = {"agreement_name": "Biên bản 01/BB", "agreement_on": str(ledger.today())}
    refused(
        "Văn bản ghi ngày mai",
        accountant.post(url, json=body | paper | {"agreement_on": late}),
        422,
    )
    fixed = ok(accountant.post(url, json=body | paper), 201)
    check(
        "Thay thế chép nguyên người mua và dòng hàng",
        (fixed["total"], fixed["buyer_tax_code"], fixed["lines"], fixed["increase"])
        == ("400000", firm["buyer_tax_code"], first["lines"], None)
        and fixed["text"].startswith("Thay thế cho hóa đơn Mẫu số 2 ký hiệu C27TGA số "),
        fixed,
    )
    fixed = ok(
        put(accountant, fixed, **firm | {"buyer_address": "5 Trần Phú"}, lines=[line(380000)])
    )
    done = send(accountant, fixed)
    general = fake.creates[-1]["generalInvoiceInfo"]
    midnight = datetime.combine(ledger.today(), datetime.min.time(), timezone(timedelta(hours=7)))
    check(
        "Thay thế gửi đi: loại 3, tên và ngày văn bản thoả thuận",
        (general["adjustmentType"], general["additionalReferenceDesc"], sent_total(done))
        == ("3", "Biên bản 01/BB", 380000)
        and general["invoiceNote"].endswith(
            f". Theo Biên bản 01/BB ngày {ledger.today():%d/%m/%Y}. Lý do: Ghi sai dịch vụ"
        )
        and general["additionalReferenceDate"] == int(midnight.timestamp()) * 1000,
        general,
    )
    check("Hoá đơn gốc thành đã thay thế", fetch(accountant, first)["state"] == "replaced")
    refused("Đã bị thay thế thì không sửa nữa", accountant.post(url, json=body | paper))
    url = f"/invoices/{done['id']}/fix"
    adjust = {"way": "adjust", "increase": True, "lines": [line(1)], "reason": "Thử cách khác"}
    refused("Bản thay thế sai thì phải thay thế tiếp", accountant.post(url, json=adjust | paper))
    again = send(accountant, ok(accountant.post(url, json=body | paper), 201))
    now = fetch(accountant, done)
    check(
        "Thay thế tiếp trên bản thay thế",
        (now["state"], again["original_no"]) == ("replaced", done["invoice_no"]),
        now,
    )
    solo = issue(accountant, buyer_name="Chị Hoa")
    fixed = ok(accountant.post(f"/invoices/{solo['id']}/fix", json=body), 201)
    refused(
        "Thêm mã số thuế vào bản thay thế thì cũng cần văn bản thoả thuận",
        put(accountant, fixed, **firm, lines=[line(100000)]),
    )
    ok(accountant.delete(f"/invoices/{fixed['id']}"), 204)


async def commission_trips(months: dict[str, list[tuple]]) -> dict[str, uuid.UUID]:
    async with SessionFactory() as db:
        rider = User(phone="+84901000001", full_name="Khách", role=UserRole.RIDER)
        names = {name for rows in months.values() for name, *_ in rows}
        drivers = {
            name: User(phone=f"+8491{n:07d}", full_name=f"Tài xế {name}", role=UserRole.DRIVER)
            for n, name in enumerate(sorted(names))
        }
        db.add_all([rider, *drivers.values()])
        await db.flush()
        for rows in months.values():
            for name, moment, kept, status in rows:
                db.add(
                    Trip(
                        rider_id=rider.id,
                        driver_id=drivers[name].id,
                        pickup_lat=16.06,
                        pickup_lng=108.22,
                        pickup_address="A",
                        dropoff_address="B",
                        dropoff_lat=16.07,
                        dropoff_lng=108.23,
                        status=status,
                        completed_at=moment,
                        final_fare=Decimal(kept * 5),
                        platform_commission=Decimal(kept),
                    )
                )
        await db.commit()
        return {name: d.id for name, d in drivers.items()}


async def erase(user_id: uuid.UUID) -> None:
    async with SessionFactory() as db:
        await erasure.erase(db, await db.get_one(User, user_id))


def month_before(day: date) -> date:
    return (day.replace(day=1) - timedelta(days=1)).replace(day=1)


def raw_commission(period: str) -> dict[uuid.UUID, tuple[int, int]]:
    rows = run(
        sql(
            "SELECT driver_id, sum(platform_commission), count(*) FROM trips "
            "WHERE status::text IN ('completed', 'rated') AND "
            "to_char(completed_at AT TIME ZONE 'Asia/Ho_Chi_Minh', 'YYYY-MM') = :p "
            "GROUP BY driver_id HAVING sum(platform_commission) > 0",
            p=period,
        )
    )
    return {i: (int(total), n) for i, total, n in rows}


def drafts_of(accountant: httpx.Client, period: str) -> dict[uuid.UUID, dict]:
    items = every(accountant)["items"]
    mine = [x for x in items if (x["source_key"] or "").startswith(f"commission:{period}:")]
    assert len(mine) == len({x["buyer_user_id"] for x in mine})
    return {uuid.UUID(x["buyer_user_id"]): x for x in mine}


def commissions(accountant: httpx.Client, last: date, older: date) -> dict[str, uuid.UUID]:
    start, end = ledger.month_instants(f"{last:%Y-%m}")
    done, rated = TripStatus.COMPLETED, TripStatus.RATED
    second = timedelta(seconds=1)
    old = ledger.day_start(older) + timedelta(days=9)
    drivers = run(
        commission_trips(
            {
                "last": [
                    ("A", start, 60000, done),
                    ("A", end - second, 40123, rated),
                    ("A", start + timedelta(days=9), 1, done),
                    ("A", end, 70000, done),
                    ("A", start - second, 80000, done),
                    ("B", start + timedelta(days=3), 0, done),
                    ("B", start + timedelta(days=3), 50000, TripStatus.CANCELLED_BY_RIDER),
                    ("C", start + timedelta(days=4), 25000, done),
                    ("G", start + timedelta(days=5), 30000, done),
                ],
                "older": [("D", old, 500, done), ("D2", old, 110000, done), ("D2", old, 7, rated)],
            }
        )
    )
    url, period = "/invoices/from-commission", f"{last:%Y-%m}"
    refused("Tháng chưa hết", accountant.post(url, json={"period": f"{ledger.today():%Y-%m}"}))
    refused("Năm ghi doanh thu theo cả cước", accountant.post(url, json={"period": "2024-05"}))
    refused("Tháng viết sai", accountant.post(url, json={"period": "2024-13"}), 422)
    with ThreadPoolExecutor(3) as pool:
        codes = list(pool.map(lambda _: accountant.post(url, json={"period": period}), range(3)))
    made = sorted((ok(x)["made"], x.json()["skipped"]) for x in codes)
    check("Bấm ba lần cùng lúc chỉ tạo một lượt", made == [(0, 4), (0, 4), (3, 1)], made)
    rows, raw = drafts_of(accountant, period), raw_commission(period)
    got = {i: int(x["total"]) for i, x in rows.items()}
    check(
        "Mỗi tài xế một bản, tổng khớp SQL thô, đúng ranh giới tháng giờ Việt Nam",
        got == {i: total for i, (total, _) in raw.items()} and got[drivers["A"]] == 100124,
        (got, raw),
    )
    a = rows[drivers["A"]]
    check(
        "Dòng phí ghi đúng tháng và số chuyến",
        a["lines"][0]["name"] == f"Phí sử dụng nền tảng GoAn tháng {last:%m}/{last:%Y}, 3 chuyến"
        and (a["buyer_name"], a["vat_amount"], a["paid"]) == ("Tài xế A", "0", True),
        a["lines"],
    )
    done_ = send(accountant, a)
    check("Hoá đơn phí gửi được", (done_["state"], sent_total(a)) == ("issued", 100124), done_)
    return drivers


def erasing(accountant: httpx.Client, drivers: dict[str, uuid.UUID], last: date) -> None:
    rows = {
        "draft": draft(accountant, buyer_name="Tài G"),
        "failed": send(accountant, draft(accountant, buyer_name="Tài G"), "refuse"),
        "unsure": send(accountant, draft(accountant, buyer_name="Tài G"), "chậm"),
        "lost": send(accountant, draft(accountant, buyer_name="Tài G"), "500"),
        "issued": issue(accountant, buyer_name="Tài G"),
    }
    ended(rows["lost"], 902)
    verify(accountant, rows["lost"])
    other = draft(accountant, buyer_name="Khách khác", buyer_email="khac@goan.test")
    for row in rows.values():
        run(
            sql(
                "UPDATE company_invoices SET buyer_user_id = :u, buyer_email = 'g@goan.test', "
                "buyer_phone = '0905000111' WHERE id = :i",
                u=drivers["G"],
                i=uuid.UUID(row["id"]),
            )
        )
    run(erase(drivers["G"]))
    left = {x["id"]: x for x in every(accountant)["items"]}
    kept = {k: left[x["id"]] for k, x in rows.items() if x["id"] in left}
    check(
        "Xoá tài khoản: bản chưa xuất bị xoá, bản đã xuất và chưa rõ giữ lại nhưng bỏ email, số máy",
        set(kept) == {"unsure", "lost", "issued"}
        and all(
            (x["buyer_email"], x["buyer_phone"], x["buyer_name"]) == (None, None, "Tài G")
            for x in kept.values()
        )
        and left[other["id"]]["buyer_email"] == "khac@goan.test",
        kept,
    )
    verify(accountant, rows["unsure"])
    ok(accountant.delete(f"/invoices/{rows['lost']['id']}"), 204)
    period = f"{last:%Y-%m}"
    again = ok(accountant.post("/invoices/from-commission", json={"period": period}))
    row = drafts_of(accountant, period)[drivers["G"]]
    check(
        "Lập lại sau khi xoá tài khoản: không ghi tên người đã xoá",
        (again["made"], row["buyer_name"], row["total"]) == (1, None, "30000"),
        row,
    )


def papers(accountant: httpx.Client, done: dict) -> None:
    url = f"/invoices/{done['id']}/pdf"
    fake.pdf_plan = ["trống"]
    refused("PDF chưa kịp tạo thì báo thử lại", accountant.get(url), 503)
    got = accountant.get(url)
    check(
        "Rồi tải được PDF",
        got.status_code == 200
        and got.content == b"%PDF-1.7 " + done["invoice_no"].encode()
        and got.headers["content-type"] == "application/pdf"
        and got.headers["cache-control"] == "private, no-store",
        got.headers,
    )
    refused("Bản nháp chưa có PDF", accountant.get(f"/invoices/{draft(accountant)['id']}/pdf"))
    refused("PDF của mã lạ", accountant.get(f"/invoices/{uuid.uuid4()}/pdf"), 404)


def listing(accountant: httpx.Client, done: dict) -> None:
    whole = every(accountant)
    items, counts = whole["items"], whole["counts"]
    real = {s: states(items).count(s) for s in counts}
    check(
        "Số đếm từng trạng thái khớp danh sách",
        counts == real
        and whole["total"] == len(items) > 50
        and min(real["failed"], real["draft"]) > 0,
        (counts, real),
    )
    groups = {"draft": {"draft", "failed"}, "issued": {"issued", "adjusted", "replaced"}}
    fine = True
    for state in counts:
        part = every(accountant, f"&state={state}")
        want = [x["id"] for x in items if x["state"] in groups.get(state, {state})]
        fine = fine and [x["id"] for x in part["items"]] == want and part["total"] == len(want)
        fine = fine and part["counts"] == counts
    check("Lọc: nháp gồm bản bị từ chối, đã xuất gồm mọi bản có thật", fine)
    legal = {x["id"] for x in every(accountant, "&state=issued")["items"]}
    check(
        "Mọi hoá đơn có số, kể cả bản sửa, đều nằm trong bộ lọc đã xuất",
        legal == {x["id"] for x in items if x["invoice_no"]}
        and any(x["kind"] == "adjust" for x in items if x["id"] in legal),
        len(legal),
    )
    today = ledger.today()
    here = ok(accountant.get(f"/invoices?period={today:%Y-%m}"))["total"]
    away = ok(accountant.get("/invoices?period=2025-03"))["total"]
    local = timezone(timedelta(hours=7))
    mine = [
        x
        for x in items
        if f"{datetime.fromisoformat(x['issued_at'] or x['created_at']).astimezone(local):%Y-%m}"
        == f"{today:%Y-%m}"
    ]
    check("Lọc theo tháng", (here, away) == (len(mine), 0), (here, away, len(mine), len(items)))
    draft(accountant, line(1350000), buyer_name="Đặng Thị Ước")
    draft(accountant, line(13500001), buyer_name="Nguye\u0302\u0303n Văn Ổn")
    asked = {
        done["invoice_no"].lower(): 1,
        "nhà hàng biển": 3,
        "NHA HANG BIEN": 3,
        "0401999888": 3,
        "%": 0,
        "_": 0,
        "dang thi uoc": 1,
        "ĐẶNG THỊ ƯỚC": 1,
        "nguyen van on": 1,
        "nguyễn văn ổn": 1,
        "1350000": 1,
        "1.350.000": 1,
        "1.350.000đ": 1,
        "1,350,000": 1,
        "2.350.000": 0,
        "1.350.00": 0,
    }
    found = {q: ok(accountant.get("/invoices", params={"q": q}))["total"] for q in asked}
    check(
        "Tìm theo số, tên, mã số thuế không cần dấu, đúng tổng tiền; ký tự % không ăn hết",
        found == asked,
        {q: n for q, n in found.items() if n != asked[q]},
    )
    refused("Tìm bằng ký tự NUL", accountant.get("/invoices", params={"q": "a\x00"}), 422)
    refused("Một trang quá 100", accountant.get("/invoices?limit=101"), 422)
    ids = [x["id"] for x in every(accountant)["items"]]
    pages: list[str] = []
    for start in range(0, len(ids), 50):
        got = ok(accountant.get(f"/invoices?limit=50&offset={start}"))
        pages += [x["id"] for x in got["items"]]
    check("Chia trang 50: đủ, không lặp, đúng thứ tự", pages == ids == list(dict.fromkeys(ids)))


def permissions(who: dict, done: dict) -> None:
    some = uuid.uuid4()
    calls = [
        ("GET", "/invoices/status"),
        ("GET", "/invoices"),
        ("GET", f"/invoices/{some}/pdf"),
        ("POST", "/invoices"),
        ("POST", "/invoices/from-commission"),
        ("PUT", f"/invoices/{some}"),
        ("DELETE", f"/invoices/{some}"),
        ("POST", f"/invoices/{some}/fix"),
        ("POST", f"/invoices/{done['id']}/send"),
        ("POST", f"/invoices/{done['id']}/check"),
        ("POST", f"/invoices/{done['id']}/settle"),
    ]
    for method, url in calls:
        codes = {r: c.request(method, url, json={}).status_code for r, c in who.items()}
        got = {r for r, code in codes.items() if code != 403}
        name = url.replace(str(some), "{id}").replace(done["id"], "{id}")
        want = {"super_admin"} if name.endswith("/settle") else {"super_admin", "accountant"}
        check(f"{method} {name} chỉ {' và '.join(sorted(want))}", got == want, codes)


def deduction(accountant: httpx.Client, drivers: dict[str, uuid.UUID], older: date) -> None:
    refused(
        "Đổi sang khấu trừ thì dòng nào cũng phải có thuế suất",
        accountant.post("/invoices", json={"lines": [line(1000, rate=10), line(1000)]}),
        400,
    )
    first = issue(
        accountant,
        line(1005, rate=10),
        line(12345, rate=8),
        line(1005, rate=10),
        line(333, rate=5),
        line(1000, rate=0),
        line(1005, rate=10),
    )
    body = fake.creates[-1]
    parts = {
        x["taxPercentage"]: (x["taxableAmount"], x["taxAmount"]) for x in body["taxBreakdowns"]
    }
    check(
        "Khấu trừ: thuế tính trên tổng từng thuế suất, dòng cộng lại vừa khít",
        (first["amount"], first["vat_amount"], first["total"]) == ("16693", "1307", "18000")
        and parts == {10: (3015, 302), 8: (12345, 988), 5: (333, 17), 0: (1000, 0)}
        and [x["taxAmount"] for x in body["itemInfo"]] == [100, 988, 101, 17, 0, 101]
        and body["generalInvoiceInfo"]["invoiceType"] == "1",
        (first, parts),
    )
    url = f"/invoices/{first['id']}/fix"
    down = {"way": "adjust", "increase": False, "reason": "Giảm giá sau khi xuất"}
    refused(
        "Không giảm quá phần của từng thuế suất",
        accountant.post(url, json={**down, "lines": [line(334, rate=5)]}),
    )
    fixed = send(
        accountant, ok(accountant.post(url, json={**down, "lines": [line(2010, rate=10)]}), 201)
    )
    check("Giảm có thuế", (fixed["amount"], fixed["vat_amount"]) == ("2010", "201"), fixed)
    whole = ok(
        accountant.post(
            url,
            json={
                "way": "adjust",
                "increase": False,
                "reason": "Huỷ hết",
                "lines": [
                    line(1005, rate=10),
                    line(12345, rate=8),
                    line(333, rate=5),
                    line(1000, rate=0),
                ],
            },
        ),
        201,
    )
    check("Giảm hết thì đúng bằng phần còn lại", whole["total"] == "15789", whole["total"])
    crumbs(accountant)

    period = f"{older:%Y-%m}"
    ok(accountant.post("/invoices/from-commission", json={"period": period}))
    rows, raw = drafts_of(accountant, period), raw_commission(period)
    got = {i: int(x["total"]) for i, x in rows.items()}
    check(
        "Hoa hồng đã gồm thuế: tổng vẫn bằng SQL thô",
        got == {i: total for i, (total, _) in raw.items()},
        (got, raw),
    )
    d = rows[drivers["D"]]
    check(
        "Hoa hồng 500đ tách 455 và 45",
        (d["amount"], d["vat_amount"], d["total"]) == ("455", "45", "500"),
        d,
    )
    same = {"lines": d["lines"], "buyer_name": d["buyer_name"], "buyer_address": "3 Lê Lợi"}
    d = ok(put(accountant, d, **same))
    check("Chỉ sửa địa chỉ thì tiền không đổi", d["total"] == "500", d["total"])
    d = send(accountant, d)
    check("Gửi đi đúng 500đ", sent_total(d) == 500, sent_total(d))
    back = {**down, "lines": d["lines"]}
    gone = send(accountant, ok(accountant.post(f"/invoices/{d['id']}/fix", json=back), 201))
    check(
        "Giảm hết hoá đơn 500đ về đúng 0",
        (gone["total"], sent_total(gone)) == ("500", 500),
        gone["total"],
    )


def crumbs(accountant: httpx.Client) -> None:
    def cut(url: str, *lines: dict, increase: bool = False) -> dict:
        body = {"way": "adjust", "increase": increase, "reason": "Giảm dần", "lines": list(lines)}
        return send(accountant, ok(accountant.post(url, json=body), 201))

    first = issue(accountant, line(3015, rate=10), line(1006, rate=5))
    url = f"/invoices/{first['id']}/fix"
    steps = [cut(url, line(335, rate=10)) for _ in range(8)]
    steps.append(cut(url, line(15, rate=10), increase=True))
    steps.append(cut(url, line(350, rate=10), line(1006, rate=5)))
    sign = [1 if x["increase"] else -1 for x in steps]
    left = {
        k: int(first[k]) + sum(n * int(x[k]) for n, x in zip(sign, steps, strict=True))
        for k in ("amount", "vat_amount", "total")
    }
    check(
        "Giảm chín lần cho hết: thuế về đúng 0, không lần nào lệch quá 1đ",
        set(left.values()) == {0} and states(steps) == ["issued"] * 10,
        (left, [x["vat_amount"] for x in steps]),
    )


def switched(accountant: httpx.Client, old: dict[str, dict]) -> None:
    for name, row in old.items():
        for way in ("adjust", "replace"):
            body = {"way": way, "reason": "Sửa hoá đơn năm cũ", "increase": False}
            got = accountant.post(
                f"/invoices/{row['id']}/fix", json=body | {"lines": [line(1000, rate=10)]}
            )
            check(
                f"Đổi cách tính thuế rồi {way} hoá đơn mẫu 2 {name}: từ chối bằng câu rõ ràng",
                got.status_code == 409 and "Hoá đơn gốc là mẫu số 2" in got.text,
                got.text,
            )


def quiet(api: Api, password: str) -> None:
    logs = api.text()
    audited = "\n".join(
        r[0]
        for r in run(sql("SELECT coalesce(payload::text, '') || path || action FROM audit_logs"))
    )
    stored = "\n".join(
        r[0] for r in run(sql("SELECT row_to_json(i)::text FROM company_invoices i"))
    )
    places = {
        "nhật ký máy chủ": logs,
        "câu trả lời": "\n".join(said),
        "nhật ký thao tác": audited,
        "bảng hoá đơn": stored,
    }
    leaked = [
        name
        for name, text in places.items()
        if password in text or json.dumps(password)[1:-1] in text or "tok-" in text
    ]
    check("Mật khẩu và khoá S-Invoice không lọt ra đâu", not leaked, leaked)
    check(
        "Nhật ký có thật và không ghi địa chỉ gọi S-Invoice",
        "company_invoice_settled" in logs
        and "transactionUuid" not in logs
        and "/auth/login" not in logs,
    )
    private = ("0401999888", "905) 123", "khac@goan.test", "2 Trần Phú")
    check(
        "Nhật ký thao tác che mã số thuế, địa chỉ, email, số máy của người mua",
        "buyer_tax_code" in audited and not [x for x in private if x in audited],
        [x for x in private if x in audited],
    )
    errors = [x for x in logs.splitlines() if " 500 " in x or "Traceback" in x]
    check("Máy chủ không lỗi lần nào", not errors, errors[:5])


def main() -> int:
    port = int(os.environ["GOAN_BASE_URL"].rsplit(":", 1)[1])
    provider = ThreadingHTTPServer(
        ("127.0.0.1", int(settings.EINVOICE_URL.rsplit(":", 1)[1])), Provider
    )
    threading.Thread(target=provider.serve_forever, daemon=True).start()
    api = Api(port)
    api.start()
    try:
        who, _ = run(setup())
        for client in who.values():
            listen(client)
        accountant = who["accountant"]
        last = month_before(ledger.today())
        older = month_before(last)
        years = {ledger.today().year, last.year, older.year}
        tax(accountant, 2024, "percent", "fare")
        ready(accountant, years)
        drafting(accountant)
        done = sending(who)
        bills(accountant)
        outcomes(accountant, api)
        death(who, api)
        correcting(accountant)
        drivers = commissions(accountant, last, older)
        erasing(accountant, drivers, last)
        papers(accountant, done)
        listing(accountant, done)
        settling(who)
        old = {"còn nguyên": issue(accountant), "đã điều chỉnh": issue(accountant)}
        down = {"way": "adjust", "increase": False, "reason": "Giảm bớt", "lines": [line(1000)]}
        url = f"/invoices/{old['đã điều chỉnh']['id']}/fix"
        send(accountant, ok(accountant.post(url, json=down), 201))
        permissions(who, done)
        api.stop()
        for year in years:
            tax_offline(year)
        api.start(EINVOICE_TEMPLATE="1/001", EINVOICE_SERIES="C27TGB")
        deduction(accountant, drivers, older)
        switched(accountant, old)
        check("S-Invoice giả không thấy yêu cầu nào sai khuôn", fake.wrong == [], fake.wrong[:3])
        twice = {k: len(v) for k, v in fake.issued.items() if len(v) > 1}
        check("Không mã giao dịch nào có hai hoá đơn", not twice, twice)
        rows = run(
            sql(
                "SELECT transaction_uuid::text, invoice_no, total FROM company_invoices "
                "WHERE status = 'issued'"
            )
        )
        ours = {k: n for k, n, _ in rows}
        theirs = {k: v[0]["invoiceNo"] for k, v in fake.issued.items()}
        check("Hoá đơn hai bên khớp nhau từng số", ours == theirs, len(set(ours) ^ set(theirs)))
        quiet(api, PASSWORD)
    finally:
        api.stop()
        provider.shutdown()
        if all(results):
            for log in api.logs:
                log.unlink()
        else:
            print("Nhật ký máy chủ:", *api.logs)
    print(f"  TỔNG: {sum(results)}/{len(results)}")
    return 0 if all(results) else 1


def tax_offline(year: int) -> None:
    run(sql("UPDATE company_tax_years SET vat_method = 'deduction' WHERE year = :y", y=year))


def free(port: str) -> int:
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        probe.bind(("127.0.0.1", int(os.environ.get(port, "0"))))
        return probe.getsockname()[1]


def outer() -> int:
    url = make_url(settings.DATABASE_URL)
    if settings.ENV != "dev" or url.get_backend_name() != "postgresql":
        print("Bài này tự dựng một cơ sở dữ liệu riêng, cần ENV=dev và DATABASE_URL là Postgres")
        return 2
    name = f"{url.database}_invoices_{secrets.token_hex(4)}"
    env = os.environ | {
        "DATABASE_URL": url.set(database=name).render_as_string(hide_password=False),
        "GOAN_BASE_URL": f"http://127.0.0.1:{free('INVOICES_PORT')}",
        "INVOICES_INNER": name,
        "EINVOICE_PROVIDER": "sinvoice",
        "EINVOICE_URL": f"http://127.0.0.1:{free('INVOICES_FAKE_PORT')}",
        "EINVOICE_USERNAME": "0401234567-1",
        "EINVOICE_PASSWORD": PASSWORD,
        "EINVOICE_TEMPLATE": "2/001",
        "EINVOICE_SERIES": "C27TGA",
        "EINVOICE_READ_TIMEOUT": str(READ_TIMEOUT),
        "COMPANY_NAME": SELLER["sellerLegalName"],
        "COMPANY_TAX_CODE": TAX_CODE,
        "COMPANY_ADDRESS": SELLER["sellerAddressLine"],
        "COMPANY_HOTLINE": "0236 123.456",
        "COMPANY_EMAIL": "",
    }
    asyncio.run(admin(f"CREATE DATABASE {name}"))
    try:
        subprocess.run([sys.executable, "-m", "scripts.init_db"], env=env, check=True)
        return subprocess.run([sys.executable, "-m", "scripts.invoice_e2e"], env=env).returncode
    finally:
        asyncio.run(admin(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)"))


if __name__ == "__main__":
    sys.exit(main() if os.environ.get("INVOICES_INNER") else outer())
