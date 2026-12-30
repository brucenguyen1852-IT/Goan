import os
import runpy
import secrets
import sys
import tempfile
import uuid
from calendar import monthrange
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import httpx
import uvicorn

from app.domains.company import payroll_rules
from app.domains.company.models import Employee
from app.domains.iam.constants import ROLES
from scripts.books_e2e import ok, outer, refused, run, setup, sql
from scripts.company_audit import check, results

CLOCK = "PAYROLL_CLOCK"
NUMBERS = ("insurance", "income_tax", "employer_insurance", "union_fee", "net")
JAN, FEB = "2027-01", "2027-02"
FULL = {"standard_days": "24", "work_days": "24"}
TYPED_ZERO = dict.fromkeys(NUMBERS[:4], "0")
RELIEF = 15_500_000

TAX_EDGES = (
    (0, "0"),
    (9_999_980, "499999"),
    (9_999_999, "500000"),
    (10_000_000, "500000"),
    (10_000_001, "500000"),
    (10_000_010, "500001"),
    (29_999_990, "2499999"),
    (29_999_999, "2500000"),
    (30_000_000, "2500000"),
    (30_000_001, "2500000"),
    (30_000_010, "2500002"),
    (45_000_000, "5500000"),
    (59_999_990, "8499998"),
    (59_999_999, "8500000"),
    (60_000_000, "8500000"),
    (60_000_001, "8500000"),
    (60_000_010, "8500003"),
    (99_999_990, "20499997"),
    (99_999_999, "20500000"),
    (100_000_000, "20500000"),
    (100_000_001, "20500000"),
    (100_000_010, "20500004"),
    (200_000_000, "55500000"),
)

PROBATION = {"contract_type": "probation"}
PART = {"contract_type": "part_time"}
SHORT = {"contract_type": "fixed", "start_on": "2027-02-01"}
CASES = (
    (
        "10 triệu, tháng 1: tai nạn lao động 0,5%",
        10_000_000,
        {},
        JAN,
        {},
        ("1050000", "0", "2150000", "200000", "8950000"),
        "progressive",
    ),
    (
        "10 triệu, tháng 2: tai nạn lao động 0,3%",
        10_000_000,
        {},
        FEB,
        {},
        ("1050000", "0", "2130000", "200000", "8950000"),
        "progressive",
    ),
    (
        "30 triệu",
        30_000_000,
        {},
        FEB,
        {},
        ("3150000", "635000", "6390000", "600000", "26215000"),
        "progressive",
    ),
    (
        "30 triệu, một người phụ thuộc",
        30_000_000,
        {"dependants": 1},
        FEB,
        {},
        ("3150000", "257500", "6390000", "600000", "26592500"),
        "progressive",
    ),
    (
        "25 triệu, bảo hiểm gõ tay 2 triệu",
        25_000_000,
        {},
        FEB,
        {"insurance": "2000000"},
        ("2000000", "375000", "5325000", "500000", "22625000"),
        "progressive",
    ),
    (
        "25 triệu, bảo hiểm gõ tay 1,5 triệu, một người phụ thuộc",
        25_000_000,
        {"dependants": 1},
        FEB,
        {"insurance": "1500000"},
        ("1500000", "90000", "5325000", "500000", "23410000"),
        "progressive",
    ),
    (
        "Đúng trần 50,6 triệu",
        50_600_000,
        {},
        FEB,
        {},
        ("5313000", "2478700", "10777800", "1012000", "42808300"),
        "progressive",
    ),
    (
        "60 triệu: BHXH, BHYT dừng ở trần, BHTN thì chưa",
        60_000_000,
        {},
        FEB,
        {},
        ("5407000", "4318600", "10871800", "1012000", "50274400"),
        "progressive",
    ),
    (
        "60 triệu, tháng 1",
        60_000_000,
        {},
        JAN,
        {},
        ("5407000", "4318600", "10973000", "1012000", "50274400"),
        "progressive",
    ),
    (
        "150 triệu: BHTN dừng ở trần 101,6 triệu",
        150_000_000,
        {},
        FEB,
        {},
        ("5823000", "30536950", "11287800", "1012000", "113640050"),
        "progressive",
    ),
    (
        "4 triệu: đóng theo lương tối thiểu vùng II",
        4_000_000,
        {},
        FEB,
        {},
        ("533400", "0", "1082040", "101600", "3466600"),
        "progressive",
    ),
    (
        "4 triệu, tháng 1",
        4_000_000,
        {},
        JAN,
        {},
        ("533400", "0", "1092200", "101600", "3466600"),
        "progressive",
    ),
    (
        "Đúng mức tối thiểu 5.080.000đ",
        5_080_000,
        {},
        FEB,
        {},
        ("533400", "0", "1082040", "101600", "4546600"),
        "progressive",
    ),
    (
        "Lương đóng bảo hiểm 6 triệu, lương 20 triệu",
        20_000_000,
        {"insurance_salary": "6000000"},
        FEB,
        {},
        ("630000", "193500", "1278000", "120000", "19176500"),
        "progressive",
    ),
    (
        "Hưởng lương hưu: không đóng, thuế vẫn luỹ tiến",
        30_000_000,
        {"insurance_exempt": "pension"},
        FEB,
        {},
        ("0", "950000", "0", "0", "29050000"),
        "progressive",
    ),
    (
        "Đóng nơi khác: công ty vẫn đóng tai nạn lao động",
        30_000_000,
        {"insurance_exempt": "elsewhere"},
        FEB,
        {},
        ("0", "950000", "90000", "0", "29050000"),
        "progressive",
    ),
    (
        "Đóng nơi khác, tháng 1: 0,5%",
        10_000_000,
        {"insurance_exempt": "elsewhere"},
        JAN,
        {},
        ("0", "0", "50000", "0", "10000000"),
        "progressive",
    ),
    (
        "Đã nghỉ việc trước ngày trả: 10% trên lương chưa trừ bảo hiểm",
        26_000_000,
        {"left_on": "2027-02-28"},
        FEB,
        {},
        ("2730000", "2600000", "5538000", "520000", "20670000"),
        "flat",
    ),
    (
        "Đã nghỉ việc: cam kết 08 cũ không miễn",
        26_000_000,
        {"left_on": "2027-02-28", "tax_commitment": True},
        FEB,
        {},
        ("2730000", "2600000", "5538000", "520000", "20670000"),
        "flat",
    ),
    (
        "Đã nghỉ việc, trả dưới 5 triệu",
        4_900_000,
        {"left_on": "2027-02-28", "insurance_exempt": "elsewhere"},
        FEB,
        {},
        ("0", "0", "15240", "0", "4900000"),
        "none",
    ),
    (
        "Cam kết 08 không miễn thuế cho hợp đồng dài",
        30_000_000,
        {"tax_commitment": True},
        FEB,
        {},
        ("3150000", "635000", "6390000", "600000", "26215000"),
        "progressive",
    ),
    (
        "Tiền miễn thuế vào tổng, không vào thuế",
        30_000_000,
        {},
        FEB,
        {"exempt_pay": "5000000"},
        ("3150000", "635000", "6390000", "600000", "31215000"),
        "progressive",
    ),
    (
        "Phụ cấp có tính thuế, không vào bảo hiểm",
        30_000_000,
        {},
        FEB,
        {"allowance": "5000000"},
        ("3150000", "1135000", "6390000", "600000", "30715000"),
        "progressive",
    ),
    (
        "Khoản trừ không giảm thuế",
        30_000_000,
        {},
        FEB,
        {"deduction": "1000000"},
        ("3150000", "635000", "6390000", "600000", "25215000"),
        "progressive",
    ),
    (
        "Thử việc 8 triệu: 10%, không bảo hiểm",
        8_000_000,
        PROBATION,
        FEB,
        {},
        ("0", "800000", "0", "0", "7200000"),
        "flat",
    ),
    (
        "Thử việc đúng 5 triệu",
        5_000_000,
        PROBATION,
        FEB,
        {},
        ("0", "500000", "0", "0", "4500000"),
        "flat",
    ),
    ("Thử việc 4.999.999đ", 4_999_999, PROBATION, FEB, {}, ("0", "0", "0", "0", "4999999"), "none"),
    (
        "Thử việc: phụ cấp đẩy lên đủ 5 triệu",
        4_000_000,
        PROBATION,
        FEB,
        {"allowance": "1000000"},
        ("0", "500000", "0", "0", "4500000"),
        "flat",
    ),
    (
        "Thử việc: tiền miễn thuế không tính vào ngưỡng 5 triệu",
        4_500_000,
        PROBATION,
        FEB,
        {"exempt_pay": "1000000"},
        ("0", "0", "0", "0", "5500000"),
        "none",
    ),
    (
        "Thử việc có cam kết 08",
        8_000_000,
        PROBATION | {"tax_commitment": True},
        FEB,
        {},
        ("0", "0", "0", "0", "8000000"),
        "commitment",
    ),
    (
        "Hợp đồng dịch vụ 7 triệu",
        7_000_000,
        {"contract_type": "service"},
        FEB,
        {},
        ("0", "700000", "0", "0", "6300000"),
        "flat",
    ),
    (
        "Bán thời gian đúng mức tham chiếu",
        2_530_000,
        PART,
        FEB,
        {},
        ("265650", "0", "538890", "50600", "2264350"),
        "progressive",
    ),
    (
        "Bán thời gian dưới mức tham chiếu 1 đồng",
        2_529_999,
        PART,
        FEB,
        {},
        ("0", "0", "0", "0", "2529999"),
        "progressive",
    ),
    (
        "Hợp đồng 27 ngày: dưới 1 tháng",
        10_000_000,
        SHORT | {"contract_ends_on": "2027-02-27"},
        FEB,
        {},
        ("0", "1000000", "0", "0", "9000000"),
        "flat",
    ),
    (
        "Hợp đồng tròn 1 tháng: có bảo hiểm, thuế 10%",
        10_000_000,
        SHORT | {"contract_ends_on": "2027-02-28"},
        FEB,
        {},
        ("1050000", "1000000", "2130000", "200000", "7950000"),
        "flat",
    ),
    (
        "Bán thời gian dưới 1 tháng không đóng",
        6_000_000,
        SHORT | PART | {"contract_ends_on": "2027-02-27"},
        FEB,
        {},
        ("0", "600000", "0", "0", "5400000"),
        "flat",
    ),
    (
        "Hợp đồng thiếu 1 ngày mới đủ 3 tháng",
        10_000_000,
        SHORT | {"contract_ends_on": "2027-04-29"},
        FEB,
        {},
        ("1050000", "1000000", "2130000", "200000", "7950000"),
        "flat",
    ),
    (
        "Hợp đồng tròn 3 tháng: luỹ tiến",
        10_000_000,
        SHORT | {"contract_ends_on": "2027-04-30"},
        FEB,
        {},
        ("1050000", "0", "2130000", "200000", "8950000"),
        "progressive",
    ),
    (
        "Hợp đồng ghi hạn năm 9999",
        10_000_000,
        SHORT | {"contract_ends_on": "9999-12-31"},
        FEB,
        {},
        ("1050000", "0", "2130000", "200000", "8950000"),
        "progressive",
    ),
    (
        "Tháng cuối ngắn: 31/01 tới 28/02 là 1 tháng",
        10_000_000,
        {"contract_type": "fixed", "start_on": "2027-01-31", "contract_ends_on": "2027-02-28"},
        FEB,
        {},
        ("1050000", "1000000", "2130000", "200000", "7950000"),
        "flat",
    ),
    (
        "Không lương 13 ngày vẫn đóng",
        10_000_000,
        {},
        FEB,
        {"work_days": "11"},
        ("1050000", "0", "2130000", "200000", "3533333"),
        "progressive",
    ),
    (
        "Không lương 13,5 ngày vẫn đóng",
        10_000_000,
        {},
        FEB,
        {"work_days": "10.5"},
        ("1050000", "0", "2130000", "200000", "3325000"),
        "progressive",
    ),
    (
        "Không lương 14 ngày thì thôi",
        10_000_000,
        {},
        FEB,
        {"work_days": "10"},
        ("0", "0", "0", "0", "4166667"),
        "progressive",
    ),
    (
        "Bán thời gian không lương 14 ngày: chỉ thôi BHTN",
        6_000_000,
        PART,
        FEB,
        {"work_days": "10"},
        ("570000", "0", "1218000", "120000", "1930000"),
        "progressive",
    ),
)


def serve() -> None:
    from app.domains.company import ledger
    from app.main import app

    real, clock = ledger.today, Path(os.environ[CLOCK])
    for module in list(sys.modules.values()):
        if getattr(module, "today", None) is real:
            module.today = lambda: date.fromisoformat(clock.read_text())
    uvicorn.run(app, port=int(sys.argv[-1]))


def set_day(day: str) -> None:
    Path(os.environ[CLOCK]).write_text(day)


def hire(client: httpx.Client, name: str, salary: int | None, **extra) -> str:
    body = {
        "full_name": name,
        "department": "sales",
        "position": "Kinh doanh",
        "contract_type": "indefinite",
        "start_on": "2027-01-01",
    }
    if salary is not None:
        body["base_salary"] = str(salary)
    return ok(client.post("/employees", json=body | extra))["id"]


def edit(client: httpx.Client, person: str, **extra) -> httpx.Response:
    now = next(p for p in ok(client.get("/employees?include_left=true")) if p["id"] == person)
    keep = ("full_name", "department", "position", "contract_type", "start_on", "left_on")
    return client.put(f"/employees/{person}", json={k: now[k] for k in keep} | extra)


def mark(
    person: str, day: str, worked: str | None = "1", leave: str | None = None, **extra
) -> dict:
    return {"employee_id": person, "day": day, "worked": worked, "leave": leave} | extra


def fill(client: httpx.Client, person: str, period: str, first: int = 1, off: str = "6") -> None:
    year, month = map(int, period.split("-"))
    days = [date(year, month, d) for d in range(first, monthrange(year, month)[1] + 1)]
    marks = [mark(person, str(d)) for d in days if str(d.weekday()) not in off]
    ok(client.put("/attendance", json={"marks": marks}))


def rows(client: httpx.Client, period: str) -> dict[str, dict]:
    return {r["employee_id"]: r for r in ok(client.get(f"/payroll?period={period}"))["rows"]}


def message(response: httpx.Response) -> str:
    return response.json()["error"]["message"]


def at_once(times: int, call) -> list[httpx.Response]:
    with ThreadPoolExecutor(times) as pool:
        return list(pool.map(lambda _: call(), range(times)))


def rules(accountant: httpx.Client) -> None:
    person = hire(accountant, "Nấc thuế", 10_000_000)
    base = FULL | {"employee_id": person, "period": FEB, "insurance": "0"}
    for income, tax in TAX_EDGES:
        body = base | {"allowance": str(RELIEF - 10_000_000 + income)}
        got = ok(accountant.post("/payslips/preview", json=body))
        fine = (got["income_tax"], got["calc"]["taxable"]) == (tax, str(income))
        check(f"Thu nhập tính thuế {income:,} thì thuế {tax}", fine, got["income_tax"])
    calcs = {}
    for name, salary, extra, period, typed, numbers, way in CASES:
        person = hire(accountant, name, salary, **extra)
        body = FULL | {"employee_id": person, "period": period} | typed
        got = ok(accountant.post("/payslips/preview", json=body))
        calcs[name] = got["calc"]
        found = tuple(got[k] for k in NUMBERS)
        check(name, (found, got["calc"]["tax"]) == (numbers, way), (found, got["calc"]["tax"]))
    lines = [
        (x["code"], x["rate"], x["amount"], x["payer"])
        for x in calcs["10 triệu, tháng 2: tai nạn lao động 0,3%"]["lines"]
    ]
    check(
        "Bảng kê từng khoản đóng",
        lines
        == [
            ("bhxh", "8", "800000", "worker"),
            ("bhyt", "1.5", "150000", "worker"),
            ("bhtn", "1", "100000", "worker"),
            ("bhxh", "17", "1700000", "company"),
            ("tnld", "0.3", "30000", "company"),
            ("bhyt", "3", "300000", "company"),
            ("bhtn", "1", "100000", "company"),
            ("union", "2", "200000", "company"),
        ],
        lines,
    )
    bases = {
        k: (c["rates_from"], c["insured"], c["base"], c["bhtn_base"]) for k, c in calcs.items()
    }
    for name, want in (
        ("60 triệu, tháng 1", ("2027-01-01", True, "50600000", "60000000")),
        ("150 triệu: BHTN dừng ở trần 101,6 triệu", ("2027-02-01", True, "50600000", "101600000")),
        ("4 triệu: đóng theo lương tối thiểu vùng II", ("2027-02-01", True, "5080000", "5080000")),
        ("Thử việc 8 triệu: 10%, không bảo hiểm", ("2027-02-01", False, "0", "0")),
        ("Bán thời gian không lương 14 ngày: chỉ thôi BHTN", ("2027-02-01", True, "6000000", "0")),
    ):
        check(f"Mức đóng: {name}", bases[name] == want, bases[name])
    for name, words in (
        ("60 triệu, tháng 1", ["trần 50.600.000đ"]),
        ("4 triệu, tháng 1", ["vùng II 5.080.000đ"]),
        ("Thử việc đúng 5 triệu", ["Hợp đồng thử việc nên không đóng bảo hiểm"]),
        ("Không lương 14 ngày thì thôi", ["14 ngày không lương"]),
        ("Hưởng lương hưu: không đóng, thuế vẫn luỹ tiến", ["khoảng 6.390.000đ một tháng"]),
        ("Đóng nơi khác, tháng 1: 0,5%", ["công ty khác"]),
        ("Đã nghỉ việc trước ngày trả: 10% trên lương chưa trừ bảo hiểm", ["Trả sau ngày nghỉ"]),
        ("Đúng mức tối thiểu 5.080.000đ", []),
        ("Đúng trần 50,6 triệu", []),
    ):
        notes = calcs[name]["notes"]
        fine = len(notes) == len(words) and all(w in n for w, n in zip(words, notes, strict=True))
        check(f"Lời giải thích: {name}", fine, notes)
    saved = run(sql("SELECT count(*) FROM payslips"))[0][0]
    check("Tính thử không lưu gì", saved == 0, saved)
    run(sql("DELETE FROM employees"))


def blank_days(client: httpx.Client) -> dict:
    found = [x for x in ok(client.get("/today")) if x["code"] == "attendance"]
    return found[0] if found else {}


def january(who: dict, ids: dict) -> dict[str, str]:
    boss, accountant, hr = (who[r] for r in ("super_admin", "accountant", "hr"))
    set_day("2027-01-20")
    team = {
        "an": hire(accountant, "An", 10_000_000, staff_id=str(ids["hr"]), start_on="2026-05-01"),
        "binh": hire(accountant, "Bình", 10_000_000),
        "chi": hire(accountant, "Chi", 30_000_000, staff_id=str(ids["sales"])),
        "dung": hire(accountant, "Dũng", 13_000_000, start_on="2027-01-18"),
        "duc": hire(accountant, "Đức", 13_000_000, start_on="2027-01-16"),
        "em": hire(accountant, "Em", None),
        "phu": hire(accountant, "Phú", 10_000_000, work_week="1111100"),
    }
    an = team["an"]
    got = blank_days(hr)
    want = (82, "/payroll?xem=cong&tuan=2027-01-01")
    check("Nhắc đủ ngày công tháng này chưa chấm", (got["count"], got["to"]) == want, got)
    check("Kinh doanh không thấy lời nhắc chấm công", not blank_days(who["sales"]))
    set_day("2027-01-01")
    check("Ngày đầu tháng nhắc tháng trước", blank_days(hr).get("count") == 27, blank_days(hr))
    set_day("2027-01-20")

    def put(*marks: dict, client: httpx.Client = hr) -> httpx.Response:
        return client.put("/attendance", json={"marks": list(marks)})

    refused("Chưa tới ngày thì không chấm đi làm", put(mark(an, "2027-01-21")), 400)
    refused(
        "Nửa ngày đi làm ở tương lai cũng không", put(mark(an, "2027-01-21", "0.5", "paid")), 400
    )
    ok(put(mark(an, "2027-01-21", "0", "holiday")))
    bad = put(mark(an, "2027-01-19"), mark(team["dung"], "2027-01-17"))
    refused("Trước ngày vào làm thì không chấm được", bad)
    fine = all(x in message(bad) for x in ("Dũng", "17/01/2027"))
    check("Báo lỗi gọi đúng tên và ngày", fine, message(bad))
    bad = put(mark(an, "2027-01-19"), mark(an, "2027-01-19", "0", "sick"))
    refused("Một ô gửi hai lần", bad, 400)
    check("Ô trùng gọi đúng tên và ngày", "19/01/2027 của An" in message(bad), message(bad))
    for name, body in (
        ("Làm cả ngày thì không kèm loại nghỉ", mark(an, "2027-01-19", "1", "paid")),
        ("Nửa ngày phải có loại nghỉ", mark(an, "2027-01-19", "0.5")),
        ("Không nhận một phần tư ngày", mark(an, "2027-01-19", "0.25", "paid")),
        ("Xoá ô thì không kèm loại nghỉ", mark(an, "2027-01-19", None, "paid")),
    ):
        refused(name, put(body), 422)
    refused("Quá 400 ô một lượt", put(*[mark(an, "2027-01-19")] * 401), 422)
    unknown = put(mark(an, "2027-01-19"), mark(str(uuid.uuid4()), "2027-01-19"))
    refused("Nhân viên không có thật", unknown, 404)
    view = "/attendance?start=2027-01-01&end=2027-01-31"
    found = {p["id"]: p for p in ok(hr.get(view))["people"]}
    kept = [(m["day"], m["worked"], m["leave"]) for m in found[an]["marks"]]
    check("Một ô sai thì không ô nào được lưu", kept == [("2027-01-21", "0", "holiday")], kept)
    check("Đủ người làm việc trong tháng", set(found) == set(team.values()), len(found))
    early = ok(hr.get("/attendance?start=2026-12-01&end=2026-12-31"))["people"]
    check("Người chưa vào làm thì không có trong bảng", [p["full_name"] for p in early] == ["An"])
    ok(hr.get("/attendance?start=2027-01-01&end=2027-02-11"))
    for name, dates in (
        ("43 ngày", ("2027-01-01", "2027-02-12")),
        ("Ngược", ("2027-01-02", JAN + "-01")),
    ):
        refused(
            f"Khoảng ngày sai: {name}", hr.get("/attendance?start={}&end={}".format(*dates)), 400
        )
    now = rows(accountant, JAN)
    check("Đếm ngày đã qua chưa chấm", now[an]["unmarked"] == 17, now[an]["unmarked"])
    check(
        "Ngày công chuẩn của tuần sáu và tuần năm buổi",
        (now[an]["standard_days"], now[team["phu"]]["standard_days"]) == ("26.0", "21.0"),
    )
    built = ok(accountant.post(f"/payroll/{JAN}/build"))
    check("Chưa hết tháng thì không lập phiếu ai", (built["made"], len(built["skipped"])) == (0, 7))

    set_day("2027-02-10")
    for name in ("an", "binh", "chi"):
        fill(hr, team[name], JAN)
    fill(hr, team["dung"], JAN, 18)
    fill(hr, team["duc"], JAN, 16)
    ok(
        put(
            mark(an, "2027-01-01", "0", "holiday"),
            mark(an, "2027-01-05", "0.5", "paid", note="  Sáng đi khám "),
            mark(an, "2027-01-06", "0", "sick"),
            mark(an, "2027-01-07", "0.5", "unpaid"),
            mark(an, "2027-01-08", "0", "paid"),
            mark(team["binh"], "2027-01-10"),
            mark(team["binh"], "2027-01-11", "0.5", "unpaid"),
        )
    )
    fill(hr, team["phu"], JAN, 5, "56")
    now = rows(accountant, JAN)
    days = {k: (now[v]["paid_days"], now[v]["unmarked"]) for k, v in team.items()}
    check(
        "Lễ, phép có lương; ốm, không lương thì không; làm chủ nhật bù được",
        days
        == {
            "an": ("24.5", 0),
            "binh": ("26.0", 0),
            "chi": ("26.0", 0),
            "dung": ("12.0", 0),
            "duc": ("13.0", 0),
            "em": ("0.0", 26),
            "phu": ("19.0", 2),
        },
        days,
    )
    half = {"employee_id": team["phu"], "period": JAN}
    notes = ok(accountant.post("/payslips/preview", json=half))["calc"]["notes"]
    check("Tính thử khi thiếu công thì nói rõ", ["Còn 2 ngày" in n for n in notes] == [True], notes)
    built = ok(accountant.post(f"/payroll/{JAN}/build"))
    why = {x["full_name"]: x["why"] for x in built["skipped"]}
    check(
        "Lập phiếu cả tháng, bỏ người thiếu lương hoặc thiếu công",
        built["made"] == 5
        and set(why) == {"Em", "Phú"}
        and "2 ngày" in why["Phú"]
        and "chưa có mức lương" in why["Em"],
        built,
    )
    again = ok(accountant.post(f"/payroll/{JAN}/build"))
    check("Bấm lập lần nữa không đổi gì", (again["made"], again["updated"]) == (0, 0), again)
    slips = {k: rows(accountant, JAN)[v]["slip"] for k, v in team.items()}
    want = {
        "an": ("9423077", "1050000", "0", "2150000", "200000", "8373077"),
        "binh": ("10000000", "1050000", "0", "2150000", "200000", "8950000"),
        "chi": ("30000000", "3150000", "635000", "6450000", "600000", "26215000"),
        "dung": ("6000000", "0", "0", "0", "0", "6000000"),
        "duc": ("6500000", "1365000", "0", "2795000", "260000", "5135000"),
    }
    for name, numbers in want.items():
        got = tuple(slips[name][k] for k in ("gross", *NUMBERS))
        check(f"Phiếu máy tính của {name}", (got, slips[name]["manual"]) == (numbers, []), got)
    totals = ok(accountant.get(f"/payroll?period={JAN}"))["totals"]
    check(
        "Dòng tổng",
        totals
        == {
            "gross": "61923077",
            "net": "54673077",
            "insurance": "6615000",
            "income_tax": "635000",
            "employer_insurance": "13545000",
            "union_fee": "1260000",
        },
        totals,
    )
    typed(who, team, slips, put)
    return team


def typed(who: dict, team: dict[str, str], slips: dict, put) -> None:
    boss, accountant, hr, sales = (who[r] for r in ("super_admin", "accountant", "hr", "sales"))
    binh, chi = team["binh"], team["chi"]
    body = {
        "employee_id": binh,
        "period": JAN,
        "insurance": "1000000",
        "union_fee": "200000",
        "allowance": "300000",
        "exempt_pay": "400000",
        "deduction": "50000",
        "note": "Thưởng nóng",
    }
    saved = ok(accountant.put("/payslips", json=body))
    check(
        "Số gõ tay được nhớ, kể cả khi bằng số máy",
        (saved["net"], set(saved["manual"])) == ("9650000", {"insurance", "union_fee"}),
        (saved["net"], saved["manual"]),
    )
    ok(put(mark(binh, "2027-01-10", None)))
    check("Đổi công thì phiếu thành cũ", rows(accountant, JAN)[binh]["stale"] is True)
    built = ok(accountant.post(f"/payroll/{JAN}/build"))
    now = rows(accountant, JAN)[binh]
    kept = [
        now["slip"][k]
        for k in ("insurance", "union_fee", "allowance", "exempt_pay", "deduction", "note")
    ]
    check(
        "Tính lại: công mới, số gõ tay và phụ cấp giữ nguyên",
        (built["updated"], now["stale"], now["slip"]["work_days"], now["slip"]["net"], kept)
        == (
            1,
            False,
            "25.5",
            "9457692",
            ["1000000", "200000", "300000", "400000", "50000", "Thưởng nóng"],
        ),
        now["slip"],
    )

    paid = {"paid_on": "2027-02-10", "net": "9457692"}
    ok(boss.post(f"/payslips/{now['slip']['id']}/pay", json=paid))
    slip = slips["chi"]
    pay = {"paid_on": "2027-02-10", "net": slip["net"]}
    ok(edit(accountant, chi, dependants=1, terms_from=JAN))
    old = boss.post(f"/payslips/{slip['id']}/pay", json=pay)
    refused("Phiếu cũ thì không trả được", old)
    check("Từ chối gọi đúng tên", "Chi" in message(old), message(old))
    hidden = ok(sales.get(f"/me?period={JAN}"))
    check("Phiếu chưa trả thì người đó chưa thấy", hidden["payslips"] == [], hidden["payslips"])
    ok(accountant.post(f"/payroll/{JAN}/build"))
    fresh = rows(accountant, JAN)[chi]["slip"]
    check("Thêm người phụ thuộc rồi lập lại", fresh["net"] == "26592500", fresh["net"])
    pay["net"] = fresh["net"]
    refused(
        "Kế toán không tự trả lương", accountant.post(f"/payslips/{slip['id']}/pay", json=pay), 403
    )
    codes = sorted(
        r.status_code
        for r in at_once(6, lambda: boss.post(f"/payslips/{slip['id']}/pay", json=pay))
    )
    check("Trả lương 6 lần cùng lúc chỉ một lần được", codes == [200] + [409] * 5, codes)
    entries = ok(boss.get(f"/entries?period={FEB}"))
    spent = [e["amount"] for e in entries if e["category"] == "salary"]
    check("Sổ có đúng một khoản lương mỗi người", sorted(spent) == ["26592500", "9457692"], spent)

    locked = put(mark(team["an"], "2027-01-12", "0", "sick"), mark(chi, "2027-01-12", None))
    refused("Tháng đã trả lương thì khoá công", locked)
    fine = "Chi" in message(locked) and "12/01/2027" in message(locked)
    check("Báo khoá gọi đúng tên và ngày", fine, message(locked))
    day = next(
        m
        for p in ok(hr.get("/attendance?start=2027-01-12&end=2027-01-12"))["people"]
        for m in p["marks"]
        if p["id"] == team["an"]
    )
    check("Người cùng lượt cũng không bị đổi", day["worked"] == "1", day)
    again = {"employee_id": chi, "period": JAN}
    refused("Phiếu đã trả không sửa được", accountant.put("/payslips", json=again))
    refused("Phiếu đã trả không tính thử được", accountant.post("/payslips/preview", json=again))
    refused("Phiếu đã trả không xoá được", accountant.delete(f"/payslips/{slip['id']}"))
    ok(edit(accountant, chi, dependants=5, terms_from=JAN))
    ok(accountant.post(f"/payroll/{JAN}/build"))
    now = rows(accountant, JAN)[chi]
    fine = (now["slip"]["net"], now["stale"], now["problem"]) == ("26592500", False, None)
    check("Lập lại không đụng phiếu đã trả", fine, now)
    ok(edit(accountant, chi, dependants=1, terms_from=JAN))
    months = {
        p["full_name"]: p["paid_months"]
        for p in ok(hr.get("/attendance?start=2027-01-20&end=2027-02-10"))["people"]
    }
    check("Bảng công nói tháng nào đã trả", (months["Chi"], months["An"]) == ([JAN], []), months)


def mine(who: dict, team: dict[str, str]) -> None:
    accountant, hr, sales = (who[r] for r in ("accountant", "hr", "sales"))
    own = sales.get(f"/me?period={JAN}")
    body = ok(own)
    check(
        "Trang của tôi: phiếu đã trả, công và phép",
        (
            body["linked"],
            body["full_name"],
            [(p["period"], p["net"]) for p in body["payslips"]],
            body["paid_days"],
            body["standard_days"],
            len(body["marks"]),
            body["leave_total"],
        )
        == (True, "Chi", [(JAN, "26592500")], "26.0", "26.0", 26, "12.0"),
        {k: v for k, v in body.items() if k != "marks"},
    )
    leaked = [k for k in ("An", "Bình", "Dũng") if f'"{k}"' in own.text]
    leaked += [k for k, v in team.items() if k != "chi" and v in own.text]
    check("Không có tên hay mã của người khác", leaked == [], leaked)
    check("Phép đã dùng chỉ đếm của mình", body["leave_used"] == "0.0", body["leave_used"])
    body = ok(hr.get(f"/me?period={JAN}"))
    leave = [body[k] for k in ("leave_total", "leave_used", "leave_left")]
    check("Phép cả năm, đã dùng một ngày rưỡi", leave == ["12.0", "1.5", "10.5"], leave)
    check("Nhân sự cũng không thấy phiếu chưa trả của mình", body["payslips"] == [])
    half = next(m for m in body["marks"] if m["day"] == "2027-01-05")
    want = {
        "day": "2027-01-05",
        "worked": "0.5",
        "leave": "paid",
        "note": "Sáng đi khám",
        "from_request": False,
    }
    check("Ô công trả về đúng dạng", half == want, half)
    for start, total in (("2026-05-15", "8.0"), ("2026-05-16", "7.0"), ("2027-01-01", "0.0")):
        ok(edit(accountant, team["an"], start_on=start))
        got = ok(hr.get("/me?period=2026-12"))["leave_total"]
        check(f"Vào làm {start} thì phép năm 2026 là {total}", got == total, got)
    ok(edit(accountant, team["an"], start_on="2026-05-01"))
    alone = ok(who["call_center"].get(f"/me?period={JAN}"))
    blank = {k: v for k, v in alone.items() if v not in (None, [])}
    check("Tài khoản chưa gắn hồ sơ thì trống", blank == {"linked": False}, blank)


def permissions(who: dict, team: dict[str, str]) -> None:
    accountant, hr = who["accountant"], who["hr"]
    keepers, people = {"super_admin", "accountant"}, {"super_admin", "accountant", "hr"}
    some = uuid.uuid4()
    for method, url, allowed in (
        ("GET", "/attendance?start=2027-01-01&end=2027-01-02", people),
        ("PUT", "/attendance", people),
        ("GET", f"/payroll?period={JAN}", keepers),
        ("POST", "/payroll/2027-13/build", keepers),
        ("GET", f"/payslips?period={JAN}", keepers),
        ("PUT", "/payslips", keepers),
        ("POST", "/payslips/preview", keepers),
        ("POST", f"/payslips/{some}/pay", {"super_admin"}),
        ("DELETE", f"/payslips/{some}", keepers),
        ("GET", f"/me?period={JAN}", set(ROLES)),
    ):
        body = None if method in ("GET", "DELETE") else {}
        codes = {r: c.request(method, url, json=body).status_code for r, c in who.items()}
        got = {r for r, code in codes.items() if code != 403}
        check(f"{method} {url.split('?')[0]} chỉ mở cho đúng vai trò", got == allowed, codes)
        code = httpx.request(method, str(hr.base_url).rstrip("/") + url, json=body).status_code
        check(f"{method} {url.split('?')[0]} đòi đăng nhập", code == 401, code)

    an = team["an"]
    ok(edit(accountant, an, insurance_salary="9000000", dependants=2, tax_commitment=True))
    shown = ok(edit(hr, an, work_week="1111110"))
    secret = (shown["base_salary"], shown["insurance_salary"])
    check("Nhân sự không thấy lương và lương đóng bảo hiểm", secret == (None, None), secret)
    for field, value in (
        ("insurance_salary", None),
        ("dependants", 0),
        ("insurance_exempt", "pension"),
        ("tax_commitment", False),
    ):
        refused(f"Nhân sự không đổi được {field}", edit(hr, an, **{field: value}), 403)
    ok(edit(hr, an, dependants=2))
    now = ok(edit(accountant, an))
    kept = [now[k] for k in ("base_salary", "insurance_salary", "dependants", "tax_commitment")]
    check("Bỏ trống là giữ", kept == ["10000000", "9000000", 2, True], kept)
    back = ok(edit(accountant, an, insurance_salary=None, dependants=0, tax_commitment=False))
    check("Kế toán đưa lương đóng bảo hiểm về theo lương", back["insurance_salary"] is None)
    for name, field in (
        ("Tuần không ngày nào", {"work_week": "0000000"}),
        ("Tuần tám ngày", {"work_week": "11111101"}),
        ("21 người phụ thuộc", {"dependants": 21}),
        ("Lý do không đóng bảo hiểm lạ", {"insurance_exempt": "khac"}),
        ("Áp dụng từ tháng 13", {"terms_from": "2027-13"}),
    ):
        refused(f"{name} bị từ chối", edit(accountant, an, **field), 422)


def leaves(who: dict, team: dict[str, str]) -> None:
    boss, accountant, hr, sales = (who[r] for r in ("super_admin", "accountant", "hr", "sales"))
    an, chi = team["an"], team["chi"]

    def ask(client: httpx.Client, first: str, last: str, days: str, kind: str = "paid") -> str:
        body = {
            "kind": "leave",
            "reason": "Về quê có việc gia đình",
            "from_on": first,
            "to_on": last,
            "days": days,
            "leave_kind": kind,
        }
        return ok(client.post("/requests", json=body))["id"]

    def marks(person: str) -> list[tuple]:
        span = "/attendance?start=2027-01-28&end=2027-03-05"
        found = next(p for p in ok(accountant.get(span))["people"] if p["id"] == person)
        return [
            (m["day"][5:], m["worked"], m["leave"]) for m in found["marks"] if m["from_request"]
        ]

    ok(edit(hr, an, work_week="1111100", terms_from=JAN))
    off = ask(hr, "2027-01-29", "2027-02-03", "2.5")
    span = "/attendance?start=2027-02-03&end=2027-02-05"
    today = Path(os.environ[CLOCK]).read_text()
    set_day("2027-02-04")
    asked = blank_days(hr)["count"]
    set_day(today)
    waiting = {p["full_name"]: p["waiting"] for p in ok(accountant.get(span))["people"]}
    want = {"from_on": "2027-01-29", "to_on": "2027-02-03", "days": "2.5", "leave_kind": "paid"}
    check("Đơn chờ duyệt hiện đúng người", (waiting["An"], waiting["Chi"]) == ([want], []), waiting)
    outside = ok(accountant.get("/attendance?start=2027-02-04&end=2027-02-05"))["people"]
    check("Đơn ngoài khoảng ngày không hiện", not any(p["waiting"] for p in outside))
    ok(boss.post(f"/requests/{off}/approve", json={}))
    check(
        "Duyệt đơn: qua cuối tuần, qua tháng, ngày cuối nửa buổi",
        marks(an) == [("01-29", "0", "paid"), ("02-01", "0", "paid"), ("02-02", "0.5", "paid")],
        marks(an),
    )
    set_day("2027-02-04")
    left = blank_days(hr)["count"] - asked
    check("Duyệt 2,5 ngày thì chỉ ngày thừa 03/02 phải chấm", left == 1, left)
    set_day(today)
    waiting = {p["full_name"]: p["waiting"] for p in ok(accountant.get(span))["people"]}
    check("Duyệt xong thì hết chờ", waiting["An"] == [], waiting["An"])
    got = rows(accountant, JAN)[an]
    check("Phiếu tháng 1 của An thành cũ vì đổi tuần làm việc", got["stale"] is True, got)
    ok(hr.put("/attendance", json={"marks": [mark(an, "2027-02-02", "0.5", "paid", note="Chiều")]}))
    check("Chỉ sửa ghi chú thì vẫn là ô từ đơn nghỉ", len(marks(an)) == 3, marks(an))
    ok(hr.put("/attendance", json={"marks": [mark(an, "2027-02-02")]}))
    check("Sửa công thì không còn là ô từ đơn", len(marks(an)) == 2, marks(an))

    ok(hr.put("/attendance", json={"marks": [mark(an, "2027-02-24", "0", "holiday")]}))
    off = ask(hr, "2027-02-23", "2027-02-26", "2", "unpaid")
    ok(boss.post(f"/requests/{off}/approve", json={}))
    got = marks(an)[2:]
    check(
        "Ngày lễ không tốn ngày nghỉ",
        got == [("02-23", "0", "unpaid"), ("02-25", "0", "unpaid")],
        got,
    )

    off = ask(sales, "2027-01-30", "2027-02-02", "3")
    late = boss.post(f"/requests/{off}/approve", json={})
    refused("Đơn nghỉ lấn vào tháng đã trả lương", late)
    check(
        "Báo đúng tên và ngày",
        all(x in message(late) for x in ("Chi", "30/01/2027")),
        message(late),
    )
    left = run(sql("SELECT count(*) FROM employee_leaves WHERE request_id = :r", r=uuid.UUID(off)))
    state = ok(boss.get(f"/requests/{off}"))["state"]
    check("Không duyệt dở dang", (left[0][0], state, marks(chi)) == (0, "pending", []), state)
    off = ask(sales, "2027-02-06", "2027-02-08", "2", "sick")
    codes = sorted(
        r.status_code for r in at_once(5, lambda: boss.post(f"/requests/{off}/approve", json={}))
    )
    fine = codes == [200] + [409] * 4
    check(
        "Duyệt 5 lần cùng lúc chỉ ghi một lần", fine and len(marks(chi)) == 2, (codes, marks(chi))
    )
    ok(edit(hr, an, work_week="1111110", terms_from=JAN))
    halves(who, team["chi"], ask, marks)


def halves(who: dict, chi: str, ask, marks) -> None:
    boss, hr, sales = (who[r] for r in ("super_admin", "hr", "sales"))

    def approve(*wanted: str) -> httpx.Response:
        return boss.post(f"/requests/{ask(sales, *wanted)}/approve", json={})

    def on(day: str) -> list[tuple]:
        return [m[1:] for m in marks(chi) if m[0] == day]

    ok(approve("2027-02-18", "2027-02-18", "0.5", "unpaid"))
    ok(approve("2027-02-18", "2027-02-18", "0.5", "unpaid"))
    check(
        "Hai đơn nửa ngày cùng ngày là nghỉ cả ngày", on("02-18") == [("0", "unpaid")], marks(chi)
    )
    refused("Ngày đã nghỉ đủ thì đơn thứ ba bị từ chối", approve("2027-02-18", "2027-02-18", "0.5"))
    refused("Đơn nghỉ rơi hết vào chủ nhật", approve("2027-02-21", "2027-02-21", "1"))
    ok(approve("2027-02-19", "2027-02-19", "0.5", "unpaid"))
    mixed = approve("2027-02-19", "2027-02-19", "0.5", "paid")
    refused("Hai nửa ngày khác loại", mixed)
    check("Nói rõ là khác loại", "khác loại" in message(mixed), message(mixed))
    ok(approve("2027-02-19", "2027-02-20", "1.5", "unpaid"))
    got = (on("02-19"), on("02-20"))
    check("Đơn dài lấp nốt nửa ngày rồi sang ngày sau", got == ([("0", "unpaid")],) * 2, got)
    ok(hr.put("/attendance", json={"marks": [mark(chi, "2027-02-09", "0.5", "unpaid")]}))
    ok(approve("2027-02-09", "2027-02-09", "0.5", "unpaid"))
    check("Chấm tay trước rồi duyệt đơn: vẫn là nửa ngày", on("02-09") == [("0.5", "unpaid")])
    by_hand = [mark(chi, "2027-02-10", "0", "unpaid"), mark(chi, "2027-02-08", "0.5", "paid")]
    ok(hr.put("/attendance", json={"marks": by_hand}))
    refused(
        "Chấm tay nghỉ không lương, đơn xin phép",
        approve("2027-02-10", "2027-02-10", "0.5", "paid"),
    )
    refused(
        "Chấm tay nửa ngày phép, đơn xin ốm", approve("2027-02-08", "2027-02-08", "0.5", "sick")
    )
    ok(approve("2027-02-10", "2027-02-10", "0.5", "unpaid"))
    got = (on("02-10"), on("02-08"))
    check("Duyệt đơn không bao giờ thêm công", got == ([("0", "unpaid")], []), got)


def crowd(who: dict) -> None:
    boss, accountant, hr = (who[r] for r in ("super_admin", "accountant", "hr"))
    set_day("2027-04-05")
    team = [hire(accountant, f"Đông {n}", 10_000_000, start_on="2027-03-01") for n in range(12)]
    march = "2027-03"
    for person in team:
        fill(hr, person, march)
    both = at_once(6, lambda: accountant.post(f"/payroll/{march}/build"))
    made = sorted(r.json().get("made", -1) for r in both)
    check("Sáu người cùng lập phiếu: không lỗi, không trùng", made == [0] * 5 + [12], made)
    count = run(sql("SELECT count(*) FROM payslips WHERE period = :p", p=march))[0][0]
    check("Mỗi người đúng một phiếu", count == 12, count)
    run(sql("DELETE FROM payslips WHERE period = :p", p=march))
    same = {"employee_id": team[0], "period": march}
    codes = [r.status_code for r in at_once(6, lambda: accountant.put("/payslips", json=same))]
    check("Sáu người cùng lập một phiếu", codes == [200] * 6, codes)
    run(sql("DELETE FROM payslips WHERE period = :p", p=march))
    key = {"Idempotency-Key": secrets.token_hex(8)}
    twice = [ok(accountant.post(f"/payroll/{march}/build", headers=key))["made"] for _ in range(2)]
    check("Gửi lại cùng mã thì trả lời y như lần đầu", twice == [12, 12], twice)
    cell = {"marks": [mark(team[0], "2027-04-01", "0.5", "unpaid")]}
    codes = [r.status_code for r in at_once(6, lambda: hr.put("/attendance", json=cell))]
    count = run(sql("SELECT count(*) FROM attendance_days WHERE day = '2027-04-01'"))[0][0]
    check("Sáu người cùng chấm một ô", (codes, count) == ([200] * 6, 1), (codes, count))

    odd = []
    for person in team:
        slip = rows(accountant, march)[person]["slip"]
        pay = {"paid_on": "2027-04-05", "net": slip["net"]}
        change = {"marks": [mark(person, "2027-03-10", "0", "unpaid")]}
        with ThreadPoolExecutor(2) as pool:
            jobs = [
                pool.submit(boss.post, f"/payslips/{slip['id']}/pay", json=pay),
                pool.submit(hr.put, "/attendance", json=change),
            ]
            odd.append(tuple(j.result().status_code for j in jobs))
    check(
        "Vừa trả lương vừa sửa công: luôn chỉ một bên được",
        all(x in ((200, 409), (409, 200)) for x in odd),
        odd,
    )


def years(who: dict) -> None:
    boss, accountant, hr = (who[r] for r in ("super_admin", "accountant", "hr"))
    before = runpy.run_path("alembic/versions/0048_attendance_payroll.py")["TYPED_BEFORE"]
    person = hire(accountant, "Giang", 9_000_000, start_on="2026-01-01")
    run(
        sql(
            "INSERT INTO payslips (id, employee_id, period, base_salary, standard_days, work_days, "
            "allowance, insurance, income_tax, deduction, employer_insurance, gross, net, "
            "exempt_pay, union_fee, manual) VALUES (:i, :e, '2026-11', 9000000, 26, 13, 500000, "
            "945000, 1, 100000, 1935000, 5000000, 3954999, 0, 0, CAST(:m AS json))",
            i=uuid.uuid4(),
            e=uuid.UUID(person),
            m=before,
        )
    )
    ok(accountant.post("/payroll/2026-11/build"))
    row = rows(accountant, "2026-11")[person]
    fine = (row["slip"]["net"], row["slip"]["insurance"], row["stale"]) == (
        "3954999",
        "945000",
        False,
    )
    check("Phiếu gõ tay từ trước giữ nguyên số", fine, row)
    fill(hr, person, "2026-11")
    ok(accountant.post("/payroll/2026-11/build"))
    row = rows(accountant, "2026-11")[person]
    fine = (row["slip"]["net"], row["stale"], row["problem"]) == ("3954999", False, None)
    check("Chấm đủ công rồi lập lại vẫn giữ", fine, row)
    pay = {"paid_on": "2027-04-05", "net": "3954999"}
    check(
        "Phiếu cũ vẫn trả được",
        ok(boss.post(f"/payslips/{row['slip']['id']}/pay", json=pay))["paid_on"] == "2027-04-05",
    )

    set_day("2028-02-10")
    for period, days in (("2026-12", "16.0"), ("2028-01", "15.0")):
        fill(hr, person, period)
        for n in range(1, 14):
            ok(hr.put("/attendance", json={"marks": [mark(person, f"{period}-{n:02}", None)]}))
        answer = ok(accountant.get(f"/payroll?period={period}"))
        row = next(r for r in answer["rows"] if r["employee_id"] == person)
        check(f"{period}: báo chưa có mức chính thức", answer["rates"] is False, answer["rates"])
        body = {"employee_id": person, "period": period}
        for lack in NUMBERS[:4]:
            typed_three = {k: v for k, v in TYPED_ZERO.items() if k != lack}
            bad = accountant.put("/payslips", json=body | typed_three)
            refused(f"{period}: thiếu {lack} thì không lưu", bad)
        check("Nói rõ chưa có mức chính thức", "chưa có mức" in message(bad), message(bad))
        slip = ok(accountant.put("/payslips", json=body | TYPED_ZERO))
        fine = (slip["calc"], set(slip["manual"])) == (None, set(TYPED_ZERO))
        check(f"{period}: gõ đủ bốn số thì lưu, ngày công vẫn lấy từ bảng", fine, slip)
        check(f"{period}: ngày công", slip["work_days"] == days, slip["work_days"])
    future = {"employee_id": person, "period": "2028-03"} | TYPED_ZERO
    refused("Chưa tới tháng thì không lập phiếu", accountant.put("/payslips", json=future), 400)
    gone = hire(accountant, "Hà", 10_000_000, start_on="2027-05-01", left_on="2027-06-10")
    for period, listed in (
        ("2027-04", False),
        ("2027-05", True),
        ("2027-06", True),
        ("2027-07", False),
    ):
        check(f"Người đã nghỉ, tháng {period}", (gone in rows(accountant, period)) is listed)
    late = {"employee_id": gone, "period": "2027-07"}
    refused("Không lập phiếu cho tháng đã nghỉ việc", accountant.put("/payslips", json=late))
    for name, extra in (
        ("Làm nhiều hơn ngày chuẩn", {"standard_days": "20", "work_days": "21"}),
        ("Trừ quá lương", {"work_days": "1", "deduction": "9000000"}),
    ):
        body = {"employee_id": gone, "period": "2027-05"} | extra
        refused(name, accountant.put("/payslips", json=body), 400, 409)
    fill(hr, gone, "2027-05")
    ok(edit(accountant, gone, left_on="2027-05-15"))
    days = rows(accountant, "2027-05")[gone]["paid_days"]
    check("Công chấm sau ngày nghỉ việc không được trả", days == "13.0", days)
    extra = {
        "marks": [mark(gone, str(date(2027, 5, 16) + timedelta(days=n)), None) for n in range(16)]
    }
    ok(hr.put("/attendance", json=extra))


def terms(who: dict) -> None:
    boss, accountant, hr = (who[r] for r in ("super_admin", "accountant", "hr"))

    def slip(person: str, period: str) -> dict:
        ok(accountant.post(f"/payroll/{period}/build"))
        return rows(accountant, period)[person]["slip"]

    def base(person: str, period: str) -> str:
        return rows(accountant, period)[person]["base_salary"]

    set_day("2027-01-31")
    lan = hire(accountant, "Lan", 8_500_000, contract_type="probation")
    mai = hire(accountant, "Mai", 8_500_000, contract_type="probation")
    nga = hire(accountant, "Nga", 30_000_000)
    for person in (lan, mai, nga):
        fill(hr, person, JAN)
    set_day("2027-02-01")
    ok(edit(accountant, lan, contract_type="indefinite", base_salary="10000000"))
    shown = ok(edit(hr, mai, contract_type="indefinite"))
    check("Nhân sự đổi hợp đồng: áp dụng từ tháng này", shown["terms_since"] == FEB, shown)
    for name, person in (("cả lương", lan), ("mỗi hợp đồng", mai)):
        got = slip(person, JAN)
        numbers = tuple(got[k] for k in ("base_salary", "insurance", "income_tax", "net"))
        fine = numbers == ("8500000", "0", "850000", "7650000")
        check(f"Đổi {name} đầu tháng 2 thì tháng 1 vẫn theo thử việc", fine, numbers)
    check("Tháng 2 của Lan theo mức mới", base(lan, FEB) == "10000000", base(lan, FEB))
    first = slip(lan, JAN)
    url, body = f"/payslips/{first['id']}/pay", {"paid_on": "2027-02-01", "net": first["net"]}
    refused("Số tiền trên màn cũ thì không trả", boss.post(url, json=body | {"net": "7650001"}))
    refused("Ngày trả trước tháng lương", boss.post(url, json=body | {"paid_on": "2026-12-31"}))
    ok(boss.post(url, json=body))
    entries = ok(boss.get(f"/entries?period={FEB}"))
    entry = next(e for e in entries if e["counterparty"] == "Lan" and e["category"] == "salary")
    void = {"reason": "Chuyển nhầm tài khoản"}
    refused(
        "Kế toán không huỷ khoản lương",
        accountant.post(f"/entries/{entry['id']}/void", json=void),
        403,
    )
    ok(boss.post(f"/entries/{entry['id']}/void", json=void))
    check(
        "Huỷ khoản chi thì phiếu về chưa trả", rows(accountant, JAN)[lan]["slip"]["paid_on"] is None
    )
    ok(boss.post(url, json=body))

    ok(edit(accountant, mai, base_salary="9000000", terms_from=JAN))
    got = slip(mai, JAN)
    numbers = (got["base_salary"], got["calc"]["tax"], got["net"], base(mai, FEB))
    fine = numbers == ("9000000", "flat", "8100000", "9000000")
    check("Sửa lương từ tháng 1: loại hợp đồng tháng 1 giữ nguyên", fine, numbers)
    ok(edit(accountant, nga, base_salary="33000000", terms_from="2027-03"))
    check("Tăng lương từ tháng sau thì tháng này chưa đổi", base(nga, FEB) == "30000000")
    ok(edit(accountant, nga, base_salary="31000000"))
    check("Rồi đổi từ tháng này", (base(nga, JAN), base(nga, FEB)) == ("30000000", "31000000"))
    set_day("2027-03-01")
    check(
        "Tới tháng 3 theo lần sửa sau cùng",
        base(nga, "2027-03") == "31000000",
        base(nga, "2027-03"),
    )
    set_day("2027-02-01")
    refused(
        "Đặt trước hai tháng", edit(accountant, nga, base_salary="1", terms_from="2027-04"), 400
    )
    ok(edit(accountant, nga, dependants=1, terms_from=JAN))
    tax = slip(nga, JAN)["income_tax"]
    check("Thêm người phụ thuộc từ tháng 1", tax == "257500", tax)
    ok(edit(hr, nga, work_week="1111100"))
    days = [rows(accountant, p)[nga]["standard_days"] for p in (JAN, FEB)]
    check("Đổi tuần làm việc từ tháng 2", days == ["26.0", "20.0"], days)
    week = ok(hr.get("/attendance?start=2027-01-30&end=2027-02-06"))["people"]
    got = next(p for p in week if p["id"] == nga)["workdays"]
    want = ["2027-01-30", *(f"2027-02-0{n}" for n in range(1, 6))]
    check("Bảng công theo đúng tuần làm của từng tháng", got == want, got)

    set_day("2027-02-20")
    oanh = hire(accountant, "Oanh", None, start_on="2027-01-01")
    fill(hr, oanh, JAN)
    ok(edit(hr, oanh, contract_type="fixed"))
    ok(edit(accountant, oanh, base_salary="10000000"))
    check("Đặt lương lần đầu thì tháng trước cũng có lương", base(oanh, JAN) == "10000000")
    ok(edit(accountant, oanh, base_salary="20000000", terms_from="2027-03"))
    check("Tăng tiếp thì tháng 1 vẫn theo mức đầu tiên", base(oanh, JAN) == "10000000")
    moved(who, base, slip)

    set_day("2027-02-20")
    phuc = hire(accountant, "Phúc", 26_000_000, start_on="2026-01-01", left_on="2027-02-20")
    worked = [mark(phuc, f"2027-02-{d:02}") for d in range(1, 21) if d not in (7, 14)]
    ok(hr.put("/attendance", json={"marks": worked}))
    asked = {"employee_id": phuc, "period": FEB}
    got = ok(accountant.put("/payslips", json=asked))
    check("Trả ngay ngày cuối đi làm: thuế luỹ tiến", got["calc"]["tax"] == "progressive", got)
    early, url = got["net"], f"/payslips/{got['id']}/pay"
    set_day("2027-02-22")
    row = rows(accountant, FEB)[phuc]
    fine = (row["stale"], row["left_on"], got["calc"]["pay_on"]) == (True, "2027-02-20", None)
    check("Không ai chọn ngày trả thì hai hôm sau báo tính lại", fine, row)
    late = boss.post(url, json={"paid_on": "2027-02-21", "net": early})
    refused("Trả sau ngày nghỉ việc mà phiếu tính như trả trước", late)
    check("Từ chối thì chỉ đúng chỗ sửa", "ngày trả" in message(late), message(late))
    got = ok(accountant.put("/payslips", json=asked))
    fine = (got["calc"]["tax"], got["income_tax"]) == ("flat", str(int(got["gross"]) // 10))
    check("Trả sau ngày nghỉ việc: khấu trừ 10%", fine, (got["gross"], got["income_tax"]))
    wrong = boss.post(url, json={"paid_on": "2027-02-20", "net": got["net"]})
    refused("Phiếu 10% không trả lùi về ngày còn đi làm", wrong)
    got = ok(accountant.put("/payslips", json=asked | {"pay_on": "2027-02-20"}))
    check("Chọn lại ngày trả thì về số cũ", got["net"] == early, got["net"])
    set_day("2027-02-24")
    row = rows(accountant, FEB)[phuc]
    fine = (row["stale"], row["slip"]["calc"]["pay_on"]) == (False, "2027-02-20")
    check("Đã chọn ngày trả thì phiếu đứng yên", fine, row)
    paid = ok(boss.post(url, json={"paid_on": "2027-02-20", "net": early}))
    check("Ghi muộn khoản đã trả đúng ngày", paid["paid_on"] == "2027-02-20", paid)

    set_day("2027-03-01")
    quy = hire(
        accountant,
        "Quý",
        10_000_000,
        start_on="2027-02-01",
        contract_type="probation",
        contract_ends_on="2027-02-14",
    )
    ill = [mark(quy, f"2027-02-{d:02}", "0", "sick") for d in range(1, 17) if d not in (7, 14)]
    ok(hr.put("/attendance", json={"marks": ill}))
    notes = ok(accountant.post("/payslips/preview", json={"employee_id": quy, "period": FEB}))
    notes = " ".join(notes["calc"]["notes"])
    check("Hợp đồng hết hạn giữa tháng thì nhắc", "hết hạn ngày 14/02/2027" in notes, notes)
    check("Ốm từ 14 ngày thì nhắc tháng đầu vẫn phải đóng", "Nghỉ ốm từ 14 ngày" in notes, notes)
    asked = {"employee_id": quy, "period": FEB}
    ok(
        edit(
            accountant,
            quy,
            contract_type="probation",
            contract_ends_on="2027-02-28",
            terms_from=FEB,
        )
    )
    off = [m | {"leave": "unpaid"} for m in ill]
    ok(hr.put("/attendance", json={"marks": off}))
    notes = " ".join(ok(accountant.post("/payslips/preview", json=asked))["calc"]["notes"])
    fine = "hết hạn" not in notes and "Nghỉ ốm" not in notes
    check("Hết hạn đúng ngày cuối tháng, nghỉ không lương thì không nhắc", fine, notes)
    quy_now = {"contract_type": "indefinite", "start_on": "2027-01-01", "terms_from": JAN}
    ok(edit(accountant, quy, **quy_now))
    ok(hr.put("/attendance", json={"marks": ill}))
    asked |= {"standard_days": "24", "work_days": "20"}
    notes = " ".join(ok(accountant.post("/payslips/preview", json=asked))["calc"]["notes"])
    check("Vẫn đóng bảo hiểm thì không nhắc chuyện ốm", "Nghỉ ốm" not in notes, notes)
    poor = Employee(
        full_name="Rin",
        contract_type="indefinite",
        start_on=date(2026, 1, 1),
        base_salary=Decimal(4_000_000),
        dependants=0,
        past_terms=[],
    )
    rates = payroll_rules.rates_for(FEB)
    for region, floor in ((3, 4_450_000), (4, 4_040_000)):
        zero = Decimal(0)
        _, calc = payroll_rules.compute(
            poor, rates, region, zero, poor.base_salary, date(2027, 3, 1)
        )
        check(f"Sàn đóng của vùng {region}", (calc.base, calc.bhtn_base) == (floor, floor), calc)


def moved(who: dict, base, slip) -> None:
    accountant, hr = who["accountant"], who["hr"]

    def since(client: httpx.Client, person: str) -> str | None:
        people = ok(client.get("/employees"))
        return next(p["terms_since"] for p in people if p["id"] == person)

    sen = hire(accountant, "Sen", 10_000_000)
    ok(edit(accountant, sen, base_salary="20000000"))
    ok(edit(accountant, sen, base_salary="20000000", terms_from=JAN))
    check("Dời lần tăng lương về tháng 1", base(sen, JAN) == "20000000", base(sen, JAN))
    check("Về tới tháng vào làm thì hết mức cũ", since(accountant, sen) is None)
    ok(edit(accountant, sen, base_salary="21000000"))
    ok(edit(accountant, sen, base_salary="20000000"))
    check("Tăng rồi trả lại như cũ thì coi như chưa đổi", since(accountant, sen) is None)

    tam = hire(accountant, "Tâm", 10_000_000, start_on="2026-12-01")
    ok(edit(accountant, tam, base_salary="20000000", terms_from=JAN))
    refused("Nhân sự không dời được lần đổi lương", edit(hr, tam, terms_from=FEB), 403)
    ok(edit(hr, tam, position="Trưởng nhóm"))
    ok(edit(accountant, tam, terms_from=FEB))
    got = (base(tam, JAN), base(tam, FEB), since(accountant, tam), since(hr, tam))
    want = ("10000000", "20000000", FEB, None)
    check("Dời lần đổi sang tháng sau; Nhân sự không biết lương đổi khi nào", got == want, got)
    ok(edit(hr, tam, work_week="1111100", terms_from="2027-03"))
    check("Nhân sự thấy lần mình đổi", since(hr, tam) == "2027-03", since(hr, tam))
    ok(edit(hr, tam, work_week="1111100", terms_from=FEB))
    got = [rows(accountant, p)[tam]["standard_days"] for p in (JAN, FEB)]
    check("Nhân sự dời được lần đổi lịch làm của mình", got == ["26.0", "20.0"], got)
    ok(edit(accountant, tam, base_salary="30000000", terms_from="2027-03"))
    refused("Dời về trùng lần đổi trước", edit(accountant, tam, terms_from=FEB))
    refused("Dời vượt qua lần đổi trước", edit(accountant, tam, terms_from=JAN))
    refused("Nhân sự dời thì vẫn là không có quyền", edit(hr, tam, terms_from=JAN), 403)
    got = [base(tam, p) for p in (JAN, FEB)]
    check("Từ chối dời thì các tháng giữ nguyên", got == ["10000000", "20000000"], got)

    uyen = hire(accountant, "Uyên", 10_000_000, start_on="2027-02-01")
    ok(edit(accountant, uyen, start_on="2027-01-01", base_salary="20000000", terms_from=FEB))
    got = (base(uyen, JAN), base(uyen, FEB))
    check("Vừa lùi ngày vào làm vừa tăng lương", got == ("10000000", "20000000"), got)

    vy = hire(accountant, "Vy", 30_000_000, insurance_salary="10000000", start_on="2026-12-01")
    fill(hr, vy, JAN)
    ok(edit(accountant, vy, insurance_salary="20000000"))
    kept = slip(vy, JAN)["insurance"]
    check("Đổi lương đóng bảo hiểm: tháng 1 giữ mức cũ", kept == "1050000", kept)
    for guess in ("20000000", "19000000", None):
        tried = edit(hr, vy, insurance_salary=guess)
        refused(f"Nhân sự không dò được lương đóng bảo hiểm ({guess})", tried, 403)

    seen = next(p for p in ok(hr.get("/employees")) if p["id"] == vy)["updated_at"]
    codes = sorted(
        r.status_code
        for r in at_once(5, lambda: edit(hr, vy, position=secrets.token_hex(4), seen=seen))
    )
    check("Năm người cùng sửa một bản: chỉ một người được", codes == [200] + [409] * 4, codes)
    me = who["sales"]
    chi = next(p for p in ok(accountant.get("/employees")) if p["full_name"] == "Chi")
    ok(edit(accountant, chi["id"], contract_type="service", terms_from="2027-03"))
    shown = ok(me.get(f"/me?period={FEB}"))["contract_type"]
    check("Hợp đồng tháng sau chưa hiện ở hồ sơ của tôi", shown == "indefinite", shown)
    ok(edit(accountant, chi["id"], contract_type="indefinite", terms_from="2027-03"))


def main() -> int:
    set_day("2027-03-10")
    who, ids = run(setup())
    rules(who["accountant"])
    team = january(who, ids)
    mine(who, team)
    permissions(who, team)
    leaves(who, team)
    crowd(who)
    years(who)
    terms(who)
    print(f"  TỔNG: {sum(results)}/{len(results)}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    if "serve" in sys.argv:
        serve()
    elif os.environ.get("BOOKS_INNER"):
        sys.exit(main())
    else:
        with tempfile.NamedTemporaryFile("w", suffix=".txt") as clock:
            os.environ[CLOCK] = clock.name
            clock.write("2027-01-01")
            clock.flush()
            sys.exit(outer("payroll_e2e", "scripts.payroll_e2e", "serve"))
