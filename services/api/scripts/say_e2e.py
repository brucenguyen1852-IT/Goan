import asyncio
import os
import random
import time
import uuid
from datetime import datetime, timedelta
from types import SimpleNamespace

import httpx
from sqlalchemy import String, cast, func, select

from app import models_registry  # noqa: F401
from app.config import settings
from app.core.constants import UserRole
from app.core.middleware import _resolve_rule
from app.core.security import create_access_token
from app.database import SessionFactory, engine
from app.domains.audit.models import AuditLog
from app.domains.geo.index import fold
from app.domains.geo.say import End, Said, parse
from app.domains.trips.models import Trip
from app.domains.users.models import User
from scripts.say_cases import DATES, FRI_2230, HARD, HELD_BACK, MAIN, MIDWAY, SAVED, TIMES, VN, Case

BASE = os.environ.get("GOAN_BASE_URL", f"http://127.0.0.1:{os.environ.get('PORT', '8000')}")
HELD_BACK_RIGHT, HELD_BACK_WRONG = 32, 5
EMPTY = {
    "frm": None, "to": None, "at": None, "sure": True, "hours": None, "errand": None, "other": False,
}  # fmt: skip
EXAMPLES = (
    ("Đưa tôi về nhà", False),
    ("Đưa tôi về nhà lúc chín giờ tối", False),
    ("Sáng mai tám giờ đưa tôi tới công ty", False),
    ("Đưa tôi tới Phòng gym", False),
    ("Thuê tài xế bốn tiếng", False),
    ("Đưa tôi ra sân bay", False),
    ("Đưa xe đi đăng kiểm chín giờ sáng thứ hai", False),
    ("Nửa tiếng nữa đón tôi ở đây", False),
    ("Take me home", True),
    ("Take me home at 9 pm", True),
    ("Take me to work at 8 am tomorrow", True),
    ("Take me to Phòng gym", True),
    ("Hire a driver for four hours", True),
    ("Take me to the airport", True),
    ("Take my car for inspection at 9 am on Monday", True),
    ("Pick me up here in half an hour", True),
)
results: list[bool] = []


def check(name: str, passed: object, note: object = "") -> None:
    results.append(bool(passed))
    print(f"[{'OK  ' if passed else 'SAI '}] {name}  {'' if passed else note}")


def name_of(kind: str, text: str | None, label: str | None) -> str | None:
    return fold(text or "") if kind == "text" else f"={label}" if kind == "saved" else f"@{kind}"


def shown(end: End | None) -> str | None:
    return end and name_of(end.kind, end.text, end.place.label if end.place else None)


def view(said: Said) -> dict:
    if said.intent == "unknown":
        return {"intent": "unknown"}
    return {
        "intent": said.intent,
        "frm": shown(said.pickup),
        "to": None if said.intent in ("home", "work") else shown(said.dropoff),
        "at": said.at and said.at.strftime("%m-%d %H:%M"),
        "sure": said.at_sure,
        "hours": said.hours,
        "errand": said.errand,
        "other": said.for_other,
    }


def wanted(want: dict) -> dict:
    if want["intent"] == "unknown":
        return {"intent": "unknown"}
    full = {**EMPTY, **want}
    for side in ("frm", "to"):
        if full[side] and full[side][0] not in "@=":
            full[side] = fold(full[side])
    return full


def grade(cases: list[Case]) -> tuple[int, list[str], list[str]]:
    places = [SimpleNamespace(kind=k, label=label) for k, label, _ in SAVED]
    right, wrong, careful = 0, [], []
    for text, raw in cases:
        want = dict(raw)
        now, english = want.pop("now", FRI_2230), want.pop("lang", "vi") == "en"
        want = wanted(want)
        got = view(parse(text, now, places, english))
        if got == want:
            right += 1
            continue
        off = {k for k in got if got[k] != want.get(k)}
        timid = got["intent"] == "unknown" or (off <= {"at", "sure"} and not got["sure"])
        (careful if timid else wrong).append(text)
    return right, wrong, careful


async def person(role: UserRole = UserRole.RIDER) -> tuple[uuid.UUID, httpx.Client]:
    async with SessionFactory() as db:
        number = "09" + "".join(random.choice("0123456789") for _ in range(8))
        user = User(phone=number, full_name="Khách Thử Nói", role=role, phone_verified=True)
        db.add(user)
        await db.commit()
        token = create_access_token(str(user.id), role.value)
    headers = {"Authorization": f"Bearer {token}"}
    return user.id, httpx.Client(base_url=BASE + "/api/v1", timeout=30, headers=headers)


async def count(model: type, *where: object) -> int:
    async with SessionFactory() as db:
        return await db.scalar(select(func.count()).select_from(model).where(*where)) or 0


def sentences() -> None:
    tuned = (MAIN, HARD, DATES, TIMES, MIDWAY)
    for name, cases in zip(
        ("chính", "khó", "ngày hẹn xa", "giờ giấc", "ngày và việc giữa câu"), tuned, strict=True
    ):
        right, wrong, careful = grade(cases)
        check(f"Bộ câu {name}: đúng {right}/{len(cases)}", right == len(cases), [*wrong, *careful])
        check(f"Bộ câu {name}: không câu nào sai mà tưởng đúng", not wrong, wrong)
    right, wrong, careful = grade(HELD_BACK)
    check(
        f"Bộ câu để dành, không sửa theo: đúng {right}/{len(HELD_BACK)}, sai mà tưởng đúng {len(wrong)},"
        f" chịu không hiểu hoặc hỏi lại {len(careful)}",
        right >= HELD_BACK_RIGHT and len(wrong) <= HELD_BACK_WRONG,
    )
    places = [SimpleNamespace(kind=k, label=label) for k, label, _ in SAVED]
    lost = [t for t, en in EXAMPLES if parse(t, FRI_2230, places, en).intent == "unknown"]
    check("Câu ví dụ trong app đều hiểu được", not lost, lost)
    for text in wrong:
        print(f"         sai mà tưởng đúng: {text}")
    for text in careful:
        print(f"         không hiểu hoặc hỏi lại: {text}")


def over_http(one: httpx.Client, other: httpx.Client) -> None:
    for kind, label, address in SAVED:
        spot = {"lat": 16.06, "lng": 108.22}
        one.post("/rider/places", json={"kind": kind, "label": label, "address": address, **spot})

    def say(text: str, who: httpx.Client = one, **more: object) -> dict:
        return who.post("/rider/geo/say", json={"text": text, **more}).json()

    off = []
    for text, want in MAIN + HARD:
        got = say(text, language=want.get("lang", "vi"))
        ends = [
            got[k] and name_of(got[k]["kind"], got[k]["text"], (got[k]["place"] or {}).get("label"))
            for k in ("pickup", "dropoff")
        ]
        full = wanted({k: v for k, v in want.items() if k not in ("now", "lang")})
        seen = {"intent": got["intent"], "frm": ends[0], "to": ends[1], "other": got["for_other"]}
        seen |= {"hours": got["hours"], "errand": got["errand"]}
        if got["intent"] in ("home", "work", "unknown"):
            seen.pop("to")
        if any(v != full.get(k, v) for k, v in seen.items()):
            off.append(text)
    check(f"{len(MAIN + HARD)} câu qua HTTP ra cùng nơi, loại việc, người đi", not off, off)

    now = datetime.now(VN)
    soon = datetime.fromisoformat(say("ba mươi phút nữa đón tôi ở quán Trần")["at"])
    check(
        "Ba mươi phút nữa là đúng 30 phút",
        abs(soon - now - timedelta(minutes=30)) < timedelta(minutes=1),
        soon,
    )
    nine = datetime.fromisoformat(say("Đưa tôi về nhà lúc chín giờ sáng mai")["at"]).astimezone(VN)
    want = (now + timedelta(days=0 if now.hour < 4 else 1)).date()
    check("Chín giờ sáng mai theo giờ Việt Nam", (nine.date(), nine.hour) == (want, 9), nine)
    tokyo = datetime.fromisoformat(say("Đưa tôi về nhà lúc 21 giờ", timezone="Asia/Tokyo")["at"])
    check("Giờ tính theo múi giờ của máy", tokyo.astimezone(VN).hour == 19, tokyo)
    odd = [
        one.post("/rider/geo/say", json={"text": "về nhà", "timezone": z}).status_code
        for z in ("../etc/passwd", "Asia", "", "\x00", "Hoả Tinh")
    ]
    check("Múi giờ lạ không làm sập", set(odd) == {200}, odd)
    far = say("Mười ngày nữa tám giờ sáng đưa tôi ra sân bay")
    near = say("Ba ngày nữa tám giờ sáng đưa tôi ra sân bay")
    check(
        "Ngày quá xa thì hỏi lại giờ và nói đặt trước được mấy ngày",
        (far["at"], far["at_sure"], far["book_ahead_days"])
        == (None, False, settings.SCHEDULE_MAX_DAYS)
        and near["at_sure"]
        and near["book_ahead_days"] is None,
        (far, near),
    )

    home = say("đưa tôi về nhà")["dropoff"]
    check("Nhà lấy từ địa chỉ của chính khách", home["place"]["address"] == SAVED[0][2], home)
    none = say("đưa tôi về nhà", other)
    check(
        "Khách chưa lưu nhà: hiểu là về nhà, không có địa chỉ",
        none["intent"] == "home" and none["dropoff"]["place"] is None,
        none,
    )
    leak = [say(f"đưa tôi tới {label}", other) for _, label, _ in SAVED]
    check(
        "Không lộ địa chỉ đã lưu của người khác",
        all(not (x["dropoff"] or {}).get("place") for x in leak),
        leak,
    )
    spots = [
        say(t)["dropoff"]
        for t in ("đưa tôi về Nguyễn Văn Linh", "đưa tôi về 12 Lê Lợi", "đưa tôi ra sân bay")
    ]
    check(
        "Nơi khách nói chỉ trả lại chữ, không tự chọn điểm",
        all(
            set(x) == {"kind", "text", "place"}
            and x["kind"] == "text"
            and x["text"]
            and x["place"] is None
            for x in spots
        ),
        spots,
    )


def abuse(one: httpx.Client, driver: httpx.Client) -> None:
    def code(**body: object) -> int:
        return one.post("/rider/geo/say", json=body).status_code

    check("Câu quá 200 chữ bị từ chối", code(text="a" * 201) == 422)
    check("Câu trống bị từ chối", code(text="") == 422)
    check(
        "Ngôn ngữ lạ, múi giờ quá dài bị từ chối",
        code(text="a", language="fr") == code(text="a", timezone="a" * 41) == 422,
    )
    junk = [
        "\x00\x1b[31m",
        "\u202eđưa tôi",
        "'; drop table users;--",
        "🚗" * 200,
        "²½٣",
        "ở " * 100,
        "từ a " * 40,
        "đón tôi ở a " * 16,
    ]
    codes = [code(text=t) for t in junk]
    check("Ký tự điều khiển, chữ lạ không làm sập", set(codes) == {200}, codes)
    clean = one.post("/rider/geo/say", json={"text": "đưa\x00 tôi\x1b về\u200b nhà"}).json()
    check("Ký tự điều khiển chen giữa vẫn hiểu", clean["intent"] == "home", clean)
    started = time.perf_counter()
    for t in junk * 5:
        code(text=t)
    each = (time.perf_counter() - started) / len(junk) / 5 * 1000
    check(f"Câu cố ý làm chậm: {each:.0f} ms mỗi câu", each < 200)
    bare = httpx.post(f"{BASE}/api/v1/rider/geo/say", json={"text": "về nhà"})
    check("Chưa đăng nhập bị từ chối", bare.status_code == 401, bare.status_code)
    asked = driver.post("/rider/geo/say", json={"text": "về nhà"})
    check("Tài xế không dùng được", asked.status_code in (401, 403), asked.status_code)
    limits = {
        _resolve_rule(f"/api/v1/rider/geo/{p}", m) for p, m in (("say", "POST"), ("suggest", "GET"))
    }
    spot = {"q": "a", "session": "a" * 16}
    headers = {
        one.post("/rider/geo/say", json={"text": "a"}).headers["x-ratelimit-limit"],
        one.get("/rider/geo/suggest", params=spot).headers["x-ratelimit-limit"],
    }
    check(
        "Giới hạn lượt chung với tìm địa chỉ", len(limits) == len(headers) == 1, (limits, headers)
    )


async def main() -> int:
    sentences()
    one_id, one = await person()
    _, other = await person()
    _, driver = await person(UserRole.DRIVER)
    trips = await count(Trip)
    over_http(one, other)
    abuse(one, driver)
    secret = f"quán bí mật {uuid.uuid4().hex}"
    for path in ("/rider/geo/say", "/geo/say", "/rider/geo/say/"):
        await asyncio.to_thread(one.post, path, json={"text": f"đưa tôi tới {secret}"})
    kept = await count(AuditLog, AuditLog.actor_id == one_id, AuditLog.path.like("%geo/say%"))
    named = await count(AuditLog, cast(AuditLog.payload, String).like(f"%{secret[-32:]}%"))
    check("Nhật ký không giữ câu khách nói", kept == named == 0, (kept, named))
    proof = await count(AuditLog, AuditLog.actor_id == one_id, AuditLog.path.like("%places%"))
    check("Nhật ký vẫn chạy cho việc khác", proof == len(SAVED), proof)
    check("Không câu nào tạo ra chuyến", await count(Trip) == trips)
    await engine.dispose()
    print(f"\n{sum(results)}/{len(results)} đạt")
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
