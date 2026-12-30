import asyncio
import io
import os
import runpy
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import httpx
from openpyxl import Workbook, load_workbook
from sqlalchemy import make_url, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

from app import models_registry  # noqa: F401
from app.config import settings
from app.core.constants import (
    DriverApprovalStatus,
    PartnerType,
    PaymentMethod,
    TripStatus,
    UserRole,
)
from app.core.constants import UserStatus as Life
from app.database import SessionFactory, engine
from app.domains.company import books, ledger, statements
from app.domains.escrow import service as escrow
from app.domains.iam import service as iam
from app.domains.loyalty.models import RiderOrder
from app.domains.partners import service as partners
from app.domains.partners.models import Partner, PartnerCommission
from app.domains.payments import driver_bank
from app.domains.payments import service as payments
from app.domains.trips.models import Trip
from app.domains.users.models import DriverProfile, User
from scripts import company_audit
from scripts.company_audit import check, results

BANK_KEY = "sao-ke-gia"
YEARS = (2022, 2023, 2024, 2025)
COMMISSION_DAYS = ("01-01", "01-12", "02-28")

TAX = {
    2022: ("percent", "percent", "5", "2", "10", "15", "commission"),
    2023: ("percent", "income", "5", "2", "10", "15", "commission"),
    2024: ("deduction", "percent", "5", "2", "10", "15", "fare"),
    2025: ("deduction", "income", "5", "2", "10", "20", "commission"),
}
B02 = {
    2022: ("21436000", "7290000", "14146000", "449600", "13696400"),
    2023: ("21436000", "7290000", "14146000", "2121900", "12024100"),
    2024: ("21261817", "7810000", "13451817", "423636", "13028181"),
    2025: ("20516363", "6990000", "13526363", "2705273", "10821090"),
}
B01 = {
    2022: {
        "110": "59471000",
        "120": "12376000",
        "200": "71847000",
        "310": "6667000",
        "320": "1483600",
        "300": "8150600",
        "410": "50000000",
        "420": "13696400",
        "400": "63696400",
        "500": "71847000",
    },
    2023: {
        "110": "118942000",
        "120": "24752000",
        "200": "143694000",
        "310": "13334000",
        "320": "4639500",
        "410": "100000000",
        "420": "25720500",
        "500": "143694000",
    },
    2024: {
        "110": "178413000",
        "120": "37128000",
        "200": "215541000",
        "310": "20001000",
        "320": "6791319",
        "410": "150000000",
        "420": "38748681",
        "500": "215541000",
    },
    2025: {
        "110": "237884000",
        "120": "49504000",
        "200": "287388000",
        "310": "26668000",
        "320": "11150229",
        "300": "37818229",
        "410": "200000000",
        "420": "49569771",
        "400": "249569771",
        "500": "287388000",
    },
}
BOOKS = {
    (2022, "s1"): {
        "Tổng cộng": "22480000",
        "Tổng số thuế GTGT phải nộp": "1124000",
        "Tổng số thuế TNDN phải nộp": "449600",
    },
    (2023, "s2a"): {
        "Thuế GTGT chưa nộp đầu kỳ (1)": "1074000",
        "Tổng cộng": "22480000",
        "Thuế GTGT": "1124000",
        "Thuế GTGT phải nộp trong kỳ (2)": "1124000",
        "Thuế GTGT đã nộp trong kỳ (3)": "50000",
        "Thuế GTGT chưa nộp cuối kỳ (4) = (1) + (2) - (3)": "2148000",
    },
    (2023, "s2b"): {
        "Thuế TNDN chưa nộp đầu kỳ (1)": "409600",
        "Thuế GTGT tính theo tỷ lệ, trừ vào doanh thu": "-1124000",
        "Tổng doanh thu và thu nhập": "21436000",
        "Cộng nhóm a": "0",
        "Cộng nhóm b": "3000000",
        "Cộng nhóm d": "4190000",
        "Cộng nhóm đ": "100000",
        "Cộng nhóm e": "0",
        "Tổng chi phí": "7290000",
        "Thuế TNDN phải nộp trong kỳ (2)": "2121900",
        "Thuế TNDN chưa nộp cuối kỳ (4) = (1) + (2) - (3)": "2491500",
    },
    (2024, "s3a"): {
        "Thuế TNDN chưa nộp đầu kỳ (1)": "2491500",
        "Tổng cộng": "21181817",
        "Thuế TNDN": "423636",
        "Thuế TNDN chưa nộp cuối kỳ (4) = (1) + (2) - (3)": "2875136",
    },
    (2025, "s2b"): {
        "Tổng doanh thu và thu nhập": "20516363",
        "Tổng chi phí": "6990000",
        "Cộng nhóm d": "3890000",
        "Thuế TNDN chưa nộp cuối kỳ (4) = (1) + (2) - (3)": "5540409",
    },
}
S3B = {
    2024: {
        "đầu kỳ": ("0", "2148000"),
        "Cộng phát sinh": ("300000", "2118183"),
        "phải nộp trong kỳ": (None, "1818183"),
        "đã nộp": (None, "50000"),
        "cuối kỳ": ("0", "3916183"),
    },
    2025: {
        "đầu kỳ": ("0", "3916183"),
        "Cộng phát sinh": ("300000", "2043637"),
        "phải nộp trong kỳ": (None, "1743637"),
        "cuối kỳ": ("0", "5609820"),
    },
}
FUNDS_PER_YEAR = {"cash": 4000000, "bank": 54471000, "escrow": 1000000, "advance": 100000}


async def admin(query: str) -> None:
    server = create_async_engine(settings.DATABASE_URL, isolation_level="AUTOCOMMIT")
    async with server.connect() as db:
        await db.execute(text(query))
    await server.dispose()


def serve(
    port: int, env: dict, log: Path, app: tuple[str, ...] = ("uvicorn", "app.main:app")
) -> subprocess.Popen:
    with log.open("w") as out:
        command = [sys.executable, "-m", *app, "--port", str(port)]
        server = subprocess.Popen(command, env=env, stdout=out, stderr=out)
    for _ in range(60):
        time.sleep(0.5)
        try:
            if httpx.get(f"http://127.0.0.1:{port}/health").status_code == 200:
                break
        except httpx.TransportError:
            continue
    return server


def outer(script: str, *app: str) -> int:
    url = make_url(settings.DATABASE_URL)
    if settings.ENV != "dev" or url.get_backend_name() != "postgresql":
        print("Bài này tự dựng một cơ sở dữ liệu riêng, cần ENV=dev và DATABASE_URL là Postgres")
        return 2
    name = f"{url.database}_{script}_{secrets.token_hex(4)}"
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", int(os.environ.get("BOOKS_PORT", "0"))))
        port = probe.getsockname()[1]
    env = os.environ | {
        "DATABASE_URL": url.set(database=name).render_as_string(hide_password=False),
        "GOAN_BASE_URL": f"http://127.0.0.1:{port}",
        "BANK_WEBHOOK_KEY": BANK_KEY,
        "BOOKS_INNER": "1",
    }
    log = Path(tempfile.gettempdir()) / f"{name}.log"
    server = None
    asyncio.run(admin(f"CREATE DATABASE {name}"))
    try:
        subprocess.run([sys.executable, "-m", "scripts.init_db"], env=env, check=True)
        server = serve(port, env, log, app)
        code = subprocess.run([sys.executable, "-m", f"scripts.{script}"], env=env).returncode
        errors = [x for x in log.read_text().splitlines() if " 500 " in x]
        if errors:
            print("\n".join(errors[:10]), f"\nNhật ký máy chủ: {log}")
            return 1
        log.unlink()
        return code
    finally:
        if server is not None:
            server.terminate()
            server.wait(timeout=20)
        asyncio.run(admin(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)"))


def run(work):
    async def go():
        try:
            return await work
        finally:
            await engine.dispose()

    return asyncio.run(go())


async def sql(query: str, **values: object) -> list:
    async with SessionFactory() as db:
        found = await db.execute(text(query), values)
        rows = list(found) if found.returns_rows else []
        await db.commit()
        return rows


def at(day: str, clock: str = "20:00") -> datetime:
    return datetime.fromisoformat(f"{day}T{clock}:00+07:00")


async def stamp(table: str, column: str, moment: datetime, where: str, **values: object) -> None:
    await sql(f"UPDATE {table} SET {column} = :moment WHERE {where}", moment=moment, **values)


async def setup() -> tuple[dict, dict]:
    async with SessionFactory() as db:
        await iam.sync_catalog(db)
        await db.commit()
    who = await company_audit.clients()
    ids = {
        email.split("-")[1]: i
        for i, email in await sql("SELECT id, email FROM staff_users WHERE email LIKE 'audit-%'")
    }
    return who, ids


async def driver_and_trips(year: int) -> dict:
    async with SessionFactory() as db:
        people = [
            User(phone=f"+84{year}{n:05d}", full_name=f"{name} {year}", role=role)
            for n, (name, role) in enumerate(
                (("Khách", UserRole.RIDER), ("Tài A", UserRole.DRIVER), ("Tài B", UserRole.DRIVER))
            )
        ]
        db.add_all(people)
        place = Partner(
            type=PartnerType.RESTAURANT, name=f"Quán {year}", commission_rate=Decimal(5)
        )
        db.add(place)
        await db.flush()
        rider, a, b = people
        profiles = [
            DriverProfile(
                user_id=d.id,
                license_number=secrets.token_hex(6),
                approval_status=DriverApprovalStatus.APPROVED,
                escrow_target=Decimal(10_000_000),
                debt_code=f"TX{year}{x}Q",
                bank_bin="970436",
                bank_account_no="123456789",
                bank_account_name="TAI XE",
            )
            for d, x in ((a, "A"), (b, "B"))
        ]
        db.add_all(profiles)
        order = RiderOrder(
            user_id=rider.id, kind="gift", amount=Decimal(330000), code=f"MH{year}QQ"
        )
        db.add(order)
        await db.flush()
        trips = {}
        for key, driver, profile, moment, fare, kept, discount in (
            ("t1", a, profiles[0], at(f"{year}-01-01", "00:30"), 300000, 60000, 0),
            ("t2", a, profiles[0], at(f"{year}-01-12"), 500000, 100000, 50000),
            ("t3", b, profiles[1], at(f"{year}-02-28", "23:30"), 200000, 40000, 0),
        ):
            trip = Trip(
                rider_id=rider.id,
                driver_id=driver.id,
                pickup_lat=16.06,
                pickup_lng=108.22,
                pickup_address="A",
                dropoff_address="B",
                dropoff_lat=16.07,
                dropoff_lng=108.23,
                status=TripStatus.COMPLETED,
                completed_at=moment,
                final_fare=Decimal(fare),
                platform_commission=Decimal(kept),
                driver_payout=Decimal(fare - kept),
                discount_amount=Decimal(discount),
                restaurant_partner_id=place.id if key == "t2" else None,
            )
            db.add(trip)
            await db.flush()
            trips[key] = trip
            left = await escrow.accrue(db, profile, trip.driver_payout, trip_id=trip.id)
            cash = key != "t3"
            pays = Decimal(fare - discount)
            method = PaymentMethod.CASH_TO_DRIVER if cash else PaymentMethod.IN_APP_CARD
            await payments.charge_trip(db, trip, amount=pays, method=method)
            if cash:
                await payments.record_cash_collected(db, driver.id, pays, trip_id=trip.id)
            await payments.credit_driver_wallet(db, driver.id, left, trip_id=trip.id)
            await partners.record_trip_commission(db, trip)
        lost = Trip(
            rider_id=rider.id,
            driver_id=b.id,
            pickup_lat=16.06,
            pickup_lng=108.22,
            pickup_address="A",
            dropoff_address="B",
            dropoff_lat=16.07,
            dropoff_lng=108.23,
            status=TripStatus.CANCELLED_BY_RIDER,
            cancelled_at=at(f"{year}-03-05"),
            cancellation_fee=Decimal(20000),
        )
        db.add(lost)
        await db.flush()
        await payments.charge_trip(db, lost, amount=Decimal(20000))
        await payments.credit_driver_wallet(db, b.id, Decimal(20000), trip_id=lost.id)
        await payments.credit_driver_incentive(db, b.id, Decimal(15000))
        await escrow.penalize(db, profiles[1], Decimal(10000), note="Phạt thử")
        await db.commit()
        out = {
            "a": a.id,
            "b": b.id,
            "partner": place.id,
            "order": order.id,
            "trips": {k: (t.id, t.completed_at) for k, t in trips.items()},
            "lost": lost.id,
        }
    for trip_id, moment in [*out["trips"].values(), (out["lost"], at(f"{year}-03-05"))]:
        for table in (
            "payments",
            "wallet_transactions",
            "escrow_transactions",
            "partner_commissions",
        ):
            await stamp(table, "created_at", moment, "trip_id = :t", t=trip_id)
    for table, kind in (
        ("wallet_transactions", "incentive"),
        ("escrow_transactions", "penalty_deduction"),
    ):
        await stamp(
            table,
            "created_at",
            at(f"{year}-03-10"),
            f"driver_id = :d AND type = '{kind}'",
            d=out["b"],
        )
    return out


async def take_out(made: dict, year: int) -> tuple[uuid.UUID, uuid.UUID]:
    b = made["b"]
    await sql(
        "UPDATE driver_wallets SET available_balance = available_balance + pending_balance, "
        "pending_balance = 0 WHERE driver_id = :d",
        d=b,
    )
    async with SessionFactory() as db:
        await driver_bank.withdraw_to_bank(db, await db.get_one(User, b), Decimal(100000))
    async with SessionFactory() as db:
        profile = await db.scalar(select(DriverProfile).where(DriverProfile.user_id == b))
        assert profile is not None
        profile.user.status = Life.SUSPENDED
        await db.commit()
        await escrow.request_refund(db, profile)
        await escrow.process_due_refunds(db, now=ledger.day_start(date(2100, 1, 1)))
    where = "driver_id = :d AND type = 'payout_withdrawal'"
    await stamp("wallet_transactions", "created_at", at(f"{year}-05-04"), where, d=b)
    where = "driver_id = :d AND type = 'refund'"
    await stamp("escrow_transactions", "created_at", at(f"{year}-05-20"), where, d=b)
    await stamp("escrow_transactions", "processed_at", at(f"{year}-06-01"), where, d=b)
    tickets = []
    for subject, day in (("Rút tiền%", "05-04"), ("Hoàn ký quỹ%", "06-01")):
        where = "subject_id = :d AND subject LIKE :s"
        await stamp("support_tickets", "created_at", at(f"{year}-{day}"), where, d=b, s=subject)
        rows = await sql(f"SELECT id FROM support_tickets WHERE {where}", d=b, s=subject)
        tickets.append(rows[0][0])
    return tickets[0], tickets[1]


def ok(response: httpx.Response, *codes: int):
    if response.status_code not in (codes or (200, 201, 204)):
        check(
            f"{response.request.method} {response.request.url.path}",
            False,
            (response.status_code, response.text[:300]),
        )
        raise SystemExit(1)
    return response.json() if response.content else None


def refused(name: str, response: httpx.Response, *codes: int) -> None:
    got = response.status_code
    check(name, got in (codes or (409,)), (got, response.text[:160]))


def attach(client: httpx.Client, kind: str, owner: str) -> httpx.Response:
    return client.post(
        "/files",
        data={"owner_kind": kind, "owner_id": owner},
        files={"file": ("chung-tu.pdf", b"%PDF-1.4 " + owner.encode(), "application/pdf")},
    )


def money_in(ref: str, amount: int, content: str) -> None:
    ok(
        httpx.post(
            f"{company_audit.BASE}/api/v1/public/bank-webhook",
            headers={"Authorization": f"Apikey {BANK_KEY}"},
            json={
                "id": ref,
                "transferType": "in",
                "transferAmount": amount,
                "content": content,
            },
        )
    )


def play(year: int, who: dict, funds: dict, employee: str) -> dict:
    boss, accountant, sales = who["super_admin"], who["accountant"], who["sales"]
    made = run(driver_and_trips(year))
    names = ("vat_method", "cit_method", "vat_percent", "cit_percent", "output_vat_rate")
    rule = dict(zip((*names, "cit_rate", "revenue_basis"), TAX[year], strict=True))
    ok(accountant.put(f"/tax-years/{year}", json=rule))

    money_in(f"DH{year}", 350000, f"GOAN MH{year}QQ")
    money_in(f"TX{year}", 100000, f"GOAN TX{year}AQ")
    money_in(f"LA{year}", 70000, f"tien an trua {year}")
    paid = at(f"{year}-04-02")
    refs = f"provider_ref IN ('DH{year}', 'TX{year}', 'LA{year}') OR content LIKE '%MH{year}QQ%'"
    run(stamp("bank_transfers", "created_at", paid, refs))
    run(stamp("rider_orders", "paid_at", paid, "id = :o", o=made["order"]))
    where = "driver_id = :d AND type = 'debt_settlement'"
    run(stamp("wallet_transactions", "created_at", paid, where, d=made["a"]))
    withdrawal, refund = run(take_out(made, year))

    def entry(day: str, category: str, amount: int, client=accountant, **extra) -> dict:
        body = {
            "occurred_on": f"{year}-{day}",
            "category": category,
            "amount": str(amount),
            "description": f"{category} {year}",
            "fund_id": funds["bank"],
        }
        return ok(client.post("/entries", json=body | extra))

    def shift(day: str, source: str, target: str, amount: int, **extra) -> list[dict]:
        body = {
            "from_fund_id": funds[source],
            "to_fund_id": funds[target],
            "amount": str(amount),
            "occurred_on": f"{year}-{day}",
        }
        return ok(accountant.post("/transfers", json=body | extra))

    entry("01-02", "capital", 50_000_000)
    shift("01-03", "bank", "cash", 5_000_000)
    shift("01-03", "bank", "escrow", 1_000_000)
    entry("02-01", "tech", 2_200_000, vat_rate="10")
    entry("02-01", "office", 330_000, fund_id=funds["cash"])
    entry("02-03", "loan", 10_000_000)
    entry("03-01", "loan_interest", 100_000)
    entry("03-01", "loan_repay", 4_000_000)
    wrong = entry("03-02", "incident", 999_000)
    ok(accountant.post(f"/entries/{wrong['id']}/void", json={"reason": "Ghi nhầm khoản này"}))

    slip = ok(
        accountant.put(
            "/payslips",
            json={
                "employee_id": employee,
                "period": f"{year}-02",
                "standard_days": "26",
                "work_days": "26",
                "allowance": "0",
                "insurance": "0",
                "income_tax": "0",
                "deduction": "0",
                "employer_insurance": "0",
                "union_fee": "0",
            },
        )
    )
    body = {"paid_on": f"{year}-02-28", "net": slip["net"], "fund_id": funds["bank"]}
    ok(boss.post(f"/payslips/{slip['id']}/pay", json=body))

    bill = {"counterparty": "Công ty Mẫu", "invoice_no": f"HD{year}", "vat_rate": "10"}
    legal = ok(
        accountant.post(
            "/bills",
            json=bill
            | {
                "direction": "payable",
                "category": "legal",
                "amount": "1100000",
                "description": "Phí luật sư",
                "issued_on": f"{year}-03-15",
                "due_on": f"{year}-04-15",
            },
        )
    )
    sold = ok(
        accountant.post(
            "/bills",
            json=bill
            | {
                "direction": "receivable",
                "category": "other_income",
                "amount": "22000000",
                "description": "Hợp đồng lái xe cho công ty",
                "issued_on": f"{year}-03-20",
            },
        )
    )
    body = {"amount": "600000", "paid_on": f"{year}-04-20", "fund_id": funds["cash"]}
    ok(accountant.post(f"/bills/{legal['id']}/pay", json=body))
    body = {"amount": "10000000", "paid_on": f"{year}-04-25", "fund_id": funds["bank"]}
    ok(accountant.post(f"/bills/{sold['id']}/pay", json=body))

    finance = "../finance"
    loose = {x["amount"]: x["id"] for x in ok(accountant.get(f"{finance}/loose-transfers"))}
    for amount, back in (("20000", True), ("70000", False)):
        ok(
            accountant.post(
                f"{finance}/loose-transfers/{loose[amount]}/close",
                json={
                    "note": f"Xử lý khoản {amount}",
                    "returned": back,
                    "paid_on": f"{year}-04-10",
                },
            )
        )
    body = {"amount": "50000", "note": "nộp tay", "paid_on": f"{year}-04-15"}
    ok(accountant.post(f"{finance}/drivers/{made['a']}/settle", json=body))
    body = {"amount": "25000", "paid_on": f"{year}-03-01"}
    paid = f"{finance}/partners/{made['partner']}/commission-paid"
    refused(
        f"{year}: ngày trả hoa hồng không được trước ngày phát sinh",
        accountant.post(paid, json=body | {"paid_on": f"{year - 1}-12-31"}),
        400,
    )
    ok(accountant.post(paid, json=body))
    for ticket, day, category, amount in (
        (withdrawal, "05-05", "driver_payout", "100000"),
        (refund, "06-02", "escrow_refund", "14000"),
    ):
        url = f"{finance}/payouts/{ticket}/paid"
        body = {"paid_on": f"{year}-{day}"}
        with ThreadPoolExecutor(5) as pool:
            sent = list(pool.map(lambda _, u=url, b=body: accountant.post(u, json=b), range(5)))
        codes = sorted(r.status_code for r in sent)
        check(
            f"{year} {category}: bấm 5 lần cùng lúc chỉ chi một lần",
            codes == [200] + [409] * 4,
            codes,
        )
        done = next((r.json() for r in sent if r.status_code == 200), {})
        check(
            f"{year} {category}: đúng số tiền, phiếu hỗ trợ đã đóng",
            (done.get("category"), done.get("amount"), done.get("ticket_closed"))
            == (category, amount, True),
            done,
        )
        state = run(sql("SELECT status FROM support_tickets WHERE id = :t", t=ticket))[0][0]
        said = run(
            sql(
                "SELECT count(*) FROM messages m JOIN support_tickets t USING (conversation_id) "
                "WHERE t.id = :t AND m.body LIKE 'GoAn đã chuyển%'",
                t=ticket,
            )
        )[0][0]
        check(
            f"{year} {category}: tài xế nhận đúng một câu trả lời", (state, said) == ("resolved", 1)
        )

    ask = {
        "kind": "advance",
        "reason": f"Tạm ứng đi hội chợ {year}",
        "amount": "500000",
        "payee": "Chị Kinh Doanh",
    }
    asked = ok(sales.post("/requests", json=ask))["id"]
    body = {"fund_id": funds["bank"], "paid_on": f"{year}-05-10"}
    ok(boss.post(f"/requests/{asked}/approve", json=body))
    spend = {"fund_id": funds["advance"], "request_id": asked, "channel": "other"}
    entry("05-12", "marketing", 300_000, **spend)
    body = {
        "occurred_on": f"{year}-05-13",
        "category": "marketing",
        "amount": "200001",
        "description": "Chi quá tạm ứng",
        **spend,
    }
    refused(f"{year} Không chi quá tiền tạm ứng còn lại", accountant.post("/entries", json=body))
    shift("05-13", "advance", "cash", 100_000, request_id=asked)
    seen = ok(sales.get(f"/requests/{asked}"))
    got = [seen[k] for k in ("state", "advanced", "spent", "returned", "left")]
    check(
        f"{year} Quyết toán tạm ứng",
        got == ["advanced", "500000", "300000", "100000", "100000"],
        got,
    )

    ask = {
        "kind": "purchase",
        "reason": f"Mua ghế cho văn phòng {year}",
        "amount": "220000",
        "payee": "Tiệm nội thất",
        "category": "office",
    }
    asked = ok(sales.post("/requests", json=ask))["id"]
    paper = ok(attach(sales, "request", asked))["id"]
    check(
        f"{year} Duyệt chưa chọn quỹ thì chờ chi",
        ok(boss.post(f"/requests/{asked}/approve", json={}))["state"] == "to_pay",
    )
    body = {"fund_id": funds["cash"], "paid_on": f"{year}-06-05"}
    with ThreadPoolExecutor(5) as pool:
        url = f"/requests/{asked}/pay"
        sent = [
            r.status_code for r in pool.map(lambda _: accountant.post(url, json=body), range(5))
        ]
    check(
        f"{year} Chi đề xuất 5 lần cùng lúc chỉ ra một phiếu",
        sorted(sent) == [200] + [409] * 4,
        sent,
    )

    entry("07-20", "vat_tax", 50_000)
    entry("07-20", "cit_tax", 40_000)
    return made | {"legal": legal["id"], "paper": paper}


def cells(book: dict) -> dict[str, list]:
    return {r["text"]: r["cells"] for r in book["rows"]}


def read(client: httpx.Client, code: str, year: int, **params: object) -> dict:
    return ok(client.get(f"/books/{code}", params={"year": year} | params))


def check_year(year: int, who: dict, funds: dict, nth: int) -> None:
    boss = who["accountant"]
    got = [r["cells"][0] for r in read(boss, "b02", year)["rows"]]
    check(f"B02 {year}", tuple(got) == B02[year], got)
    b01 = read(boss, "b01", year)
    lines = {r["no"]: r["cells"] for r in b01["rows"]}
    got = {k: lines[k][0] for k in B01[year]}
    check(f"B01 {year}", got == B01[year], got)
    check(f"B01 {year} cân, không lệch đồng nào", b01["gap"] == "0", b01["gap"])
    if year - 1 in B01:
        before = {k: lines[k][1] for k in B01[year - 1]}
        check(f"B01 {year}: số đầu năm là số cuối năm trước", before == B01[year - 1], before)
        last = [r["cells"][1] for r in read(boss, "b02", year)["rows"]]
        check(f"B02 {year}: cột năm trước", tuple(last) == B02[year - 1], last)
    for (y, code), wanted in BOOKS.items():
        if y == year:
            book = cells(read(boss, code, year))
            got = {k: book[k][0] for k in wanted}
            check(f"{code.upper()} {year}", got == wanted, got)
    if year in S3B:
        book = cells(read(boss, "s3b", year))
        got = {k: tuple(next(v for t, v in book.items() if k in t)) for k in S3B[year]}
        check(f"S3b {year}", got == S3B[year], got)
    for kind in ("cash", "bank", "escrow"):
        book = read(boss, "s2d", year, fund_id=funds[kind])
        start, close = book["rows"][0]["cells"][0], book["rows"][-1]["cells"][0]
        each = FUNDS_PER_YEAR[kind]
        raw = run(
            sql(
                "SELECT coalesce(sum(CASE WHEN voucher_no LIKE 'PT%' THEN amount ELSE -amount END), 0) "
                "FROM company_entries WHERE voided_at IS NULL AND fund_id = :f "
                "AND occurred_on <= :d",
                f=uuid.UUID(funds[kind]),
                d=date(year, 12, 31),
            )
        )[0][0]
        check(
            f"S2d {kind} {year}: đầu kỳ, cuối kỳ, SQL thô",
            (start, close, int(raw)) == (str(each * (nth - 1)), str(each * nth), each * nth),
            (start, close, raw),
        )

    applies = {b["code"] for b in ok(boss.get(f"/books?year={year}")) if b["applies"]}
    wanted = {
        2022: {"s1"},
        2023: {"s2a", "s2b", "s2d", "b01", "b02"},
        2024: {"s3a", "s3b"},
        2025: {"s2b", "s2d", "s3b", "b01", "b02"},
    }[year]
    check(f"Sổ phải giữ năm {year}", applies == wanted, applies)


def check_raw(who: dict) -> None:
    rows = run(
        sql(
            """
            SELECT sum(platform_commission - discount_amount) FROM trips
            WHERE status = 'completed'
              AND completed_at >= '2022-12-31T17:00Z' AND completed_at < '2023-12-31T17:00Z'
            """
        )
    )
    trips = int(rows[0][0])
    other = run(
        sql(
            """
            SELECT
              (SELECT sum(amount) FROM rider_orders WHERE paid_at::date BETWEEN '2023-01-01' AND '2023-12-31')
              + (SELECT sum(amount) FROM escrow_transactions WHERE type = 'penalty_deduction'
                 AND created_at BETWEEN '2023-01-01' AND '2023-12-31')
              + (SELECT sum(amount) FROM company_bills WHERE direction = 'receivable'
                 AND extract(year FROM issued_on) = 2023)
              + (SELECT sum(amount) FROM company_entries WHERE category = 'other_income'
                 AND bill_id IS NULL AND voided_at IS NULL AND extract(year FROM occurred_on) = 2023),
              (SELECT sum(amount) FROM partner_commissions WHERE extract(year FROM created_at) = 2023)
              + (SELECT sum(amount) FROM wallet_transactions WHERE type = 'incentive'
                 AND extract(year FROM created_at) = 2023)
              + (SELECT sum(amount) FROM company_bills WHERE direction = 'payable'
                 AND extract(year FROM issued_on) = 2023)
              + (SELECT sum(amount) FROM company_entries WHERE bill_id IS NULL AND voided_at IS NULL
                 AND category IN ('salary','tech','office','marketing','loan_interest')
                 AND extract(year FROM occurred_on) = 2023)
            """
        )
    )[0]
    book = cells(read(who["accountant"], "s2b", 2023))
    income = int(book["Tổng doanh thu và thu nhập"][0]) + 1124000
    check("S2b 2023 khớp SQL thô: doanh thu", income == trips + int(other[0]), (income, other[0]))
    cost = int(book["Tổng chi phí"][0])
    check("S2b 2023 khớp SQL thô: chi phí", cost == int(other[1]), (cost, other[1]))
    months = [ok(who["accountant"].get(f"/report?period=2023-{m:02d}")) for m in range(1, 13)]
    total = sum(int(m["profit"]) for m in months)
    check("Báo cáo 12 tháng 2023 cộng lại bằng B02 cộng thuế", total == 15270000, total)
    split = [
        r["text"]
        for r in read(who["accountant"], "s2b", 2023, month=1)["rows"]
        if r["kind"] == "entry"
    ]
    check(
        "Chuyến 0 giờ 30 ngày 1 tháng 1 nằm đúng tháng 1",
        "Bảng kê chuyến ngày 01/01/2023, 1 chuyến" in split,
        split,
    )


async def gaps(days: list[date]) -> list[tuple[date, Decimal]]:
    out = []
    async with SessionFactory() as db:
        for after in days:
            codes, _ = await books.balance(db, await books.load(db, after), after)
            if codes["200"] != codes["500"]:
                out.append((after, codes["200"] - codes["500"]))
    return out


def month_starts(first: int, last: int) -> list[date]:
    return [date(y, m, 1) for y in range(first, last + 1) for m in range(1, 13)]


def closing(who: dict, funds: dict, made: dict[int, dict]) -> None:
    boss, accountant, sales = who["super_admin"], who["accountant"], who["sales"]
    today = ledger.today()

    def waiting() -> tuple[int, list[str], int]:
        rows = ok(accountant.get("/periods"))
        items = {x["code"]: x["count"] for x in ok(accountant.get("/today"))}
        return (
            int(rows[0]["period"][:4]),
            [r["period"] for r in rows if r["is_next"]],
            items.get("month_open", 0),
        )

    def months_since(year: int) -> int:
        return (today.year - year) * 12 + today.month - 1

    check(
        "Không nói năm nào thì mở đúng năm có tháng cũ nhất chưa khoá, đếm đủ số tháng",
        waiting() == (2022, ["2022-01"], months_since(2022)),
        waiting(),
    )
    refused(
        "Chưa khoá tháng 1 thì không khoá được tháng 3", accountant.post("/periods/2022-03/close")
    )
    refused("Tháng chưa hết không khoá được", accountant.post(f"/periods/{today:%Y-%m}/close"))
    mistaken = {
        way: ok(
            accountant.post(
                "/bills",
                json={
                    "direction": way,
                    "counterparty": "Công ty Gõ Nhầm",
                    "description": f"Hoá đơn sai {way}",
                    "category": category,
                    "amount": amount,
                    "vat_rate": "10",
                    "invoice_no": f"SAI-{way}",
                    "issued_on": "2022-03-15",
                    "due_on": "2022-04-15",
                },
            )
        )["id"]
        for way, category, amount in (
            ("payable", "legal", "1100000"),
            ("receivable", "other_income", "2200000"),
        )
    }
    with ThreadPoolExecutor(4) as pool:
        codes = sorted(
            r.status_code
            for r in pool.map(lambda _: accountant.post("/periods/2022-01/close"), range(4))
        )
    check("Bốn người khoá cùng lúc chỉ một lần được", codes == [200] + [409] * 3, codes)
    for month in range(2, 13):
        ok(accountant.post(f"/periods/2022-{month:02d}/close"))
    check(
        "Khoá hết năm thì tháng chờ khoá sang năm sau",
        waiting() == (2023, ["2023-01"], months_since(2023)),
        waiting(),
    )
    this_year = ok(accountant.get("/periods?year=2022"))
    check("Năm đã khoá hết không còn tháng chờ", not any(r["is_next"] for r in this_year))
    before = [read(accountant, c, 2022)["rows"] for c in ("b01", "b02", "s1")]

    body = {
        "occurred_on": "2022-05-05",
        "category": "tech",
        "amount": "1000",
        "description": "Ghi vào tháng đã khoá",
        "fund_id": funds["bank"],
    }
    refused("Tháng đã khoá: không ghi thu chi", accountant.post("/entries", json=body))
    shift = {
        "from_fund_id": funds["bank"],
        "to_fund_id": funds["cash"],
        "amount": "1000",
        "occurred_on": "2022-05-05",
    }
    refused("Tháng đã khoá: không chuyển quỹ", accountant.post("/transfers", json=shift))
    bill = {
        "direction": "payable",
        "counterparty": "Ai đó",
        "description": "Hoá đơn cũ",
        "category": "legal",
        "amount": "1000",
        "issued_on": "2022-05-05",
    }
    refused("Tháng đã khoá: không thêm hoá đơn", accountant.post("/bills", json=bill))
    legal = made[2022]["legal"]
    why = {"reason": "Thử trong tháng khoá"}
    refused("Tháng đã khoá: không huỷ hoá đơn", accountant.post(f"/bills/{legal}/void", json=why))
    pay = {"amount": "1000", "paid_on": "2022-05-05"}
    refused("Tháng đã khoá: không trả hoá đơn", accountant.post(f"/bills/{legal}/pay", json=pay))
    settle = {"amount": "1000", "note": "nộp tay", "paid_on": "2022-05-05"}
    url = f"../finance/drivers/{made[2022]['a']}/settle"
    refused("Tháng đã khoá: không thu công nợ", accountant.post(url, json=settle))
    rule = ok(accountant.get("/tax-years/2022"))
    same = accountant.put("/tax-years/2022", json=rule).status_code
    check("Năm đã khoá: lưu lại đúng cách tính cũ vẫn được", same == 200, same)
    changed = accountant.put("/tax-years/2022", json=rule | {"cit_percent": "3"})
    refused("Năm đã khoá: không đổi cách tính thuế", changed)

    late = f"ve muon {uuid.uuid4().hex[:6]}"
    money_in(f"MUON{uuid.uuid4().hex[:6]}", 33000, late)
    run(stamp("bank_transfers", "created_at", at("2022-12-31", "23:50"), "content = :c", c=late))
    ok(accountant.get("/funds"))
    row = run(
        sql(
            "SELECT occurred_on, description FROM company_entries WHERE description LIKE :c",
            c=f"%{late}%",
        )
    )
    check(
        "Tiền về của tháng đã khoá ghi vào tháng mở đầu tiên, nói rõ ngày thật",
        len(row) == 1 and row[0][0] == date(2023, 1, 1) and "31/12/2022" in row[0][1],
        row,
    )
    check("Ghi muộn như vậy bảng cân đối vẫn không lệch", run(gaps(month_starts(2022, 2023))) == [])
    run(sql("DELETE FROM company_entries WHERE description LIKE :c", c=f"%{late}%"))
    run(sql("DELETE FROM bank_transfers WHERE content = :c", c=late))

    old = next(e for e in ok(accountant.get("/entries?period=2022-02")) if e["category"] == "tech")
    url = f"/entries/{old['id']}/void"

    def still_voidable(entry: str, period: str) -> bool:
        rows = ok(accountant.get(f"/entries?period={period}"))
        return next(e["can_void"] for e in rows if e["id"] == entry)

    check("Phiếu tháng đã khoá còn điều chỉnh được", still_voidable(old["id"], "2022-02"))
    april = ok(accountant.get("/entries?period=2022-04"))
    kept = [e for e in april if e["amount"] in ("70000", "-70000")]
    codes = [accountant.post(f"/entries/{e['id']}/void", json=why).status_code for e in kept]
    check(
        "Tiền chuyển nhầm giữ lại trong tháng đã khoá: máy chủ từ chối thì không hiện nút huỷ",
        len(kept) == 3 and codes == [409] * 3 and not any(e["can_void"] for e in kept),
        (codes, kept),
    )
    ok(accountant.post(url, json=why))
    check(
        "Điều chỉnh rồi thì phiếu gốc hết nút huỷ",
        not still_voidable(old["id"], "2022-02"),
    )
    fixes = [
        e
        for e in ok(accountant.get(f"/entries?period={today:%Y-%m}"))
        if e["adjusts_id"] == old["id"]
    ]
    check(
        "Huỷ phiếu tháng đã khoá là ghi phiếu âm vào hôm nay",
        len(fixes) == 1
        and (fixes[0]["amount"], fixes[0]["vat_amount"], fixes[0]["occurred_on"])
        == ("-2200000", "-200000", str(today))
        and fixes[0]["description"]
        == f"Điều chỉnh giảm phiếu {old['voucher_no']}: Thử trong tháng khoá"
        and not fixes[0]["can_void"],
        fixes,
    )
    refused("Mỗi phiếu chỉ điều chỉnh một lần", accountant.post(url, json=why))
    paper = ok(attach(accountant, "entry", old["id"]))["id"]
    refused("Chứng từ của tháng đã khoá không xoá được", accountant.delete(f"/files/{paper}"))
    for name, client in (("người tạo", sales), ("kế toán", accountant), ("Boss", boss)):
        url_ = f"/files/{made[2022]['paper']}"
        refused(
            f"Tệp đề xuất đã chi, tháng đã khoá: {name} không xoá được", client.delete(url_), 404
        )
    kept = [accountant.get(f"/files/{i}/content").status_code for i in (paper, made[2022]["paper"])]
    check("Hai tệp đó vẫn mở được", kept == [200, 200], kept)
    paper = ok(attach(accountant, "entry", fixes[0]["id"]))["id"]
    check("Tháng còn mở thì gỡ được", accountant.delete(f"/files/{paper}").status_code == 204)
    wrong_bills(accountant, mistaken)
    refused(
        "Phiếu điều chỉnh không huỷ được",
        accountant.post(f"/entries/{fixes[0]['id']}/void", json=why),
    )
    half = next(
        e
        for e in ok(accountant.get("/entries?period=2022-01"))
        if e["category"] == "transfer_out" and e["amount"] == "1000000"
    )
    ok(accountant.post(f"/entries/{half['id']}/void", json=why))
    made_today = ok(accountant.get(f"/entries?period={today:%Y-%m}"))
    pair = [e for e in made_today if e["pair_id"] and e["amount"] == "-1000000"]
    check(
        "Điều chỉnh một nửa lần chuyển quỹ là điều chỉnh cả hai nửa",
        sorted(e["category"] for e in pair) == ["transfer_in", "transfer_out"]
        and len({e["pair_id"] for e in pair}) == 1,
        pair,
    )
    after = [read(accountant, c, 2022)["rows"] for c in ("b01", "b02", "s1")]
    check("Sổ năm đã khoá không đổi một đồng sau khi điều chỉnh", before == after)
    trip = made[2022]["trips"]["t1"][0]

    def drifted() -> list[str]:
        return [p["period"] for p in ok(accountant.get("/periods?year=2022")) if p["drift"]]

    check("Sau khi khoá, không tháng nào lệch", drifted() == [], drifted())
    change = "UPDATE trips SET platform_commission = platform_commission + :n WHERE id = :t"
    run(sql(change, n=5000, t=trip))
    check("Chuyến bị sửa sau khi khoá thì tháng đó báo lệch", drifted() == ["2022-01"], drifted())
    run(sql(change, n=-5000, t=trip))

    refused(
        "Kế toán không mở lại được tháng", accountant.post("/periods/2022-12/reopen", json=why), 403
    )
    refused("Chỉ mở lại tháng khoá gần nhất", boss.post("/periods/2022-11/reopen", json=why))
    refused("Mở lại phải có lý do", boss.post("/periods/2022-12/reopen", json={"reason": " "}), 422)
    ok(boss.post("/periods/2022-12/reopen", json=why))
    ok(accountant.post("/entries", json=body | {"occurred_on": "2022-12-05"}))
    ok(accountant.post("/periods/2022-12/close"))

    def race(n: int) -> int:
        if n == 3:
            return accountant.post("/periods/2023-01/close").status_code
        spend = body | {"occurred_on": "2023-01-20", "amount": str(1000 + n)}
        return accountant.post("/entries", json=spend).status_code

    with ThreadPoolExecutor(12) as pool:
        codes = list(pool.map(race, range(12)))
    january = ok(accountant.get("/periods/2023-01"))
    rows = [e for e in ok(accountant.get("/entries?period=2023-01")) if e["category"] == "tech"]
    check(
        "Khoá sổ và ghi sổ cùng lúc: khoản nào ghi được đều nằm trong số đã khoá",
        codes[3] == 200 and len(rows) == codes.count(201) and not january["drift"],
        (codes, len(rows), january["snapshot"], january["now"]),
    )
    rule = ok(accountant.get("/tax-years/2023"))
    before = [read(accountant, c, 2023)["rows"] for c in ("b02", "s2a", "s2b")]
    for key, value in (("cit_rate", "20"), ("vat_method", "deduction"), ("revenue_basis", "fare")):
        said = accountant.put("/tax-years/2023", json=rule | {key: value})
        refused(f"Mới khoá tháng 1 cũng không đổi được {key} của năm", said)
        check(
            "Nói rõ tháng nào đã khoá và ai mở lại", "01/2023" in said.text and "Boss" in said.text
        )
    check(
        "Lưu lại đúng số cũ vẫn được", ok(accountant.put("/tax-years/2023", json=rule))["confirmed"]
    )
    after = [read(accountant, c, 2023)["rows"] for c in ("b02", "s2a", "s2b")]
    check("Sổ năm 2023 không đổi", before == after)
    rule = ok(accountant.get("/tax-years/2024"))
    ok(accountant.put("/tax-years/2024", json=rule | {"cit_percent": "3"}))
    ok(accountant.put("/tax-years/2024", json=rule))


def wrong_bills(accountant: httpx.Client, mistaken: dict[str, str]) -> None:
    today = ledger.today()
    why = {"reason": "Gõ nhầm hoá đơn"}
    for way, bill in mistaken.items():
        out = accountant.post(f"/bills/{bill}/void", json=why)
        check(f"{way}: hoá đơn sai của tháng đã khoá huỷ được", out.status_code == 200, out.text)
        if out.status_code != 200:
            continue
        check(
            f"{way}: bản gốc giữ nguyên, không còn nợ",
            [out.json()[k] for k in ("voided_at", "left", "overdue")] == [None, "0", False],
            out.json(),
        )
        rows = ok(accountant.get("/bills"))
        fix = [b for b in rows if b.get("adjusts_id") == bill]
        amount, vat = {"payable": ("-1100000", "-100000"), "receivable": ("-2200000", "-200000")}[
            way
        ]
        got = [(b["amount"], b["vat_amount"], b["issued_on"], b["left"], b["due_on"]) for b in fix]
        check(
            f"{way}: có một bản số âm ghi hôm nay",
            got == [(amount, vat, str(today), "0", None)],
            got,
        )
        pay = {"amount": "1000", "paid_on": str(today)}
        for name, target in (("bản gốc", bill), ("bản điều chỉnh", fix[0]["id"])):
            refused(
                f"{way}: {name} không huỷ nữa", accountant.post(f"/bills/{target}/void", json=why)
            )
            refused(
                f"{way}: {name} không trả nữa", accountant.post(f"/bills/{target}/pay", json=pay)
            )
    board = ok(accountant.get("/debts"))
    named = [x for x in board["owed_to_us"] + board["we_owe"] if x["name"] == "Công ty Gõ Nhầm"]
    check("Công nợ không còn hoá đơn sai", named == [], named)
    now = read(accountant, "b01", today.year)
    parts = [p["label"] for p in now["parts"] if "Gõ Nhầm" in p["label"]]
    check("B01 hôm nay không còn hoá đơn sai ở bên nào", (parts, now["gap"]) == ([], "0"), parts)
    month = {"year": today.year, "month": today.month}
    book = [r["cells"] for r in read(accountant, "s3b", **month)["rows"] if "Gõ Nhầm" in r["text"]]
    check(
        "S3b tháng này trừ lại thuế vào, thuế ra",
        book == [["-100000", None], [None, "-200000"]],
        book,
    )
    book = [r["cells"] for r in read(accountant, "s2b", **month)["rows"] if "Gõ Nhầm" in r["text"]]
    check("S2b tháng này trừ lại doanh thu, chi phí", book == [["-2000000"], ["-1000000"]], book)


def limits(who: dict, ids: dict, funds: dict, employee: str) -> None:
    boss, accountant, sales, calls = (
        who[r] for r in ("super_admin", "accountant", "sales", "call_center")
    )
    today = ledger.today()
    box = ok(accountant.post("/funds", json={"name": "Két phụ", "kind": "cash"}))["id"]
    entry = {
        "occurred_on": str(today),
        "category": "office",
        "amount": "100",
        "description": "Khoản thử két",
        "fund_id": box,
    }
    ok(accountant.post("/entries", json=entry | {"category": "capital"}))
    over = entry | {"amount": "101"}
    refused("Két tiền mặt không chi quá số đang có", accountant.post("/entries", json=over))
    past = entry | {"amount": "50", "occurred_on": str(today - timedelta(days=1))}
    refused("Không ghi lùi ngày làm két âm giữa chừng", accountant.post("/entries", json=past))
    with ThreadPoolExecutor(6) as pool:
        codes = sorted(
            r.status_code
            for r in pool.map(lambda _: accountant.post("/entries", json=entry), range(6))
        )
    check("Sáu người cùng rút hết két thì một người được", codes == [201] + [409] * 5, codes)
    income = next(
        e
        for e in ok(accountant.get(f"/entries?period={today:%Y-%m}"))
        if e["fund_id"] == box and e["income"]
    )
    why = {"reason": "Huỷ khoản nộp két"}
    url = f"/entries/{income['id']}/void"
    refused("Không huỷ khoản thu khi tiền đã chi", accountant.post(url, json=why))
    bank = ok(accountant.post("/funds", json={"name": "Tài khoản phụ", "kind": "bank"}))["id"]
    low = ok(accountant.post("/entries", json=entry | {"fund_id": bank}))
    check(
        "Tài khoản âm thì cho ghi nhưng cảnh báo",
        "âm 100đ" in (low["warning"] or ""),
        low["warning"],
    )
    shut = {"name": "Tài khoản phụ", "kind": "bank", "archived": True}
    refused("Quỹ còn số dư không ngừng dùng được", accountant.put(f"/funds/{bank}", json=shut))
    ok(accountant.put(f"/funds/{box}", json={"name": "Két phụ", "kind": "cash", "archived": True}))
    refused(
        "Quỹ đã ngừng dùng không nhận phiếu mới",
        accountant.post("/entries", json=entry | {"category": "capital"}),
    )
    for category in ("bank_in", "transfer_in", "salary", "driver_payout"):
        body = entry | {"category": category, "fund_id": bank}
        refused(f"Không gõ tay loại {category}", accountant.post("/entries", json=body))
    body = {
        "direction": "payable",
        "counterparty": "Nhà in",
        "description": "In tờ rơi",
        "category": "marketing",
    }
    bill = ok(accountant.post("/bills", json=body | {"amount": "9000", "issued_on": str(today)}))[
        "id"
    ]
    pay = {"amount": "9000", "paid_on": str(today), "fund_id": bank}
    with ThreadPoolExecutor(6) as pool:
        url = f"/bills/{bill}/pay"
        codes = sorted(
            r.status_code for r in pool.map(lambda _: accountant.post(url, json=pay), range(6))
        )
    check("Trả một hoá đơn 6 lần cùng lúc chỉ ra một phiếu", codes == [200] + [409] * 5, codes)
    refused("Hoá đơn đã trả không huỷ được", accountant.post(f"/bills/{bill}/void", json=why))

    ask = {
        "kind": "expense",
        "reason": "Mua quà tặng khách mở hàng",
        "amount": "7000",
        "payee": "Tiệm quà",
        "category": "marketing",
    }
    mine = ok(sales.post("/requests", json=ask))["id"]
    refused("Người khác không đính kèm vào đề xuất", attach(calls, "request", mine), 404)
    paper = ok(attach(sales, "request", mine))["id"]
    leaks = {
        "danh sách": any(r["id"] == mine for r in ok(calls.get("/requests"))),
        "chi tiết": calls.get(f"/requests/{mine}").status_code != 404,
        "mục duyệt chung": any(r["id"] == mine for r in ok(calls.get("../approvals"))),
        "duyệt chung, chi tiết": calls.get(f"../approvals/{mine}").status_code != 403,
        "kho tệp": any(f["id"] == paper for f in ok(calls.get("/files"))),
        "kho tệp theo loại": any(
            f["id"] == paper for f in ok(calls.get("/files?owner_kind=request"))
        ),
        "mở tệp": calls.get(f"/files/{paper}/content").status_code != 404,
        "kế toán khi chưa duyệt": accountant.get(f"/requests/{mine}").status_code != 404,
        "huỷ hộ": calls.post(f"/requests/{mine}/cancel").status_code != 404,
    }
    check("Đề xuất của người khác không lộ ở đâu", not any(leaks.values()), leaks)
    opened = sales.get(f"/files/{paper}/content").content
    check("Người tạo mở được tệp của mình", opened == b"%PDF-1.4 " + mine.encode())
    go = {"fund_id": bank}
    refused("Người thường không duyệt được", sales.post(f"/requests/{mine}/approve", json=go), 403)
    own = ok(boss.post("/requests", json=ask))["id"]
    refused(
        "Boss không tự duyệt đề xuất của mình", boss.post(f"/requests/{own}/approve", json=go), 403
    )
    refused(
        "Không tự duyệt vòng qua mục duyệt chung", boss.post(f"../approvals/{own}/approve", json={})
    )
    refused(
        "Kế toán không chi đề xuất chưa duyệt",
        accountant.post(f"/requests/{own}/pay", json=go | {"paid_on": str(today)}),
        404,
    )
    item = next(i for i in ok(boss.get("/inbox")) if i["id"] == own)
    check(
        "Việc chờ duyệt nói rõ vì sao không tự duyệt",
        (item["kind"], bool(item["blocked"])) == ("request", True),
    )
    with ThreadPoolExecutor(5) as pool:
        url = f"/requests/{mine}/approve"
        codes = sorted(r.status_code for r in pool.map(lambda _: boss.post(url, json=go), range(5)))
    check("Duyệt kèm chi 5 lần cùng lúc chỉ một lần được", codes == [200] + [409] * 4, codes)
    check(
        "Duyệt rồi thì kế toán xem được", ok(accountant.get(f"/requests/{mine}"))["state"] == "paid"
    )
    refused("Tệp của đề xuất đã duyệt không xoá được", sales.delete(f"/files/{paper}"), 404)

    leave = {
        "kind": "leave",
        "reason": "Về quê có việc gia đình",
        "from_on": str(today),
        "to_on": str(today + timedelta(days=1)),
        "days": "1.5",
        "leave_kind": "paid",
    }
    refused("Chưa gắn hồ sơ nhân viên thì chưa xin nghỉ được", sales.post("/requests", json=leave))
    person = next(p for p in ok(boss.get("/employees")) if p["id"] == employee)
    fields = ("full_name", "department", "position", "contract_type", "start_on", "base_salary")
    body = {k: person[k] for k in fields} | {"staff_id": str(ids["sales"])}
    ok(accountant.put(f"/employees/{employee}", json=body))
    off = ok(sales.post("/requests", json=leave))["id"]
    ok(boss.post(f"/requests/{off}/approve", json={"note": "Đồng ý"}))
    days = run(
        sql("SELECT days, kind FROM employee_leaves WHERE request_id = :r", r=uuid.UUID(off))
    )
    check(
        "Duyệt đơn nghỉ là có ngày nghỉ", [(float(d), k) for d, k in days] == [(1.5, "paid")], days
    )
    refused("Kế toán không xem đơn nghỉ", accountant.get(f"/requests/{off}"), 404)


def sheet(rows: list[list]) -> bytes:
    book = Workbook()
    for r in rows:
        book.active.append(r)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def statement(who: dict) -> None:
    accountant = who["accountant"]
    today = ledger.today()
    fund = ok(accountant.post("/funds", json={"name": "Ngân hàng B", "kind": "bank"}))["id"]
    day = f"{today:%d/%m/%Y}"
    entry = {"occurred_on": str(today), "description": "=HYPERLINK(1)", "fund_id": fund}
    ok(accountant.post("/entries", json=entry | {"category": "capital", "amount": "5000000"}))
    ok(accountant.post("/entries", json=entry | {"category": "tech", "amount": "1200000"}))
    for _ in range(2):
        ok(accountant.post("/entries", json=entry | {"category": "office", "amount": "30000"}))
    head = ["Ngày giao dịch", "Số tham chiếu", "Phát sinh nợ", "Phát sinh có", "Số dư", "Nội dung"]
    lines = [
        [f"{day} 08:15:00", "FT01", "", "5,000,000", "5,000,000", "gop von"],
        [day, "FT02", "1.200.000", "", "3,800,000", "tra may chu"],
        [day, "", "30,000", "", "3,770,000", "phi quan ly"],
        [day, "", "30,000", "", "3,740,000", "phi quan ly"],
        [day, "FT05", None, 45000, 3785000, "lai tien gui"],
    ]
    title = [["NGÂN HÀNG MẪU"], ["Sao kê tài khoản từ ngày", day], []]

    def send(data: bytes, name: str = "sao-ke.xlsx", **form: object) -> httpx.Response:
        return accountant.post(
            f"/funds/{fund}/statement",
            data=form,
            files={"file": (name, data, "application/octet-stream")},
        )

    part = sheet([*title, head, *lines[:3]])
    looked = ok(send(part, preview="true"))
    got = [(x["amount"], x["content"]) for x in looked["lines"]]
    wanted = [("5000000", "gop von"), ("-1200000", "tra may chu"), ("-30000", "phi quan ly")]
    check("Xem trước sao kê đọc đúng ngày, chiều tiền", got == wanted, got)
    check("Xem trước không ghi gì", ok(accountant.get(f"/funds/{fund}/bank-lines")) == [])
    first = ok(send(part))
    check(
        "Nhập nửa ngày: 3 dòng, tự khớp 2 dòng chắc chắn",
        (first["added"], first["matched"]) == (3, 2),
        first,
    )
    whole = sheet([*title, head, *lines, ["", "", "1,260,000", "5,045,000", "", "Cộng"]])
    second = ok(send(whole))
    check(
        "Nhập trùng kỳ chỉ thêm dòng mới, giữ hai khoản phí giống hệt nhau",
        (second["added"], second["known"], second["skipped"]) == (2, 3, 1),
        second,
    )
    third = ok(send(whole))
    check("Nhập lại lần nữa không thêm gì", (third["added"], third["known"]) == (0, 5), third)
    with ThreadPoolExecutor(4) as pool:
        codes = [r.status_code for r in pool.map(lambda _: send(whole), range(4))]
    rows = ok(accountant.get(f"/funds/{fund}/bank-lines"))
    check("Bốn lần nhập cùng lúc vẫn đúng 5 dòng", (set(codes), len(rows)) == ({200}, 5), codes)
    left = [r for r in rows if r["entry_id"] is None]
    fees = [r for r in left if r["amount"] == "-30000"]
    check("Hai khoản giống hệt nhau thì để người khớp", (len(left), len(fees)) == (3, 2))
    same = [
        e
        for e in ok(accountant.get(f"/entries?period={today:%Y-%m}"))
        if e["fund_id"] == fund and e["amount"] == "30000"
    ]
    ok(accountant.put(f"/bank-lines/{fees[0]['id']}", json={"entry_id": same[0]["id"]}))
    again = accountant.put(f"/bank-lines/{fees[1]['id']}", json={"entry_id": same[0]["id"]})
    refused("Một phiếu không khớp hai dòng", again)
    ok(accountant.put(f"/bank-lines/{fees[1]['id']}", json={"entry_id": same[1]["id"]}))
    interest = next(r for r in left if r["amount"] == "45000")
    wrong = {"category": "office", "description": "Sai chiều tiền"}
    url = f"/bank-lines/{interest['id']}/entry"
    refused("Không ghi tiền vào thành khoản chi", accountant.post(url, json=wrong), 400)
    right = {"category": "other_income", "description": "Lãi tiền gửi"}
    voucher = ok(accountant.post(url, json=right))
    check(
        "Ghi phiếu từ dòng sao kê",
        (voucher["amount"], voucher["occurred_on"]) == ("45000", str(today)),
    )
    refused("Dòng đã khớp không ghi phiếu lần hai", accountant.post(url, json=right))

    csv = "Date;Description;Amount\n" + f"{today};ca phe;-15000\n{today};hoan tien;15.000,00\n"
    got = [x["amount"] for x in ok(send(csv.encode(), "a.csv", preview="true"))["lines"]]
    check("Đọc được CSV một cột có dấu", got == ["-15000", "15000"], got)
    odd = sheet([["Khi nào", "Bao nhiêu", "Chuyện gì"], [day, 9000, "la"]])
    bad = send(odd)
    refused("Không nhận ra cột thì báo lỗi", bad, 400)
    check(
        "Kèm tên cột để chọn tay",
        bad.json()["error"]["details"]["headings"][0] == ["Khi nào", "Bao nhiêu", "Chuyện gì"],
    )
    manual = ok(send(odd, preview="true", date_col=0, in_col=1, text_col=2))
    check(
        "Chọn cột bằng tay thì đọc được", [x["amount"] for x in manual["lines"]] == ["9000"], manual
    )
    marked = sheet([["Ngày", "Nội dung", "Số tiền", "Nợ/Có"], [day, "rut", 9000, "Nợ"]])
    refused("Số tiền không dấu kèm cột Nợ/Có thì không đoán", send(marked), 400)
    for name, junk in (
        ("rác", b"PK\x03\x04rac"),
        ("quá lớn", b"x" * (settings.STATEMENT_MAX_BYTES + 1)),
        ("ảnh", b"\x89PNG\r\n\x1a\n\xff\xfe"),
    ):
        refused(f"Tệp {name} bị từ chối gọn", send(junk), 400)
    long = sheet(
        [
            head,
            *([day, f"L{n}", "", "1000", "", "x"] for n in range(settings.STATEMENT_MAX_ROWS + 1)),
        ]
    )
    refused("Sao kê quá 5000 dòng bị từ chối", send(long), 400)
    check(
        "Đọc số tiền viết đủ kiểu",
        [
            statements._money(x)
            for x in ("1.000", "1,000.50", "(2,000)", "-3.000 VND", "4000", "abc", "1.2.3")
        ]
        == [1000, 1001, -2000, -3000, 4000, None, None],
    )

    file = accountant.get(f"/books/s2d.xlsx?year={today.year}&month={today.month}&fund_id={fund}")
    grid = list(load_workbook(io.BytesIO(file.content)).active.iter_rows())
    risky = [c for r in grid for c in r if c.value == "=HYPERLINK(1)"]
    check(
        "Chữ bắt đầu bằng dấu = vẫn là chữ trong Excel",
        len(risky) == 4 and all(c.data_type == "s" and c.quotePrefix for c in risky),
        [(c.data_type, c.quotePrefix) for c in risky],
    )
    book = read(accountant, "s2d", today.year, month=today.month, fund_id=fund)
    closes = [r for r in grid if r[2].value == "Số dư cuối kỳ"]
    check(
        "Excel và màn hình cùng một số",
        str(closes[0][3].value) == book["rows"][-1]["cells"][0] == "3785000",
    )

    for value in ("1.000.000.000.000", 10**12, "9" * 40):
        huge = sheet(
            [
                head,
                [day, "TO", "", value, "", "so qua lon"],
                [day, f"V{value}", "", "7777", "", "vua"],
            ]
        )
        out = send(huge)
        got = (out.status_code, *(out.json().get(k) for k in ("added", "skipped")))
        check(
            f"Số {str(value)[:17]} dài quá thì bỏ dòng đó, giữ dòng khác", got == (200, 1, 1), got
        )
    most = ok(send(sheet([head, [day, "M", "", "999,999,999,999", "", "x"]]), preview="true"))
    check("Mười hai chữ số vẫn đọc được", most["lines"][0]["amount"] == "999999999999", most)


def reclassified(who: dict, funds: dict) -> None:
    accountant, fund = who["accountant"], funds["bank"]
    day = f"{ledger.today():%d/%m/%Y}"
    money_in(f"LA{uuid.uuid4().hex[:6]}", 123456, "tien la 123456")
    loose = next(
        x for x in ok(accountant.get("../finance/loose-transfers")) if x["amount"] == "123456"
    )
    url = f"../finance/loose-transfers/{loose['id']}/close"
    ok(accountant.post(url, json={"note": "Giữ lại làm thu khác"}))
    rows = [
        e
        for e in ok(accountant.get(f"/entries?period={ledger.today():%Y-%m}"))
        if e["amount"] in ("123456", "-123456")
    ]
    deposit = next(e for e in rows if e["pair_id"] is None)
    kept = {e["amount"]: e["id"] for e in rows if e["pair_id"]}
    data = f"Date;Description;Amount\n{day};tien la;123456\n{day};tra nha in;-123456\n"
    sent = accountant.post(
        f"/funds/{fund}/statement", files={"file": ("a.csv", data.encode(), "text/csv")}
    )
    matched = ok(sent)["matched"]
    lines = {
        x["amount"]: x
        for x in ok(accountant.get(f"/funds/{fund}/bank-lines"))
        if x["amount"] in ("123456", "-123456")
    }
    got = {k: x["entry_id"] for k, x in lines.items()}
    wanted = {"123456": deposit["id"], "-123456": None}
    check("Tiền giữ lại: sao kê chỉ khớp với lần tiền về thật", (matched, got) == (1, wanted), got)
    line = f"/bank-lines/{lines['123456']['id']}"
    ok(accountant.put(line, json={}))
    for amount, entry in kept.items():
        out = accountant.put(f"/bank-lines/{lines[amount]['id']}", json={"entry_id": entry})
        refused(f"Không khớp tay với phiếu chuyển mục {amount}", out)
        check("Nói rõ vì sao", "chuyển mục" in out.text, out.text)
    ok(accountant.put(line, json={"entry_id": deposit["id"]}))


def credit(who: dict) -> None:
    accountant, today = who["accountant"], ledger.today()
    last = today.replace(day=1) - timedelta(days=1)

    def bill(way: str, category: str, amount: int, on: date) -> None:
        body = {
            "direction": way,
            "counterparty": "Công ty Khấu Trừ",
            "description": "Thử thuế GTGT",
            "category": category,
            "amount": str(amount),
            "vat_rate": "10",
            "issued_on": str(on),
        }
        ok(accountant.post("/bills", json=body))

    def vat() -> tuple[int, int, int, int]:
        rows = read(accountant, "s3b", today.year, month=today.month)["rows"]
        due = next(r["cells"][1] for r in rows if "phải nộp trong kỳ" in r["text"])
        return int(rows[0]["cells"][0]), int(due), *(int(c) for c in rows[-1]["cells"])

    bill("payable", "tech", 550_000_000, last)
    bill("receivable", "other_income", 11_000_000, today)
    opening, due, left, owed = vat()
    check(
        "S3b: còn được khấu trừ thì phải nộp 0",
        opening > left > 0 and (due, owed) == (0, 0),
        (opening, due, left, owed),
    )
    bill("receivable", "other_income", 660_000_000, today)
    opening, due, left, owed = vat()
    check(
        "S3b: hết khấu trừ thì phải nộp đúng phần vượt",
        opening > 0 and left == 0 and due == owed > 0,
        (opening, due, left, owed),
    )


def locks(who: dict, funds: dict, made: dict) -> None:
    boss, accountant, sales = who["super_admin"], who["accountant"], who["sales"]
    finance = "../finance"
    fund = {"fund_id": funds["bank"], "paid_on": str(ledger.today())}
    ask = {
        "kind": "purchase",
        "reason": "Mua bàn cho văn phòng",
        "amount": "9000",
        "payee": "Tiệm nội thất",
        "category": "office",
    }
    waiting, agreed = [ok(sales.post("/requests", json=ask))["id"] for _ in range(2)]
    ok(boss.post(f"/requests/{agreed}/approve", json={}))
    money_in(f"KH{uuid.uuid4().hex[:6]}", 4321, "tien la 4321")
    loose = next(
        x["id"] for x in ok(accountant.get(f"{finance}/loose-transfers")) if x["amount"] == "4321"
    )

    async def prepare() -> str:
        async with SessionFactory() as db:
            db.add(
                PartnerCommission(
                    partner_id=made["partner"], trip_id=made["trips"]["t1"][0], amount=Decimal(6000)
                )
            )
            driver = await db.get_one(User, made["b"])
            await payments.credit_driver_incentive(db, driver.id, Decimal(100000))
            await db.commit()
        await sql(
            "UPDATE driver_wallets SET available_balance = available_balance + pending_balance, "
            "pending_balance = 0 WHERE driver_id = :d",
            d=made["b"],
        )
        async with SessionFactory() as db:
            await driver_bank.withdraw_to_bank(
                db, await db.get_one(User, made["b"]), Decimal(100000)
            )
        rows = await sql(
            "SELECT id FROM support_tickets WHERE subject_id = :d ORDER BY created_at DESC LIMIT 1",
            d=made["b"],
        )
        return str(rows[0][0])

    ticket = run(prepare())

    async def held(table: str, column: str, key: object, call) -> tuple[str, int]:
        busy = "SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND NOT granted"
        async with SessionFactory() as db:
            await ledger.lock_ledger(db)
            sent = asyncio.create_task(asyncio.to_thread(call))
            for _ in range(100):
                await asyncio.sleep(0.05)
                if (await sql(busy))[0][0]:
                    break
            else:
                return "không chờ khoá sổ", (await sent).status_code
            query = f"SELECT 1 FROM {table} WHERE {column} = :k FOR UPDATE NOWAIT"
            try:
                await db.execute(text(query), {"k": uuid.UUID(str(key))})
                state = "dòng còn trống"
            except DBAPIError:
                state = "đã giữ dòng trước khi chờ khoá sổ"
            await db.rollback()
        return state, (await sent).status_code

    for name, table, column, key, client, path, body in (
        (
            "chi đề xuất",
            "approval_requests",
            "id",
            agreed,
            accountant,
            f"/requests/{agreed}/pay",
            fund,
        ),
        (
            "duyệt kèm chi",
            "approval_requests",
            "id",
            waiting,
            boss,
            f"/requests/{waiting}/approve",
            fund,
        ),
        (
            "thu công nợ",
            "driver_wallets",
            "driver_id",
            made["a"],
            accountant,
            f"{finance}/drivers/{made['a']}/settle",
            {"amount": "1000", "note": "nộp tay"},
        ),
        (
            "đóng tiền về",
            "bank_transfers",
            "id",
            loose,
            accountant,
            f"{finance}/loose-transfers/{loose}/close",
            {"note": "Trả lại rồi", "returned": True},
        ),
        (
            "trả hoa hồng quán",
            "partner_commissions",
            "partner_id",
            made["partner"],
            accountant,
            f"{finance}/partners/{made['partner']}/commission-paid",
            {"amount": "6000"},
        ),
        (
            "trả tiền rút ví",
            "support_tickets",
            "id",
            ticket,
            accountant,
            f"{finance}/payouts/{ticket}/paid",
            {},
        ),
    ):
        state, code = run(
            held(table, column, key, lambda c=client, p=path, b=body: c.post(p, json=b))
        )
        check(
            f"Khoá sổ trước rồi mới khoá dòng: {name}",
            state == "dòng còn trống" and code in (200, 204),
            (state, code),
        )


def old_money() -> None:
    async def replay() -> tuple[list, list]:
        found = text(
            "SELECT e.category, e.occurred_on, e.amount, f.kind, e.source_kind, e.source_id "
            "FROM company_entries e JOIN company_funds f ON f.id = e.fund_id "
            "WHERE e.category IN ('debt_cash_in', 'partner_paid') "
            "ORDER BY e.category, e.occurred_on, e.amount"
        )
        async with SessionFactory() as db:
            await db.execute(
                text(
                    "UPDATE wallet_transactions w SET created_at = e.occurred_on + time '05:00' "
                    "FROM company_entries e WHERE e.source_id = w.id"
                )
            )
            before = [tuple(r) for r in await db.execute(found)]
            await db.execute(
                text(
                    "DELETE FROM company_entries WHERE category IN ('debt_cash_in', 'partner_paid')"
                )
            )
            migration = runpy.run_path("alembic/versions/0047_accounting.py")
            await db.execute(text(migration["OLD_MONEY"]))
            after = [tuple(r) for r in await db.execute(found)]
            await db.rollback()
        return before, after

    before, after = run(replay())
    check("Migration 0047 ghi lại đủ công nợ nộp tay, hoa hồng quán đã trả", before == after, after)


def matched_later(who: dict) -> None:
    accountant = who["accountant"]
    code = "MHTREMAA"

    async def order() -> None:
        async with SessionFactory() as db:
            rider = await db.scalar(select(User.id).where(User.role == UserRole.RIDER).limit(1))
            db.add(RiderOrder(user_id=rider, kind="gift", amount=Decimal(330000), code=code))
            await db.commit()

    run(order())
    ref = f"TRE{uuid.uuid4().hex[:6]}"
    money_in(ref, 340000, "chuyen khoan quen ma")

    def bank_in() -> list[int]:
        found = (
            "SELECT e.amount FROM company_entries e JOIN bank_transfers b ON b.id = e.source_id "
        )
        return [
            int(x[0])
            for x in run(
                sql(found + "WHERE b.provider_ref = :r OR b.content LIKE :c", r=ref, c="%quen ma%")
            )
        ]

    ok(accountant.get("/funds"))
    check("Tiền chưa khớp cũng vào sổ quỹ ngay", bank_in() == [340000], bank_in())
    row = run(sql("SELECT id FROM bank_transfers WHERE provider_ref = :r", r=ref))[0][0]
    ok(accountant.post(f"../finance/loose-transfers/{row}/match", json={"code": code}))
    ok(accountant.get("/funds"))
    check(
        "Khớp muộn và tách phần thừa: sổ quỹ vẫn đúng một lần tiền về",
        bank_in() == [340000],
        bank_in(),
    )
    left = [x for x in ok(accountant.get("/debts"))["we_owe"] if x["kind"] == "loose"]
    check("Phần thừa thành tiền phải trả lại", [x["amount"] for x in left] == ["10000"], left)
    url = f"../finance/loose-transfers/{left[0]['id']}/close"
    keep = {"note": "Khách nói cứ giữ lại"}
    ok(accountant.post(url, json=keep))
    refused("Khoản đã xử lý không xử lý lần hai", accountant.post(url, json=keep))
    today = ledger.today()
    kept = next(
        e
        for e in ok(accountant.get(f"/entries?period={today:%Y-%m}"))
        if e["category"] == "other_income" and e["amount"] == "10000"
    )
    ok(accountant.post(f"/entries/{kept['id']}/void", json={"reason": "Khách đòi lại rồi"}))
    ok(accountant.post(url, json={"note": "Đã chuyển trả khách", "returned": True}))
    back = [
        e
        for e in ok(accountant.get(f"/entries?period={today:%Y-%m}"))
        if e["category"] == "bank_refund" and e["amount"] == "10000"
    ]
    check(
        "Phiếu trả lại tiền ghi nhầm thì sổ cho huỷ",
        kept["can_void"] and [e["can_void"] for e in back] == [True],
        back,
    )
    check(
        "Huỷ rồi xử lý lại được, không còn nợ khách",
        not [x for x in ok(accountant.get("/debts"))["we_owe"] if x["kind"] == "loose"],
    )
    system = next(
        e
        for e in ok(accountant.get(f"/entries?period={today:%Y-%m}"))
        if e["category"] == "bank_in" and e["amount"] == "340000"
    )
    check("Phiếu do hệ thống ghi không hiện nút huỷ", not system["can_void"])
    refused(
        "Phiếu do hệ thống ghi không huỷ tay",
        accountant.post(f"/entries/{system['id']}/void", json={"reason": "Thử huỷ phiếu máy"}),
    )


def corners(who: dict, funds: dict, made: dict, employee: str) -> None:
    boss, accountant = who["super_admin"], who["accountant"]
    today, finance = ledger.today(), "../finance"
    second = accountant.post(
        "/funds", json={"name": "Tài khoản thứ hai", "kind": "bank", "is_default": True}
    )
    defaults = [f["name"] for f in ok(accountant.get("/funds")) if f["is_default"]]
    check(
        "Thêm tài khoản mới và chọn sẵn luôn được",
        second.status_code == 201 and "Tài khoản thứ hai" in defaults and len(defaults) == 2,
        (second.status_code, defaults),
    )
    other = second.json()["id"]

    bills = []
    for way, category in (("payable", "legal"), ("receivable", "other_income")):
        bill = ok(
            accountant.post(
                "/bills",
                json={
                    "direction": way,
                    "counterparty": "Công ty Trả Trước",
                    "description": f"Trả trước {way}",
                    "category": category,
                    "amount": "3000000",
                    "issued_on": "2023-03-05",
                },
            )
        )["id"]
        pay = {"amount": "3000000", "paid_on": "2023-02-10", "fund_id": funds["bank"]}
        ok(accountant.post(f"/bills/{bill}/pay", json=pay))
        bills.append(bill)
    ok(accountant.post("/periods/2023-02/close"))
    paid = [e for e in ok(accountant.get("/entries?period=2023-02")) if e["bill_id"] in bills]
    for e in paid:
        ok(accountant.post(f"/entries/{e['id']}/void", json={"reason": "Trả trước nhầm"}))
    before = run(gaps(month_starts(2023, 2023)))
    for bill in bills:
        ok(accountant.post(f"/bills/{bill}/void", json={"reason": "Hợp đồng không thành"}))
        off = run(gaps(month_starts(2023, 2023)))
        check(
            "Huỷ hoá đơn đã trả trước trong tháng khoá: tháng đó không lệch",
            (len(paid), before, off) == (2, [], []),
            off,
        )

    advance = next(f["id"] for f in ok(accountant.get("/funds")) if f["kind"] == "advance")
    bill = ok(
        accountant.post(
            "/bills",
            json={
                "direction": "receivable",
                "counterparty": "Khách lẻ",
                "description": "Thu bằng quỹ sai",
                "category": "other_income",
                "amount": "50000",
                "issued_on": str(today),
            },
        )
    )["id"]
    pay = {"amount": "50000", "paid_on": str(today), "fund_id": advance}
    refused(
        "Quỹ tạm ứng không nhận tiền hoá đơn", accountant.post(f"/bills/{bill}/pay", json=pay), 400
    )
    settle = f"{finance}/drivers/{made['a']}/settle"
    body = {"amount": "1000", "note": "nộp vào quỹ tạm ứng", "fund_id": advance}
    refused("Quỹ tạm ứng không nhận tiền tài xế nộp", accountant.post(settle, json=body), 400)
    body = {"amount": "1000000000000", "note": "gõ thừa số 0"}
    refused("Tài xế nộp nghìn tỷ là gõ nhầm", accountant.post(settle, json=body), 422)
    for strange in ("NaN", 10**12, 10**30):
        answer = httpx.post(
            f"{company_audit.BASE}/api/v1/public/bank-webhook",
            headers={"Authorization": f"Apikey {BANK_KEY}"},
            json={"id": f"LA{strange}", "transferType": "in", "transferAmount": strange},
        )
        check(
            f"Ngân hàng gửi số tiền {strange} thì bỏ qua, không sập",
            answer.status_code == 200 and not answer.json()["matched"],
            answer.text,
        )

    def month() -> tuple[int, int]:
        rows = read(accountant, "s3b", 2024, month=5)["rows"]
        out = next(r for r in rows if r["text"].startswith("Cộng phát sinh"))
        return int(out["cells"][1] or 0), int(read(accountant, "b02", 2024)["rows"][0]["cells"][0])

    was = month()
    taxed = {"category": "other_income", "occurred_on": "2024-05-20", "fund_id": funds["bank"]}
    ok(
        accountant.post(
            "/entries",
            json=taxed | {"amount": "1100000", "vat_rate": "10", "description": "Cho thuê xe"},
        )
    )
    now = month()
    check(
        "Thu khác có thuế GTGT thì vào thuế đầu ra, doanh thu trừ phần thuế",
        (now[0] - was[0], now[1] - was[1]) == (100_000, 1_000_000),
        (was, now),
    )

    slip = {
        "employee_id": employee,
        "period": f"{today:%Y-%m}",
        "standard_days": "26",
        "work_days": "26",
        "insurance": "0",
        "income_tax": "0",
        "employer_insurance": "0",
        "union_fee": "0",
    }
    seen = ok(accountant.put("/payslips", json=slip))
    ok(accountant.put("/payslips", json=slip | {"allowance": "100000"}))
    pay = {"paid_on": str(today), "net": seen["net"], "fund_id": funds["bank"]}
    refused(
        "Phiếu lương sửa sau khi Boss xem thì không trả theo số cũ",
        boss.post(f"/payslips/{seen['id']}/pay", json=pay),
    )

    day = f"{today:%d/%m/%Y}"
    csv = f"Ngày;Nội dung;Số tiền\n{day};thu bang quy khac;77000\n{day};so kieu Excel;1.5E+07\n{day};kieu ngan;1e5\n"
    sent = accountant.post(
        f"/funds/{other}/statement", files={"file": ("sao-ke.csv", csv.encode(), "text/csv")}
    )
    lines = ok(sent)["lines"]
    check(
        "Số viết kiểu 1.5E+07, 1e5 thì bỏ qua chứ không đọc sai",
        [x["amount"] for x in lines] == ["77000"],
        lines,
    )
    entry = ok(
        accountant.post(
            "/entries",
            json={
                "category": "other_income",
                "amount": "77000",
                "occurred_on": str(today),
                "description": "Thu vào quỹ thứ nhất",
                "fund_id": funds["bank"],
            },
        )
    )["id"]
    line = next(x for x in ok(accountant.get(f"/funds/{other}/bank-lines")))["id"]
    refused(
        "Dòng sao kê không khớp với phiếu của quỹ khác",
        accountant.put(f"/bank-lines/{line}", json={"entry_id": entry}),
    )


def main() -> int:
    who, ids = run(setup())
    accountant = who["accountant"]
    funds = {f["kind"]: f["id"] for f in ok(accountant.get("/funds"))}
    check("Có sẵn bốn quỹ", set(funds) == {"cash", "bank", "escrow", "advance"}, funds)
    check(
        "Năm chưa ai lưu thì ghi rõ chưa hỏi kế toán",
        ok(accountant.get("/tax-years/2022"))["confirmed"] is False,
    )
    person = {
        "full_name": "Nguyễn Văn Mẫu",
        "department": "sales",
        "position": "Kinh doanh",
        "contract_type": "indefinite",
        "start_on": "2021-01-01",
        "base_salary": "3000000",
    }
    employee = ok(accountant.post("/employees", json=person))["id"]
    made = {year: play(year, who, funds, employee) for year in YEARS}
    for nth, year in enumerate(YEARS, 1):
        check_year(year, who, funds, nth)
    check_raw(who)
    off = run(gaps(month_starts(2022, 2025)))
    check("Đầu tháng nào trong 4 năm bảng cân đối cũng không lệch", off == [], off)
    owed = ok(accountant.get("/debts"))
    totals = (owed["total_owed_to_us"], owed["total_we_owe"])
    check("Công nợ hai chiều", totals == ("48624000", "2668000"), totals)
    late = [x["kind"] for x in owed["we_owe"][:4]]
    check("Hoá đơn quá hạn đứng đầu", late == ["bill"] * 4 and owed["we_owe"][0]["overdue"], late)

    closing(who, funds, made)
    limits(who, ids, funds, employee)
    statement(who)
    reclassified(who, funds)
    matched_later(who)
    credit(who)
    locks(who, funds, made[2025])
    corners(who, funds, made[2025], employee)
    old_money()
    for code in ("b01", "b02"):
        first = accountant.get(f"/books/{code}?year=2020")
        check(
            f"{code.upper()} năm đầu tiên 2020 đọc được", first.status_code == 200, first.text[:80]
        )
    end = ledger.today() + timedelta(days=1)
    off = run(gaps([*month_starts(2022, 2025), end]))
    check("Sau mọi thao tác, bảng cân đối vẫn không lệch", off == [], off)
    now = read(accountant, "b01", ledger.today().year)
    check("B01 năm nay không lệch", now["gap"] == "0", now["gap"])
    print(f"  TỔNG: {sum(results)}/{len(results)}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    inner = os.environ.get("BOOKS_INNER")
    sys.exit(main() if inner else outer("books_e2e", "uvicorn", "app.main:app"))
