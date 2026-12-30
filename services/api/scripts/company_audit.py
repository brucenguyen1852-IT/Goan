import asyncio
import os
import secrets
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import func, select

from app import models_registry  # noqa: F401
from app.config import settings
from app.core.constants import DriverApprovalStatus, PartnerType, TripStatus, UserRole
from app.core.security import create_access_token
from app.database import SessionFactory, engine
from app.domains.audit.models import AuditLog
from app.domains.company.files import ROOT
from app.domains.company.ledger import FIRST_DAY
from app.domains.company.service import month_instants, today
from app.domains.iam import service as iam
from app.domains.iam.constants import ROLES
from app.domains.partners.models import Partner
from app.domains.pricing.models import PricingEditor
from app.domains.support.constants import TicketCategory
from app.domains.support.service import create_ticket
from app.domains.trips.models import Trip
from app.domains.users.models import DriverProfile, User

BASE = os.environ.get("GOAN_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
BOOKKEEPERS = {"super_admin", "accountant"}
READ = {
    "report": {"super_admin", "accountant"},
    "entries": {"super_admin", "accountant"},
    "payslips": {"super_admin", "accountant"},
    "employees": {"super_admin", "accountant", "hr"},
    "documents": {"super_admin", "accountant", "hr"},
    "leads": {"super_admin", "sales"},
    "tasks": set(ROLES),
    "trend": {"super_admin", "accountant"},
    "files": set(ROLES),
    "today": set(ROLES),
    "inbox": set(ROLES),
    "nights": {"super_admin"},
    "places": {"super_admin", "accountant", "sales"},
    "profile": set(ROLES),
    "marketing/report": {"super_admin", "sales", "marketing"},
    "marketing/links": {"super_admin", "sales", "marketing"},
    "marketing/notices": {"super_admin", "sales", "marketing"},
    "marketing/campaigns": {"super_admin", "sales", "marketing"},
    "marketing/campaigns/rules": {"super_admin", "sales", "marketing"},
    "marketing/channels": {"super_admin", "sales", "marketing"},
    "marketing/templates": {"super_admin", "sales", "marketing"},
    "../customers": {"super_admin", "call_center", "hr"},
    "funds": BOOKKEEPERS,
    "accounts": BOOKKEEPERS,
    "periods?year=2026": BOOKKEEPERS,
    "periods/2026-01": BOOKKEEPERS,
    "tax-years/2026": BOOKKEEPERS,
    "bills": BOOKKEEPERS,
    "debts": BOOKKEEPERS,
    "books?year=2026": BOOKKEEPERS,
    "books/b02?year=2026": BOOKKEEPERS,
    "books/b02.xlsx?year=2026": BOOKKEEPERS,
    "attendance?start=2026-01-01&end=2026-01-31": {"super_admin", "accountant", "hr"},
    "payroll": BOOKKEEPERS,
    "me": set(ROLES),
    "requests": set(ROLES),
    "invoices": BOOKKEEPERS,
    "invoices/status": BOOKKEEPERS,
    "../approvals": set(ROLES),
}
WRITE = {
    ("POST", "/funds"): BOOKKEEPERS,
    ("PUT", "/funds/{id}"): BOOKKEEPERS,
    ("POST", "/transfers"): BOOKKEEPERS,
    ("POST", "/periods/2020-13/close"): BOOKKEEPERS,
    ("POST", "/periods/2020-13/reopen"): {"super_admin"},
    ("PUT", "/tax-years/2026"): BOOKKEEPERS,
    ("POST", "/bills"): BOOKKEEPERS,
    ("POST", "/bills/{id}/pay"): BOOKKEEPERS,
    ("POST", "/bills/{id}/void"): BOOKKEEPERS,
    ("POST", "/funds/{id}/statement"): BOOKKEEPERS,
    ("PUT", "/bank-lines/{id}"): BOOKKEEPERS,
    ("POST", "/bank-lines/{id}/entry"): BOOKKEEPERS,
    ("PUT", "/attendance"): {"super_admin", "accountant", "hr"},
    ("POST", "/payroll/2020-13/build"): BOOKKEEPERS,
    ("PUT", "/payslips"): BOOKKEEPERS,
    ("POST", "/payslips/preview"): BOOKKEEPERS,
    ("POST", "/payslips/{id}/pay"): {"super_admin"},
    ("DELETE", "/payslips/{id}"): BOOKKEEPERS,
    ("POST", "/requests"): set(ROLES),
    ("POST", "/requests/{id}/approve"): {"super_admin"},
    ("POST", "/requests/{id}/reject"): {"super_admin"},
    ("POST", "/requests/{id}/pay"): BOOKKEEPERS,
    ("POST", "/invoices"): BOOKKEEPERS,
    ("POST", "/invoices/from-commission"): BOOKKEEPERS,
    ("PUT", "/invoices/{id}"): BOOKKEEPERS,
    ("DELETE", "/invoices/{id}"): BOOKKEEPERS,
    ("POST", "/invoices/{id}/fix"): BOOKKEEPERS,
    ("POST", "/invoices/{id}/send"): BOOKKEEPERS,
    ("POST", "/invoices/{id}/check"): BOOKKEEPERS,
    ("POST", "/invoices/{id}/settle"): {"super_admin"},
    ("GET", "/invoices/{id}/pdf"): BOOKKEEPERS,
    ("POST", "../finance/payouts/{id}/paid"): BOOKKEEPERS,
}
results: list[bool] = []


def check(name: str, passed: bool, note: object = "") -> None:
    results.append(passed)
    print(f"[{'OK  ' if passed else 'SAI '}] {name}  {note}")


async def clients() -> dict[str, httpx.Client]:
    out = {}
    async with SessionFactory() as db:
        for role in ROLES:
            staff, _ = await iam.create_staff(
                db,
                email=f"audit-{role}-{secrets.token_hex(4)}@goan.test",
                full_name=f"Rà soát {role}",
                password=secrets.token_urlsafe(16),
                role_codes=[role],
            )
            await db.commit()
            await db.refresh(staff)
            token = create_access_token(
                str(staff.id), "staff", family=secrets.token_hex(8), stamp=iam.session_stamp(staff)
            )
            out[role] = httpx.Client(
                base_url=f"{BASE}/api/v1/ops/company",
                headers={"Authorization": f"Bearer {token}"},
                timeout=20,
            )
    return out


async def people() -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    async with SessionFactory() as db:
        made = [
            User(
                phone=f"+849{secrets.randbelow(10**8):08d}",
                full_name="Khách rà soát",
                role=role,
            )
            for role in (UserRole.RIDER, UserRole.RIDER, UserRole.DRIVER)
        ]
        db.add_all(made)
        await db.flush()
        db.add(
            DriverProfile(
                user_id=made[2].id,
                license_number=secrets.token_hex(6),
                approval_status=DriverApprovalStatus.PENDING,
            )
        )
        db.add(
            Trip(
                rider_id=made[1].id,
                pickup_address="A",
                pickup_lat=16.06,
                pickup_lng=108.22,
                dropoff_address="B",
                dropoff_lat=16.07,
                dropoff_lng=108.23,
                status=TripStatus.MATCHING,
            )
        )
        await db.commit()
        return made[0].id, made[1].id, made[2].id


async def audit_rows(path: str) -> int:
    async with SessionFactory() as db:
        found = await db.scalar(
            select(func.count()).select_from(AuditLog).where(AuditLog.path.endswith(path))
        )
    await engine.dispose()
    return found or 0


async def night_trips() -> None:
    tz = ZoneInfo(settings.LOCAL_TZ)
    morning = datetime.combine(today() - timedelta(days=2), time(6), tzinfo=tz)
    async with SessionFactory() as db:
        rider = User(
            phone=f"+849{secrets.randbelow(10**8):08d}",
            full_name="Khách đi đêm",
            role=UserRole.RIDER,
        )
        place = Partner(
            name=f"Quán {secrets.token_hex(3)}",
            type=PartnerType.RESTAURANT,
            qr_code_token=secrets.token_hex(8),
            scan_count=9,
        )
        db.add_all([rider, place])
        await db.flush()
        for at, status in (
            (morning - timedelta(minutes=1), TripStatus.COMPLETED),
            (morning, TripStatus.RATED),
            (morning + timedelta(minutes=1), TripStatus.CANCELLED_BY_RIDER),
        ):
            db.add(
                Trip(
                    rider_id=rider.id,
                    pickup_address="A",
                    pickup_lat=16.06,
                    pickup_lng=108.22,
                    dropoff_address="B",
                    dropoff_lat=16.07,
                    dropoff_lng=108.23,
                    status=status,
                    completed_at=at,
                    platform_commission=Decimal(30000),
                    discount_amount=Decimal(12000),
                    restaurant_partner_id=place.id,
                )
            )
        await db.commit()
    await engine.dispose()


async def board_rows(boss_id: str, driver: uuid.UUID) -> tuple[str, str]:
    async with SessionFactory() as db:
        db.add(PricingEditor(staff_id=uuid.UUID(boss_id)))
        ticket = await create_ticket(
            db,
            user=await db.get(User, driver),
            subject="Rút tiền ví 500.000đ",
            category=TicketCategory.PAYMENT,
            by_system=True,
        )
        typed = await create_ticket(
            db,
            user=await db.get(User, driver),
            subject="Rút tiền ví 500.000đ",
            category=TicketCategory.PAYMENT,
        )
        await db.commit()
        made = str(ticket.id), str(typed.id)
    await engine.dispose()
    return made


async def prepare():
    made = await clients(), await people()
    await engine.dispose()
    return made


def ledger_rules(who: dict[str, httpx.Client], label: str, day: date, attach) -> None:
    boss, accountant, sales, calls = (
        who[r] for r in ("super_admin", "accountant", "sales", "call_center")
    )

    def code(response: httpx.Response) -> int:
        return response.status_code

    box = accountant.post("/funds", json={"name": label, "kind": "cash"}).json()["id"]
    entry = {
        "occurred_on": str(day),
        "category": "capital",
        "amount": "100000",
        "description": label,
        "fund_id": box,
    }
    accountant.post("/entries", json=entry)
    over = code(accountant.post("/entries", json={**entry, "category": "tech", "amount": "100001"}))
    check("Két không chi quá số đang có", over == 409, over)
    shift = {"from_fund_id": box, "to_fund_id": box, "amount": "1000", "occurred_on": str(day)}
    check(
        "Không chuyển vào chính quỹ đó",
        (got := code(accountant.post("/transfers", json=shift))) == 400,
        got,
    )
    shut = {"name": label, "kind": "cash", "archived": True}
    got = code(accountant.put(f"/funds/{box}", json=shut))
    check("Quỹ còn tiền không ngừng dùng được", got == 409, got)
    for category in ("bank_in", "transfer_out", "bank_refund", "driver_payout"):
        got = code(accountant.post("/entries", json={**entry, "category": category}))
        check(f"Không gõ tay loại {category}", got in (409, 422), got)

    bill = {
        "direction": "payable",
        "counterparty": label,
        "description": "Hoá đơn rà soát",
        "category": "tech",
        "amount": "70000",
        "issued_on": str(day),
    }
    owed = accountant.post("/bills", json=bill).json()["id"]
    pay = {"amount": "40000", "paid_on": str(day), "fund_id": box}
    codes = [code(accountant.post(f"/bills/{owed}/pay", json=pay)) for _ in range(2)]
    check("Trả hoá đơn không quá số còn lại", codes == [200, 409], codes)
    got = code(accountant.post(f"/bills/{owed}/void", json={"reason": "Thử huỷ khi rà soát"}))
    check("Hoá đơn đã trả một phần không huỷ được", got == 409, got)

    today_period = f"{day:%Y-%m}"
    got = code(accountant.post(f"/periods/{today_period}/close"))
    check("Tháng chưa hết không khoá được", got == 409, got)
    month = next(
        p["period"]
        for year in range(FIRST_DAY.year, day.year + 1)
        for p in accountant.get(f"/periods?year={year}").json()
        if not p["closed"]
    )
    got = code(accountant.post(f"/periods/{month}/close"))
    check(f"Khoá tháng mở đầu tiên ({month})", got == 200, got)
    old = {**entry, "occurred_on": f"{month}-15"}
    codes = [
        code(accountant.post("/entries", json=old)),
        code(
            accountant.post(
                "/transfers",
                json={
                    **shift,
                    "occurred_on": f"{month}-15",
                    "to_fund_id": next(
                        f["id"] for f in accountant.get("/funds").json() if f["is_default"]
                    ),
                },
            )
        ),
        code(accountant.post("/bills", json={**bill, "issued_on": f"{month}-15"})),
        code(accountant.post(f"/periods/{month}/close")),
    ]
    check("Tháng đã khoá từ chối mọi khoản mới", codes == [409] * 4, codes)
    why = {"reason": "Mở lại sau khi rà soát"}
    codes = [code(c.post(f"/periods/{month}/reopen", json=why)) for c in (accountant, boss)]
    check("Chỉ Boss mở lại được tháng đã khoá", codes == [403, 200], codes)

    ask = {
        "kind": "expense",
        "reason": label,
        "amount": "5000",
        "payee": "Tiệm in",
        "category": "marketing",
    }
    mine = sales.post("/requests", json=ask).json()["id"]
    paper = attach(sales, "request", mine).json()["id"]
    codes = [
        code(calls.get(f"/requests/{mine}")),
        code(calls.get(f"/files/{paper}/content")),
        code(attach(calls, "request", mine)),
        code(calls.post(f"/requests/{mine}/cancel")),
        code(accountant.get(f"/requests/{mine}")),
    ]
    listed = [r["id"] for url in ("/requests", "../approvals") for r in calls.get(url).json()]
    fine = codes == [404] * 5 and mine not in listed
    check("Đề xuất của người khác không xem, không đụng được", fine, codes)
    go = {"fund_id": box}
    own = boss.post("/requests", json=ask).json()["id"]
    got = code(boss.post(f"/requests/{own}/approve", json=go))
    check("Boss không tự duyệt đề xuất của mình", got == 403, got)
    boss.post(f"/requests/{own}/cancel")
    with ThreadPoolExecutor(5) as pool:
        url = f"/requests/{mine}/approve"
        codes = sorted(pool.map(lambda _: code(boss.post(url, json=go)), range(5)))
    check("Duyệt kèm chi 5 lần cùng lúc chỉ một lần được", codes == [200] + [409] * 4, codes)
    got = accountant.get(f"/requests/{mine}").json()["state"]
    check("Duyệt rồi kế toán thấy đã chi", got == "paid", got)


def main() -> int:
    if settings.ENV != "dev":
        print("Bài này tạo dữ liệu giả, chỉ chạy với ENV=dev")
        return 2
    who, (rider, busy, driver) = asyncio.run(prepare())
    boss, accountant, hr, sales = (who[r] for r in ("super_admin", "accountant", "hr", "sales"))
    day: date = today()
    period = f"{day:%Y-%m}"

    for path, allowed in READ.items():
        url = f"/{path}{'' if '?' in path else f'?period={period}'}"
        got = {r for r, c in who.items() if c.get(url).status_code == 200}
        check(f"GET /{path} chỉ mở cho đúng vai trò", got == allowed, sorted(got ^ allowed))
    for (method, path), allowed in WRITE.items():
        url = path.replace("{id}", str(uuid.uuid4()))
        codes = {r: c.request(method, url, json={}).status_code for r, c in who.items()}
        got = {r for r, code in codes.items() if code != 403}
        fine = got == allowed and all(400 <= code < 500 for code in codes.values())
        check(f"{method} {path} chỉ mở cho đúng vai trò", fine, codes)

    def same_key(call):
        with ThreadPoolExecutor(6) as pool:
            return [r.status_code for r in pool.map(lambda _: call(), range(6))]

    label = f"Rà soát {secrets.token_hex(4)}"
    entry = {
        "occurred_on": str(day),
        "category": "tech",
        "amount": "9000000",
        "description": label,
    }
    key = {"Idempotency-Key": secrets.token_hex(8)}
    codes = same_key(lambda: accountant.post("/entries", json=entry, headers=key))
    rows = [
        e for e in accountant.get(f"/entries?period={period}").json() if e["description"] == label
    ]
    check("Bấm ghi sổ 6 lần cùng lúc chỉ ra một dòng", len(rows) == 1, codes)
    check("Tiền tròn trả về đúng dạng số", rows[0]["amount"] == "9000000", rows[0]["amount"])
    check("Nhân sự không ghi sổ được", hr.post("/entries", json=entry).status_code == 403)

    before = float(boss.get(f"/report?period={period}").json()["profit"])
    capital = {**entry, "category": "capital"}
    accountant.post("/entries", json=capital)
    after = float(boss.get(f"/report?period={period}").json()["profit"])
    check("Vốn góp không tính thành lãi", before == after, after - before)

    person = {
        "full_name": label,
        "department": "call_center",
        "position": "Trực tổng đài",
        "contract_type": "fixed",
        "start_on": f"{period}-01",
    }
    employee = hr.post("/employees", json=person).json()["id"]
    salary = {**person, "base_salary": "9000000"}
    url = f"/employees/{employee}"
    check("Nhân sự không đặt được lương", hr.put(url, json=salary).status_code == 403)
    accountant.put(url, json=salary | {"insurance_salary": "8000000"})
    money = ("base_salary", "insurance_salary")
    hidden = hr.put(url, json=person).json()
    kept = next(p for p in boss.get("/employees").json() if p["id"] == employee)
    check(
        "Nhân sự sửa hồ sơ: không thấy và không làm mất lương",
        [[p[k] for k in money] for p in (hidden, kept)] == [[None, None], ["9000000", "8000000"]],
    )

    slip = accountant.put(
        "/payslips",
        json={
            "employee_id": employee,
            "period": period,
            "standard_days": "26",
            "work_days": "13",
            "allowance": "500000",
            "insurance": "945000",
            "income_tax": "0",
            "deduction": "100000",
            "employer_insurance": "1935000",
            "union_fee": "0",
        },
    ).json()
    check("Tính lương", (slip["gross"], slip["net"]) == ("5000000", "3955000"), slip["net"])

    boss_id = boss.get("../auth/me").json()["id"]
    ticket, typed = asyncio.run(board_rows(boss_id, driver))
    voucher = {"title": f"Voucher {label}", "amount_off": "20000", "total_limit": 50}
    codes = [f"RS{secrets.token_hex(3)}".upper() for _ in range(2)]
    made = [
        c.post("../promotions", json={**voucher, "code": code}).status_code
        for c, code in zip((sales, boss), codes, strict=True)
    ]
    draft = {"name": label, "audience": "all", "title": "Cuối tuần về sớm", "body": "Đặt xe trước."}
    mail = sales.post("/marketing/campaigns", json=draft).json()["id"]
    sales.post(f"/marketing/campaigns/{mail}/submit")

    def waiting(client: httpx.Client) -> dict[str, dict]:
        return {x["id"]: x for x in client.get("/inbox").json()}

    seen = waiting(boss)
    check(
        "Hộp chờ duyệt của Boss gom đủ lương, tin gửi khách, voucher, rút tiền",
        [seen.get(k, {}).get("kind") for k in (slip["id"], mail, codes[0], ticket)]
        == ["payslip", "campaign", "voucher", "payout"]
        and seen[slip["id"]]["amount"] == slip["net"],
        (made, sorted(x["kind"] for x in seen.values())),
    )
    check("Phiếu người dùng tự gõ tiêu đề giống hệt không vào hộp chờ duyệt", typed not in seen)
    check(
        "Voucher tự tạo thì hiện rõ là không tự duyệt được",
        (seen[codes[0]]["blocked"], bool(seen[codes[1]]["blocked"])) == (None, True),
        seen[codes[1]],
    )
    others = {r: waiting(c) for r, c in who.items() if r != "super_admin"}
    check("Người không có quyền duyệt thì hộp trống", not any(others.values()), others)
    terms = seen[codes[0]]["seen"]
    changed = {**voucher, "code": codes[0], "percent_off": 90, "amount_off": None}
    sales.put(f"../promotions/{codes[0]}", json=changed).raise_for_status()
    approve = f"../promotions/{codes[0]}/approve"
    now = waiting(boss)[codes[0]]
    check(
        "Voucher bị sửa sau khi Boss xem thì không duyệt được bản cũ",
        (boss.post(approve, json={"seen": terms}).status_code, "90%" in now["detail"])
        == (409, True),
        now,
    )
    for path, body in (
        (f"/marketing/campaigns/{mail}/reject", {"reason": "Viết ngắn lại giúp anh"}),
        (f"../promotions/{codes[0]}/reject", {"note": "Giảm số lượt xuống 20"}),
    ):
        boss.post(path, json=body).raise_for_status()
    sales.put(f"../promotions/{codes[0]}", json=changed).raise_for_status()
    fresh = {"seen": waiting(boss)[codes[0]]["seen"]}
    code = boss.post(approve, json=fresh).status_code
    check("Xem đúng bản mới thì duyệt được", code == 200, code)
    boss.post(f"../promotions/{codes[0]}/deactivate").raise_for_status()
    ahead = datetime.combine(today() + timedelta(days=1), time(10), ZoneInfo(settings.LOCAL_TZ))
    late = sales.post("/marketing/campaigns", json=draft | {"send_at": ahead.isoformat()}).json()
    shown = sales.post(f"/marketing/campaigns/{late['id']}/submit").json()["updated_at"]
    naive = {"seen": shown.removesuffix("Z")}
    codes_ = [
        boss.post(f"/marketing/campaigns/{late['id']}/approve", json=body).status_code
        for body in ({"seen": "2026-01-01T00:00:00"}, naive)
    ]
    check("Duyệt tin với giờ không kèm múi giờ (SQLite trả vậy)", codes_ == [409, 200], codes_)
    sales.post(f"/marketing/campaigns/{late['id']}/stop").raise_for_status()
    check("Quyết xong thì ra khỏi hộp", not {mail, codes[0]} & set(waiting(boss)))

    def count_nights() -> dict[str, tuple]:
        rows = boss.get("/nights?days=5").json()
        return {n["day"]: (n["trips"], int(n["kept"])) for n in rows}

    old = count_nights()
    asyncio.run(night_trips())
    new = count_nights()
    gained = {d: (new[d][0] - old[d][0], new[d][1] - old[d][1]) for d in new if new[d] != old[d]}
    check(
        "Chuyến 5:59 tính cho đêm trước, 6:00 cho ngày mới, chuyến huỷ không tính",
        gained
        == {str(day - timedelta(days=3)): (1, 18000), str(day - timedelta(days=2)): (1, 18000)},
        gained,
    )
    found = sales.get(f"/places?period={day - timedelta(days=2):%Y-%m}").json()
    check(
        "Quán mang khách về đếm đúng chuyến đã xong",
        any(p["trips"] in (1, 2) and p["scans"] == 9 for p in found),
        found[:3],
    )
    long_ago = sales.get("/places?period=2024-01").json()
    check("Tháng khác thì không đếm chuyến tháng này", long_ago == [], long_ago)

    pay = f"/payslips/{slip['id']}/pay"
    paid = {"paid_on": str(day), "net": slip["net"]}
    check("Kế toán không tự xác nhận trả", accountant.post(pay, json=paid).status_code == 403)
    codes = sorted(same_key(lambda: boss.post(pay, json=paid)))
    check("Trả lương 6 lần cùng lúc chỉ ghi một lần", codes == [200] + [409] * 5, codes)
    check("Trả lương xong thì phiếu ra khỏi hộp chờ duyệt", slip["id"] not in waiting(boss))

    boss.post("/tasks/starter")
    legal = next(t for t in boss.get("/tasks").json()["items"] if t["department"] == "legal")
    grab = {"department": "sales", "title": label}
    code = sales.put(f"/tasks/{legal['id']}", json=grab).status_code
    check("Kinh doanh không sửa được việc của Pháp chế", code == 403, code)

    books = [accountant.post("/entries", json=entry) for _ in range(2)]
    check("Hai khoản khác nhau có hai số phiếu", len({b.json()["voucher_no"] for b in books}) == 2)
    with ThreadPoolExecutor(8) as pool:
        made = list(pool.map(lambda _: accountant.post("/entries", json=entry), range(8)))
    numbers = {m.json().get("voucher_no") for m in made}
    check("Ghi 8 khoản cùng lúc, số phiếu không trùng", len(numbers) == 8 and None not in numbers)

    pdf = b"%PDF-1.4 " + label.encode()

    def attach(client, kind, owner, data=pdf, name="hoa-don.pdf"):
        return client.post(
            "/files",
            data={"owner_kind": kind, "owner_id": owner},
            files={"file": (name, data, "application/pdf")},
        )

    voucher = books[0].json()["id"]
    saved = attach(accountant, "entry", voucher)
    check("Kế toán lưu được PDF chứng từ", saved.status_code == 201, saved.status_code)
    content = f"/files/{saved.json()['id']}/content"
    got = accountant.get(content)
    check(
        "Mở lại đúng từng byte",
        got.content == pdf and got.headers["content-type"] == "application/pdf",
    )
    denied = [c.get(content).status_code for c in (hr, sales, who["call_center"])]
    check("Vai trò khác không mở được chứng từ", denied == [403] * 3, denied)
    code = httpx.get(f"{BASE}/api/v1/ops/company{content}").status_code
    check("Chưa đăng nhập không mở được tệp", code == 401, code)
    code = attach(accountant, "entry", voucher).status_code
    check("Gửi trùng một tệp bị báo", code == 409, code)
    code = attach(accountant, "entry", voucher, b"<html><script>", "gia.pdf").status_code
    check("Tệp giả đuôi PDF bị từ chối", code == 400, code)
    big = b"%PDF-" + b"0" * settings.COMPANY_FILE_MAX_BYTES
    code = attach(accountant, "entry", voucher, big).status_code
    check("Tệp quá lớn bị từ chối", code == 400, code)
    check("Nhân sự không lưu vào hồ sơ lương", attach(hr, "employee", employee).status_code == 403)
    attach(accountant, "employee", employee)
    kinds = {f["owner_kind"] for f in hr.get("/files").json()}
    check("Kho tệp của Nhân sự không lộ chứng từ, hồ sơ lương", not kinds & {"entry", "employee"})
    accountant.delete(f"/files/{saved.json()['id']}")
    check("Tệp đã xoá không mở được nữa", accountant.get(content).status_code == 404)

    link = sales.post(
        "/marketing/links", json={"name": label, "channel": "print", "page": "/bang-gia"}
    ).json()
    browser = {"User-Agent": "Mozilla/5.0 (iPhone)"}
    hop = httpx.get(f"{BASE}/t/l/{link['code']}", headers=browser)
    httpx.get(f"{BASE}/t/l/{link['code']}", headers={"User-Agent": "facebookexternalhit/1.1"})
    now = next(x for x in sales.get("/marketing/links").json() if x["id"] == link["id"])
    check(
        "Link quảng bá đưa về đúng trang, chỉ đếm người thật",
        (hop.headers.get("location"), now["visits"]) == (f"/bang-gia?l={link['code']}", 1),
        now["visits"],
    )
    bad = {"name": label, "channel": "print", "page": "https://example.com"}
    code = sales.post("/marketing/links", json=bad).status_code
    check("Link quảng bá không trỏ ra ngoài được", code == 422, code)

    show = {"title": label, "on_web": True, "on_app": False}
    live = {**show, "starts_on": str(day), "ends_on": str(day)}
    notice = sales.post("/marketing/notices", json=live).json()
    url = f"{BASE}/api/v1/public/site/notice"
    web, app = httpx.get(url).json(), httpx.get(f"{url}?place=app").json()
    check("Tin chỉ hiện ở nơi đã chọn", web["title"] == label and (app or {}).get("title") != label)
    sales.post(f"/marketing/notices/{notice['id']}/stop")
    check("Gỡ tin là hết hiện", (httpx.get(url).json() or {}).get("title") != label)

    ends = [
        sales.post(
            "/marketing/notices",
            json={**live, "starts_on": str(a), "ends_on": str(b), "title": label},
        ).status_code
        for a, b in [(day + timedelta(days=1), day + timedelta(days=2))]
    ]
    check(
        "Tin chưa tới ngày thì chưa hiện",
        ends == [201] and (httpx.get(url).json() or {}).get("title") != label,
        ends,
    )

    start = month_instants("2026-12")[0]
    check(
        "Tháng tính theo giờ Việt Nam",
        start == datetime(2026, 11, 30, 17, tzinfo=timezone.utc),
        start,
    )
    for bad_day in ("1926-05-01", str(day + timedelta(days=1))):
        code = accountant.post("/entries", json={**entry, "occurred_on": bad_day}).status_code
        check(f"Ngày ghi sổ {bad_day} bị từ chối", code == 400, code)

    def spent() -> float:
        return float(boss.get(f"/report?period={period}").json()["profit"])

    before = spent()
    voided = accountant.post(f"/entries/{voucher}/void", json={"reason": "Ghi nhầm khi rà soát"})
    check("Huỷ khoản chi thì lãi tăng lại", spent() - before == 9000000, voided.status_code)
    wage = next(
        e
        for e in boss.get(f"/entries?period={period}").json()
        if e["category"] == "salary" and e["counterparty"] == label
    )
    reason = {"reason": "Trả nhầm khi rà soát"}
    code = accountant.post(f"/entries/{wage['id']}/void", json=reason).status_code
    check("Kế toán không huỷ được khoản lương đã trả", code == 403, code)
    boss.post(f"/entries/{wage['id']}/void", json=reason)
    back = next(p for p in boss.get(f"/payslips?period={period}").json() if p["id"] == slip["id"])
    check("Boss huỷ khoản lương thì phiếu về chưa trả", back["paid_on"] is None)
    early = {"paid_on": str(date.fromisoformat(f"{period}-01") - timedelta(days=1))}
    code = boss.post(pay, json={**paid, **early}).status_code
    check("Không trả lương trước tháng tính lương", code == 409, code)

    calls = who["call_center"]
    ledger_rules(who, label, day, attach)
    api = {"Authorization": f"Bearer {create_access_token(str(rider), 'rider')}"}

    def rider_get() -> int:
        return httpx.get(f"{BASE}/api/v1/rider/trips", headers=api).status_code

    for category in ("payment", "driver_conduct"):
        httpx.post(
            f"{BASE}/api/v1/rider/support/tickets",
            headers=api,
            json={"subject": label, "category": category},
        )
    seen = {
        r: len(who[r].get(f"../customers/{rider}").json()["tickets"]) for r in ("super_admin", "hr")
    }
    check("Nhân sự không thấy phiếu tiền của khách", seen == {"super_admin": 2, "hr": 1}, seen)
    why = {"reason": "Khoá thử khi rà soát"}
    empty = calls.post(f"../customers/{rider}/lock", json={"reason": " " * 12}).status_code
    check("Lý do khoá toàn dấu cách bị từ chối", empty == 422, empty)
    codes = [rider_get(), calls.post(f"../customers/{rider}/lock", json=why).status_code]
    codes.append(rider_get())
    calls.post(f"../customers/{rider}/unlock", json=why)
    codes.append(rider_get())
    check("Khoá khách là chặn ngay, mở lại là dùng được", codes == [200, 204, 403, 200], codes)
    code = calls.post(f"../customers/{busy}/lock", json=why).status_code
    check("Không khoá khách đang có chuyến", code == 409, code)

    kept = attach(boss, "driver", str(driver)).json()["id"]
    on_disk = list((ROOT / "driver").rglob(f"{uuid.UUID(kept).hex}.*"))
    code = boss.post(f"../users/{driver}/erase", json=why).status_code
    gone = boss.get(f"/files/{kept}/content").status_code
    again = attach(boss, "driver", str(driver)).status_code
    check(
        "Xoá tài xế là xoá cả tệp, không gắn lại được",
        (code, gone, again, len(on_disk), list((ROOT / "driver").rglob(f"{uuid.UUID(kept).hex}.*")))
        == (204, 404, 404, 1, []),
        (code, gone, again, len(on_disk)),
    )

    form = {
        "venue": f"{label}\x00",
        "kind": "gara",
        "address": "12 Bạch Đằng",
        "contact": "Anh Nam",
        "phone": "0905123456",
    }
    code = httpx.post(f"{BASE}/api/v1/public/site/partner-lead", json=form).status_code
    if code == 429:
        print("  Phiếu website đã đủ 5 lần trong giờ này, chạy lại trên Redis trống")
    stored = [x for x in sales.get("/leads").json() if label in x["name"]]
    check(
        "Phiếu quán trên website vào Đang chào mời",
        len(stored) == 1 and stored[0]["source"] == "site",
        code,
    )
    place = {"kind": "garage", "name": f"Gara {label}"}
    lead = sales.post("/leads", json=place).json()
    path, seen = f"/leads/{lead['id']}", {"seen": lead["updated_at"]}
    codes = [
        sales.put(path, json={**place, **seen, "stage": stage}).status_code
        for stage in ("won", "contacted")
    ]
    kept = next(x["stage"] for x in sales.get("/leads").json() if x["id"] == lead["id"])
    check("Hai người cùng sửa một nơi thì người sau phải xem lại", codes == [200, 409], codes)
    check("Bản của người sửa trước còn nguyên", kept == "won", kept)
    odd = [
        httpx.get(f"{BASE}/t/l/%00").status_code,
        boss.get("/files?q=%00").status_code,
        boss.get("../customers?q=%00").status_code,
    ]
    logged = {}
    deep = '{"a":' * 3000 + "1" + "}" * 3000
    for name, extra in (
        ("NaN", "NaN"),
        ("rỗng", '"\\u0000"'),
        ("vỡ", '"\\ud800"'),
        ("vô cực", "1e999"),
        ("lồng sâu", deep),
    ):
        spare = accountant.post("/entries", json=entry).json()["id"]
        path = f"/entries/{spare}/void"
        raw = f'{{"reason": "Rà soát\\u0000 nhật ký", "x": {extra}}}'
        sent = accountant.post(path, content=raw, headers={"Content-Type": "application/json"})
        logged[name] = (sent.status_code, asyncio.run(audit_rows(path)))
    check(
        "Thao tác nào cũng để lại nhật ký",
        all(rows == 1 for _, rows in logged.values()),
        logged,
    )
    spare = accountant.post("/entries", json=entry).json()["id"]
    path = f"/entries/{spare}/void"
    far = accountant.post(path, json=reason, headers={"X-Forwarded-For": "1" * 500}).status_code
    rows = asyncio.run(audit_rows(path))
    check("Địa chỉ IP dài bất thường vẫn có nhật ký", (far, rows) == (200, 1), (far, rows))
    code = sales.post(f"../promotions/{'%20' * 120}ABC/deactivate").status_code
    check("Mã voucher chèn dấu cách bị từ chối", code == 422, code)
    check("Ký tự rỗng không làm máy chủ lỗi", max(odd) < 500, odd)

    print(f"  TỔNG: {sum(results)}/{len(results)}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
