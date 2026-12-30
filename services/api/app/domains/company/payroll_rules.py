from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from app.core.exceptions import ConflictError
from app.core.money import vnd
from app.domains.company.ledger import dong, month_days
from app.domains.company.models import Employee
from app.domains.company.schemas import PayCalc, PayLine, PayTerms

LABELS = {
    "bhxh": "Bảo hiểm xã hội",
    "tnld": "Tai nạn lao động, bệnh nghề nghiệp",
    "bhyt": "Bảo hiểm y tế",
    "bhtn": "Bảo hiểm thất nghiệp",
    "union": "Kinh phí công đoàn",
}
NO_LABOUR_CONTRACT = {"probation": "Hợp đồng thử việc", "service": "Hợp đồng dịch vụ"}
PART_TIME = "part_time"
ROMAN = {2: "II", 3: "III", 4: "IV"}
CAP_TIMES = 20
UNPAID_LIMIT = 14
FLAT_FROM = Decimal(5_000_000)
FLAT_PERCENT = Decimal(10)
TERMS = tuple(k for k in PayTerms.model_fields if k != "before")
OPEN_TERMS = ("contract_type", "contract_ends_on", "work_week")


@dataclass(frozen=True)
class Rates:
    from_on: date
    until: date
    worker: dict[str, Decimal]
    company: dict[str, Decimal]
    reference: Decimal
    min_wage: dict[int, Decimal]
    self_relief: Decimal
    dependant_relief: Decimal
    brackets: tuple[tuple[Decimal, Decimal], ...]


JANUARY_2027 = Rates(
    from_on=date(2027, 1, 1),
    until=date(2027, 1, 31),
    worker={"bhxh": Decimal(8), "bhyt": Decimal("1.5"), "bhtn": Decimal(1)},
    company={
        "bhxh": Decimal(17),
        "tnld": Decimal("0.5"),
        "bhyt": Decimal(3),
        "bhtn": Decimal(1),
        "union": Decimal(2),
    },
    reference=Decimal(2_530_000),
    min_wage={2: Decimal(5_080_000), 3: Decimal(4_450_000), 4: Decimal(4_040_000)},
    self_relief=Decimal(15_500_000),
    dependant_relief=Decimal(6_200_000),
    brackets=(
        (Decimal(10_000_000), Decimal(5)),
        (Decimal(30_000_000), Decimal(10)),
        (Decimal(60_000_000), Decimal(20)),
        (Decimal(100_000_000), Decimal(30)),
        (Decimal("Infinity"), Decimal(35)),
    ),
)
RATES = (
    JANUARY_2027,
    replace(
        JANUARY_2027,
        from_on=date(2027, 2, 1),
        until=date(2027, 12, 31),
        company=JANUARY_2027.company | {"tnld": Decimal("0.3")},
    ),
)


def rates_for(period: str) -> Rates | None:
    first, _ = month_days(period)
    return next((r for r in RATES if r.from_on <= first <= r.until), None)


def terms_at(person: Employee, period: str) -> Employee:
    past = next((t for t in person.past_terms or [] if period < t["before"]), None)
    if past is None:
        return person
    whole = {c.key: getattr(person, c.key) for c in Employee.__table__.columns}
    return Employee(**whole | PayTerms.model_validate(past).model_dump(include=set(TERMS)))


def terms_differ(old: PayTerms, now: Employee | PayTerms, keys: Iterable[str]) -> dict[str, Any]:
    return {k: getattr(now, k) for k in keys if getattr(old, k) != getattr(now, k)}


def terms_since(person: Employee, keys: Iterable[str]) -> str | None:
    past = [PayTerms.model_validate(t) for t in reversed(person.past_terms)]
    return next((t.before for t in past if terms_differ(t, person, keys)), None)


def change_terms(
    person: Employee, changed: dict[str, Any], month: str, start: date
) -> list[dict[str, Any]]:
    past = [PayTerms.model_validate(t) for t in person.past_terms]
    now = PayTerms(before=month, **{k: getattr(person, k) for k in TERMS})
    if not changed:
        changed = terms_differ(past[-1], person, TERMS)
        for t, after in zip(past, past[1:], strict=False):
            if month <= t.before and terms_differ(t, after, changed):
                raise ConflictError(
                    f"Mức này còn một lần đổi từ tháng {t.before[5:]}/{t.before[:4]}, "
                    "chỉ dời được tới sau tháng đó"
                )
        if month > past[-1].before:
            past[-1].before = month
    if month > f"{start:%Y-%m}" and all(t.before != month for t in past):
        until = next((t for t in past if month < t.before), now)
        past.append(until.model_copy(update={"before": month}))
        past.sort(key=lambda t: t.before)
    past = [t.model_copy(update=changed) if t.before > month else t for t in past]
    if now.base_salary is None:
        past = [
            t.model_copy(update={"base_salary": t.base_salary or changed.get("base_salary")})
            for t in past
        ]
    kept: list[PayTerms] = []
    following = now.model_copy(update=changed)
    for t in reversed(past):
        if terms_differ(t, following, TERMS):
            kept.insert(0, t)
            following = t
    return [t.model_dump(mode="json") for t in kept]


def lasts(person: Employee, months: int) -> bool:
    start, end = person.start_on, person.contract_ends_on
    if end is None or end.year > start.year + 1:
        return True
    after = end + timedelta(days=1)
    whole = (after.year - start.year) * 12 + after.month - start.month - (after.day < start.day)
    return whole >= months


def _not_insured(person: Employee, rates: Rates, salary: Decimal, unpaid: Decimal) -> str | None:
    if person.contract_type in NO_LABOUR_CONTRACT:
        return f"{NO_LABOUR_CONTRACT[person.contract_type]} nên không đóng bảo hiểm"
    if not lasts(person, 1):
        return "Hợp đồng dưới 1 tháng nên không đóng bảo hiểm"
    if person.insurance_exempt == "pension":
        paid_for = min(salary, CAP_TIMES * rates.reference)
        owed = vnd(paid_for * sum(v for k, v in rates.company.items() if k != "union") / 100)
        return (
            "Đang hưởng lương hưu nên không đóng bảo hiểm. Luật buộc trả thêm cho người này khoản "
            f"bằng phần công ty phải đóng, khoảng {dong(owed)} một tháng: chưa trả thì gõ vào phụ cấp"
        )
    if person.contract_type == PART_TIME:
        if salary < rates.reference:
            return f"Làm bán thời gian, lương dưới {dong(rates.reference)} nên không đóng bảo hiểm"
    elif unpaid >= UNPAID_LIMIT:
        return f"Có {_days(unpaid)} ngày không lương nên tháng này không đóng bảo hiểm"
    return None


def _days(count: Decimal) -> str:
    return f"{count.normalize():f}".replace(".", ",")


def progressive(rates: Rates, income: Decimal) -> Decimal:
    total = floor = Decimal(0)
    for top, percent in rates.brackets:
        if income > floor:
            total += (min(income, top) - floor) * percent / 100
        floor = top
    return vnd(total)


def income_tax(
    person: Employee, rates: Rates, pay: Decimal, insurance: Decimal, gone: bool
) -> tuple[str, Decimal, Decimal]:
    long = person.contract_type not in NO_LABOUR_CONTRACT and lasts(person, 3)
    if long and not gone:
        relief = rates.self_relief + person.dependants * rates.dependant_relief
        income = max(Decimal(0), pay - insurance - relief)
        return "progressive", income, progressive(rates, income)
    if person.tax_commitment and not long:
        return "commitment", pay, Decimal(0)
    if pay < FLAT_FROM:
        return "none", pay, Decimal(0)
    return "flat", pay, vnd(pay * FLAT_PERCENT / 100)


def compute(
    person: Employee,
    rates: Rates,
    region: int,
    unpaid: Decimal,
    pay: Decimal,
    paid_on: date,
    typed_insurance: Decimal | None = None,
) -> tuple[dict[str, Decimal], PayCalc]:
    salary = person.base_salary if person.insurance_salary is None else person.insurance_salary
    salary = salary or Decimal(0)
    minimum = rates.min_wage[region]
    reason = _not_insured(person, rates, salary, unpaid)
    notes = [reason] if reason else []
    base = bhtn_base = Decimal(0)
    if reason is None:
        part_time = person.contract_type == PART_TIME
        floor = rates.reference if part_time else minimum
        base = min(max(salary, floor), CAP_TIMES * rates.reference)
        bhtn_base = min(max(salary, floor), CAP_TIMES * minimum)
        if salary < floor:
            notes.append(
                f"Lương thấp hơn mức tối thiểu vùng {ROMAN[region]} "
                f"{dong(minimum)} nên mức đóng tính theo mức tối thiểu"
            )
        if salary > base:
            notes.append(f"Mức đóng tính tới trần {dong(base)}")
        if part_time and unpaid >= UNPAID_LIMIT:
            bhtn_base = Decimal(0)
            notes.append(
                f"Có {_days(unpaid)} ngày không lương nên tháng này không đóng bảo hiểm thất nghiệp"
            )
        if person.insurance_exempt == "elsewhere":
            bhtn_base = Decimal(0)
            notes.append(
                "Đã đóng bảo hiểm ở công ty khác nên ở đây công ty chỉ đóng phần tai nạn lao động"
            )
    only = {"tnld"} if person.insurance_exempt == "elsewhere" else set(LABELS)
    lines = [
        PayLine(code=code, label=LABELS[code], rate=rate, amount=amount, payer=payer)
        for payer, table in (("worker", rates.worker), ("company", rates.company))
        for code, rate in table.items()
        if code in only and (amount := vnd((bhtn_base if code == "bhtn" else base) * rate / 100))
    ]

    def total(payer: str, union: bool = False) -> Decimal:
        return sum(
            (x.amount for x in lines if x.payer == payer and (x.code == "union") == union),
            Decimal(0),
        )

    insurance = total("worker")
    gone = person.left_on is not None and person.left_on < paid_on
    way, taxable, tax = income_tax(
        person, rates, pay, insurance if typed_insurance is None else typed_insurance, gone
    )
    if gone and way == "flat":
        notes.append(
            "Trả sau ngày nghỉ việc nên khấu trừ thuế 10% trên lương chưa trừ bảo hiểm. "
            "Người này tự quyết toán để được hoàn nếu nộp thừa"
        )
    return {
        "insurance": insurance,
        "income_tax": tax,
        "employer_insurance": total("company"),
        "union_fee": total("company", union=True),
    }, PayCalc(
        rates_from=rates.from_on,
        pay_on=None,
        insured=reason is None,
        tax=way,
        base=base,
        bhtn_base=bhtn_base,
        lines=lines,
        taxable=taxable,
        notes=notes,
    )


def leave_days(person: Employee, year: int) -> Decimal:
    start, left = person.start_on, person.left_on
    first = 1 if start.year < year else start.month + (start.day > 15)
    last = 12 if left is None or left.year > year else left.month - (left.day < 15)
    employed = start.year <= year and (left is None or left.year >= year)
    return Decimal(max(0, last - first + 1) if employed else 0)
