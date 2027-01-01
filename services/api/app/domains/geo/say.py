import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from functools import cache, lru_cache
from typing import Literal, Protocol

Intent = Literal["home", "work", "saved", "place", "hourly", "errand", "unknown"]
Errand = Literal["inspection", "maintenance", "wash", "charging"]
EndKind = Literal["here", "home", "work", "saved", "text"]


class Saved(Protocol):
    @property
    def kind(self) -> str: ...
    @property
    def label(self) -> str: ...


@dataclass(frozen=True)
class End:
    kind: EndKind
    text: str | None = None
    place: Saved | None = None


@dataclass(frozen=True)
class Said:
    intent: Intent
    pickup: End | None = None
    dropoff: End | None = None
    at: datetime | None = None
    at_sure: bool = True
    hours: int | None = None
    errand: Errand | None = None
    for_other: bool = False


@dataclass
class When:
    clocks: list[tuple[int, int, str | None]] = field(default_factory=list)
    period: str | None = None
    day: date | None = None
    weekday: bool = False
    late: bool = False
    relative: timedelta | None = None
    vague: bool = False
    rough: bool = False


UNKNOWN = Said("unknown")
TONES = "\u0300\u0301\u0303\u0309\u0323"
UNITS = {
    "mot": 1, "hai": 2, "ba": 3, "bon": 4, "tu": 4, "nam": 5, "lam": 5, "nham": 5,
    "sau": 6, "bay": 7, "tam": 8, "chin": 9,
}  # fmt: skip
UNIT = "một|mốt|hai|ba|bốn|tư|năm|lăm|nhăm|sáu|bảy|bẩy|tám|chín"
NUM = (
    rf"(?:\d{{1,3}}|(?:hăm|băm) (?:{UNIT})|(?:{UNIT}) (?:mươi|chục)(?: (?:{UNIT}))?"
    rf"|(?:{UNIT}) (?:mốt|lăm|nhăm)|mười(?: (?:{UNIT}))?|chục|{UNIT})"
)
PERIOD = "sáng sớm|sáng|trưa|chiều|tối|đêm|khuya"
DEFAULT_HOUR = {"sang": 8, "trua": 12, "chieu": 14, "toi": 19, "dem": 22, "khuya": 23}
SELF = (
    "chúng tôi|chúng mình|tụi tôi|tụi mình|bọn tôi|bọn mình|vợ chồng(?: (?:tôi|mình|em|anh|tui))?"
    "|(?:hai |ba )?(?:mẹ|cha|bố|ba) con(?: (?:tôi|mình|em|tui))?|cả nhà(?: (?:tôi|mình|em))?"
    "|tôi|mình|tui|tao|tớ|em|anh|chị|cháu|con|cô|chú|bác"
)
MINE = "(?: (?:của )?(?:tôi|mình|em|tui|anh|cháu|con|@))?"
GO = "về|dìa|tới|đến|đi|ra|qua|sang|lên|xuống|vô|vào|lại|ghé"
AT = "ở|tại|từ|trước|ngay|bên|chỗ|ngoài|trong|gần"
RIDE = "đưa|chở|cho|đón|rước"
PARKED = "để|đậu|đỗ|gửi|nằm"
NOT_NAME = (
    f"{GO}|{AT}|{RIDE}|với|nhé|nha|lúc|xin|đặt|gọi|thuê|một|hỏi|cần|muốn|kêu|tài|xe|lái|giùm|dùm|hộ|giúp"
    "|đang|phải|định|sẽ|có|không|nhanh|lẹ|mau|gấp|quay|được|chuyến|người|chiếc|này|ơi"
)
OTHER = (
    r"ba(?! (?:người|đứa|con)\b)|bố|cha|tía|mẹ|má|vợ|chồng|người (?:yêu|nhà|thân|quen)"
    r"|bạn(?: (?:trai|gái|thân))?|sếp|khách(?: hàng)?|đối tác|(?:ông|bà)(?: (?:nội|ngoại|xã))?"
    r"|con (?:trai|gái)|(?:anh|chị|em|cô|chú|bác|dì|cậu|cháu|con|bé) (?:trai|gái|họ|rể|dâu|tôi|mình|tui)"
    rf"|(?:anh|chị|em|cô|chú|bác|dì|cậu|bé) (?!(?:{NOT_NAME})\b)[^\W\d_]+"
)
AFTER_MINUTE = rf"{PERIOD}|mai|nay|hôm|ngày|bữa|thứ|chủ|tôi|mình|em|{RIDE}|về|đi|tới|đến|ra|đặt|gọi|tại|ở|từ|thuê|nhé|nha"
SAYS_NOTHING = "(?:một |1 )?(?:tài xế|bác tài|tài|xe)|đâu|đâu đó|chơi|nhậu|ăn|ăn uống|uống|ngủ|dạo|dạo phố|công tác|họp|học|đám cưới|ăn cưới|việc|vệ sinh|công việc|công chuyện|đón|thôi|nhanh|sớm"
PLACE_NOUN = (
    r"\d+[a-z]?(?:/\d+)* \D|(?:quán|tiệm|chợ|sân bay|bệnh viện|khách sạn|nhà hàng|nhà thờ|nhà ga|nhà hát|cầu"
    r"|đường|ngã ba|ngã tư|công viên|trường|chung cư|ga|bến xe|siêu thị|toà nhà|tòa nhà|bãi biển|biển"
    r"|trung tâm|vincom|resort|karaoke|kiệt|hẻm|số \d+|chùa|phường|quận) ?\w"
)
LEAD_IN = r"(?:ờ|ờm|à|ừ|ừm|ơ|ê|nè|này|alo|a lô|dạ|ok|(?:goan|go an|gô an|em|anh|bạn|chị|chú|bác|tài xế) (?:ơi|à))"
TAIL = (
    r"giùm|dùm|giúp|nhé|nhen|nghen|nghe|hen|với|ạ|cái|nào|đi|luôn|liền|ngay|gấp|nhanh|thôi|đó|hả"
    r"|(?:(?:giá|hết|mất|thì|là) )*(?:bao nhiêu|nhiêu)(?: tiền)?|(?:có )?được (?:không|hông|hok|ko)|không|hông|(?:cho|giùm|dùm|giúp|hộ) (?:tôi|mình|em|anh|tui|@)"
)
AFTER = "(?<!tuần )(?<!hôm )(?<!ngày )(?<!tháng )sau"
LUNAR = (
    rf"\b(?:ngày )?(?:(?:mùng|mồng) {NUM}|(?<!chợ )(?<!hoa )rằm)(?: (?:này|tới))?"
    rf"(?: tháng (?:giêng|chạp|{NUM}))?(?: (?:âm lịch|âm|tết))?\b"
    r"|\b(?:ngày \d+ )?(?:tháng (?:giêng|chạp|\d+) )?âm lịch\b|\btháng (?:giêng|chạp)\b|\bgiao thừa\b"
    r"|(?<!chợ )(?<!hoa )\b(?:(?:dịp|hôm|ngày) )?tết\b(?: (?:này|tây|nguyên đán|dương lịch))?"
)
EVENT = (
    r"\b(?:xong(?! rồi (?:chở|đưa|cho|cần|về)\b)|khi|rảnh|(?:bữa|ngày|hôm|chừng|chiều|tối|sáng) nào|hết (?:trận|phim|tiệc|ca|giờ|việc|nhạc|show|độ|buổi|đám)|tàn (?:tiệc|cuộc)|nghỉ làm)\b"
    r"|\btan (?:tiệc|làm|ca|học|sở|hội|trận|việc|trường|cưới|cuộc|tầm|đám|họp)\b"
    rf"|\b{AFTER} (?:tiệc|trận|bữa|buổi|đám|cuộc|ca|phim)\b|\blúc (?!\|)\S"
    rf"|(?<!\|) thì (?:{RIDE}|về|gọi|đặt|kêu)\b"
)
DAY_AHEAD = {"mai": 1, "mot": 2, "kia": 2}
SPEAKER = (
    r"(?:^|\b(?:tôi|mình|tui|tớ|tao|cần|muốn|phải|định|tính|sớm|thì|là|vào|xe|xế|đặt|hẹn|để)|@) $"
)
NAME_BEFORE = (
    r"\b(?:hoàng|bạch|thanh|trúc|hồng|xuân|phương|tuyết|ngọc|quỳnh|quán|tiệm|phố|đường|hoa|tên) $"
)
NAME_AFTER = r"^ (?:chí thọ|dịch|hắc đế|lão bạng|anh đào|linh|xuân thưởng|am|thúc loan|đăng chơn|động|châu|văn|lâm)\b"
LEFT_VI = (
    r"(?<!chợ )(?<!phố )\bđêm\b|\b(?:trưa|chiều|khuya|tuần|tết|rằm|giáng sinh|noel|nghỉ lễ|ngày lễ|(?:năm|sang) (?:sau|tới|năm)|mùng|mồng|âm lịch|giờ|hôm|phút)\b"
    r"|\btháng\b|(?:^|\| )(?:mốt|kia)\b|\b(?:mốt|kia)(?= \||$)"
)
STREET_DATE = (
    rf"\b(?:về|tới|đến|qua|ra|lên|xuống|ở|tại|đường|số|\d+)(?: đường)? {NUM} tháng {NUM}\b"
    r"|\bcách mạng tháng \S+"
)
LEFT_EN = (
    r"\b(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve) (?:oh five|ten|fifteen|twenty|twenty five|thirty|thirty five|forty|forty five|fifty|fifty five)(?= ?(?:$|\|))"
    r"|\b(?:tomorrow|today|tonight|morning|afternoon|evening|midnight|noon|weekend|weeks?|months?|days?"
    r"|hours?|minutes?|am|pm|past|hundred|quarter|half|once|finish\w*|ends?|soon|o'?clock|\d+ish|lunar|tet|new year|christmas|easter|holidays?|year|later|after|before|monday|tuesday|wednesday|thursday"
    r"|friday|saturday|sunday)\b|\bnight\b(?! market)|\bat (?:dawn|dusk|sunrise|sunset|breakfast|lunch|dinner)\b|\bhome (?:at )?\d"
)
ERRANDS: tuple[tuple[Errand, str], ...] = (
    ("inspection", r"đăng ki[ểế]m|đi kiểm định|kiểm định xe|khám xe"),
    ("wash", "rửa xe|rửa|vệ sinh xe"),
    (
        "maintenance",
        "bảo dưỡng|bảo trì|bảo hành|thay nhớt|thay dầu|thay lốp|thay vỏ|vá lốp|vá vỏ|sửa chữa|sửa xe|sửa",
    ),
    ("charging", "sạc điện|sạc pin|sạc xe|sạc đầy|sạc"),
    ("maintenance", "gara|ga ra"),
)
CAR = (
    r"(?:đưa|mang|đem|lái|chạy|lấy|đánh|cho|nhận)(?: (?:giùm|dùm|giúp|hộ))?(?: @)?(?: (?:chiếc|cái|con))?"
    r" (?:xe|ô tô|oto|xế)"
)
STATION = r"(?:trạm|trung tâm|chỗ|tiệm|điểm|bãi|trụ) (?:đăng ki[ểế]m|sạc|rửa xe|sửa xe)|gara|ga ra"
GENERIC_STOP = {
    "tram", "trung", "tam", "cho", "tiem", "diem", "bai", "tru", "dang", "kiem", "sac", "dien", "rua",
    "xe", "sua", "gara", "ga", "ra", "gan", "nhat", "day", "nao", "cung", "duoc", "hang",
}  # fmt: skip


def _fold(text: str) -> str:
    flat = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    return "".join(ch for ch in flat if not unicodedata.combining(ch))


@cache
def _rx(pattern: str, accented: bool) -> re.Pattern[str]:
    if accented:
        return re.compile(pattern)
    return re.compile(re.sub(r"(\\.)|([^\\]+)", lambda m: m[1] or _flat(m[2]), pattern))


def _flat(text: str) -> str:
    flat = unicodedata.normalize("NFD", text.replace("đ", "d"))
    return "".join(ch for ch in flat if not unicodedata.combining(ch))


class Line:
    def __init__(self, text: str) -> None:
        self.text = text
        self.low = text.lower()
        self.accented = _fold(text) != self.low

    def find(self, pattern: str) -> re.Match[str] | None:
        return _rx(pattern, self.accented).search(self.low)

    def count(self, pattern: str) -> int:
        return len(_rx(pattern, self.accented).findall(self.low))

    def put(self, start: int, end: int, new: str) -> None:
        text, low = (
            re.sub(r"(?:\| ?)+", "| ", f"{s[:start]} {new} {s[end:]}")
            for s in (self.text, self.low)
        )
        self.text, self.low = (" ".join(s.split()) for s in (text, low))

    def drop(self, pattern: str, new: str = "") -> bool:
        hit = self.find(pattern)
        if hit:
            self.put(*hit.span(), new)
        return hit is not None

    def part(self, start: int, end: int | None = None) -> "Line":
        out = Line(self.text[start:end].strip())
        out.accented = self.accented
        return out


def clean(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = "".join(" " if unicodedata.category(ch)[0] in "CZ" else ch for ch in text)
    text = re.sub(r"(?<=\d)\.(?=\d\d\b)", ":", text)
    text = re.sub(r"[^\w\s/:'’\-]|(?<!\d)[:/]|[:/](?!\d)", " ", text).replace("’", "'")
    text = re.sub(r"[_|@]", " ", text)
    text = "".join(ch if len(ch.lower()) == 1 else " " for ch in text)
    return " ".join(text.split())


def number(words: str) -> int:
    if words.isdigit():
        return int(words)
    total = 0
    for w in _fold(words).split():
        if w in ("muoi", "chuc"):
            total = max(total, 1) * 10
        elif w in ("ham", "bam"):
            total = 20 if w == "ham" else 30
        elif 0 < total < 10:
            total = total * 10 + UNITS[w]
        else:
            total += UNITS[w]
    return total


def _hour(hour: int, period: str | None) -> int:
    if period in ("sang", "sang som"):
        return 0 if hour == 12 else hour
    if period == "trua":
        return hour + 12 if hour < 10 else hour
    if period == "chieu":
        return hour + 12 if hour < 12 else hour
    if period in ("toi", "dem", "khuya"):
        return hour + 12 if 5 < hour <= 12 or (hour == 5 and period == "toi") else hour
    return hour


def resolve(when: When, now: datetime) -> tuple[datetime | None, bool]:
    if when.relative is not None:
        return (now + when.relative).replace(second=0, microsecond=0), True
    if when.vague:
        return None, False
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    base = today if when.day is None else today + (when.day - now.date())
    night = when.clocks and (when.clocks[0][2] or when.period) in ("toi", "dem", "khuya")
    small_hours = now.hour < 4 and when.day is not None and (when.day - now.date()).days == 1
    if small_hours and not when.weekday:
        base = today
    period = when.period
    if not when.clocks:
        if period:
            at = base + timedelta(hours=DEFAULT_HOUR[period.split()[0]])
            return (at, False) if at > now else (None, False)
        if when.day is None or when.day == now.date():
            return None, True
        return base + timedelta(hours=8), False
    hour, minute, own = when.clocks[0]
    period = own or period
    if hour > 24 or not 0 <= minute < 60:
        return None, False
    soon = now.hour < 4 and when.day is not None and 0 < (when.day - now.date()).days < 3
    sure = (
        (period is not None or hour == 0 or hour > 12)
        and (when.weekday or not soon)
        and not when.vague
    )
    sure = sure and len(when.clocks) == 1 and not when.rough
    if period is None and 0 < hour <= 12:
        options = [base + timedelta(hours=hour, minutes=minute)]
        if when.day is None or when.day == now.date():
            options.append(options[0] + timedelta(hours=12))
        if when.day is None:
            options.append(options[0] + timedelta(days=1))
        later = [o for o in options if o > now]
        return (later[0] if later else None), False
    sure = sure and not (now.hour < 5 and hour in (0, 12, 24) and night)
    hour = _hour(hour % 24 if hour == 24 else hour, period)
    at = base + timedelta(hours=hour, minutes=minute)
    if when.day is not None and hour < 5 and night:
        if now.hour < 5 and when.day == now.date():
            if at > now:
                return at, sure
            sure = False
        at, sure = at + timedelta(days=1), sure and when.day == now.date()
    if when.day is None:
        return (at if at > now else at + timedelta(days=1)), sure
    if when.weekday and when.day == now.date():
        return (at, False) if at > now else (at + timedelta(days=7), sure)
    return (at, sure) if at > now else (None, False)


def _weekday(now: datetime, weekday: int, next_week: bool) -> date:
    if next_week:
        return now.date() + timedelta(days=7 - now.weekday() + weekday)
    return now.date() + timedelta(days=(weekday - now.weekday()) % 7)


def _month_day(now: datetime, day: int, month: int | None) -> date | None:
    year, asked = now.year, month or now.month
    for _ in range(13):
        try:
            found = date(year, asked, day)
        except ValueError:
            found = None
        if found and found >= now.date():
            return found
        if month:
            if year > now.year:
                return None
            year += 1
        else:
            year, asked = (year + 1, 1) if asked == 12 else (year, asked + 1)
    return None


def _day_word(line: Line) -> tuple[re.Match[str], bool] | None:
    for hit in re.finditer(r"\b(?:mai|mốt|mot|kia)\b", line.low):
        before, after = line.part(0, hit.start()), line.part(hit.end())
        before.low, after.low = f"{before.low} ".lstrip(), f" {after.low}"
        clear = bool(before.find(SPEAKER))
        if hit[0] != "mai" and (
            not re.match(
                r" (?:về|đi|ra|tới|đến|qua|lên|xuống|đưa|chở|đón|rước|@)(?= |$)", after.low
            )
            if line.accented
            else not re.match(
                r" (?:ve|di|ra|toi|den|qua|len|xuong|dua|cho|don|ruoc|@)(?= |$)", after.low
            )
        ):
            continue
        if hit[0] != "mai" and (not clear or (line.accented and hit[0] == "mot")):
            continue
        inside = before.low.strip()[-1:] not in ("", "|")
        named = (inside and line.text[hit.start()].isupper()) or before.find(NAME_BEFORE)
        if clear and not after.find(NAME_AFTER):
            return hit, True
        if not named and not after.find(NAME_AFTER):
            return hit, False
    return None


def _when_vi(line: Line, now: datetime) -> When:
    when = When()
    line.drop(r"(?<=giờ )nửa(?= đêm\b)")
    line.drop(r"^giờ(?= \D)")
    while line.drop(LUNAR, "|"):
        when.vague = True
    about = rf"(?:(?:khoảng|tầm|chừng|cỡ|độ|trong|{AFTER}|vòng) )*"
    span = (
        rf"(?:(?P<h>{NUM}|nửa) ?(?:tiếng|giờ|h)(?: đồng hồ)?(?P<half> rưỡi)?)?"
        rf" ?(?:(?P<m>{NUM}) ?(?:phút|ph|p))?"
    )
    for tail in (
        rf"\b{about}(?=\S){span} (?:nữa|nửa)\b",
        rf"\b{AFTER} (?=\S){span.replace('tiếng|giờ|h', 'tiếng')}(?= |$)",
    ):
        hit = line.find(tail)
        if hit and (hit["h"] or hit["m"]):
            half = _fold(hit["h"] or "") == "nua"
            minutes = 30 if half else 60 * number(hit["h"]) if hit["h"] else 0
            minutes += (30 if hit["half"] else 0) + (number(hit["m"]) if hit["m"] else 0)
            when.relative = timedelta(minutes=minutes)
            line.put(*hit.span(), "|")
            return when
    if line.drop(r"\b(?:một )?(?:chút|tí|xíu|lát|hồi|chốc|lúc)(?: xíu)? (?:nữa|nửa)\b", "|"):
        when.vague = True
    if not line.find(r"\bthứ \S+|\bchủ nhật\b") and line.drop(
        r"\b(?:(?:đầu|giữa|cuối) )?(?:tuần|tháng) (?:sau|tới)\b|\bcuối tuần(?: này)?\b", "|"
    ):
        when.vague = True
    if line.drop(
        r"\b(?:(?:sáng|trưa|chiều|tối) )?(?:hôm|ngày|bữa) sau\b|\bmai (?:mốt|này|kia)\b", "|"
    ):
        when.vague = True
    if line.drop(
        rf"(?:^|(?<=\| ))(?:chút|lát|tí|xíu|chốc)(?= (?:{RIDE}|{GO}|tôi|mình|@|gọi|đặt)(?: |$))"
        r"|\b(?:chút|lát|chốc)(?= (?:đón|đưa|chở|rước)\b)",
        "|",
    ):
        when.vague = True
    if line.drop(r"\b(?:(?:lúc|vào|tới) )?nửa đêm\b(?: nay\b)?", "|"):
        when.clocks.append((0, 0, "dem"))
        when.rough = True
    days_on = rf"\b(?:(?:khoảng|tầm|chừng|sau|trong|độ) )*(?P<n>{NUM}) (?P<u>ngày|bữa|hôm|tuần|tháng) (?:nữa|nửa)\b"
    if hit := line.find(days_on):
        ahead = number(hit["n"]) * (7 if _fold(hit["u"]) == "tuan" else 1)
        when.vague = when.vague or _fold(hit["u"]) == "thang"
        when.day = now.date() + timedelta(days=ahead)
        line.put(*hit.span(), "|")
    line.drop(r"\b(?:ngay )?(?:bây giờ|lập tức|lúc này|giờ này)\b", "|")
    line.drop(rf"\b(?:liền|luôn|gấp|ngay)(?= (?:{GO}|{RIDE})\b)")

    lead = (
        r"(?:(?:lúc|hồi|vào|khoảng|tầm|cỡ|chừng|đúng|bắt đầu|từ|đến|tới"
        rf"|(?P<rough>trước|{AFTER})) )*"
    )
    period = rf"(?: (?:buổi )?(?P<per>{PERIOD})\b(?! hôm qua))?"
    clock = (
        rf"(?<![\w/:-]){lead}(?:(?P<h1>\d{{1,2}}) ?(?:h|g|:)(?P<m1>\d{{2}})(?: phút)?\b"
        rf"|(?P<h2>{NUM}) ?(?:giờ|h|g)\b(?! đồng hồ)(?: đúng| rồi)?"
        rf"(?: (?P<less>kém |thiếu )?(?P<m2>{NUM})(?: ?(?:phút|p)\b|(?= (?:{AFTER_MINUTE}|\|)|$))"
        r"|(?P<half> rưỡi))?"
        rf"|(?P<h3>{NUM}) rưỡi\b){period}"
    )
    while (hit := line.find(clock)) and len(when.clocks) < 3:
        hour = number(hit["h1"] or hit["h2"] or hit["h3"])
        minute = number(hit["m1"] or hit["m2"]) if hit["m1"] or hit["m2"] else 0
        minute = 30 if hit["half"] or hit["h3"] else minute
        if hit["less"]:
            hour, minute = (hour or 24) - 1, 60 - minute
        said = _fold(hit["per"]) if hit["per"] else None
        if said == "toi" and not line.accented:
            follow = line.low[hit.end() :]
            if re.match(r" (?:ve|di|can|muon|dang|o|ra)\b", follow):
                when.vague = True
        when.clocks.append((hour, minute, said))
        when.rough = when.rough or bool(hit["rough"])
        line.put(*hit.span(), "|")

    names = r"hai|ba|tư|năm|sáu|bảy|bẩy|[2-7]"
    follow = rf"(?:\||lúc|tầm|khoảng|sớm|{PERIOD}|tôi|mình|em|đặt|gọi|thuê|nhớ|lái|mang|đem|rửa|sạc|{RIDE}|{GO}|{AT})"
    day = (
        rf"(?:\b(?:buổi )?(?P<per>{PERIOD}|sớm) )?(?:\b(?:vào )?(?:"
        rf"(?P<far>(?:ngày|bữa|hôm) (?:mốt|kia))|(?P<next>(?:ngày|bữa|hôm) mai)|(?P<now>(?:hôm|bữa|ngày) nay)"
        rf"|thứ (?P<wd>{names})|(?P<sun>chủ nhật|cn)"
        rf"|ngày (?P<d>\d{{1,2}})(?:(?: tháng |/)(?P<mo>\d{{1,2}}))?)"
        rf"(?: (?P<week>tuần (?:sau|tới))| này| tới(?= \||$))?\b)"
    )
    bare = (
        rf"(?:\b(?:buổi )?(?P<per>{PERIOD}) |\| |^|(?<=nhà )|(?<=công ty ))"
        rf"(?P<word>mai|nay|mốt|kia)(?= {follow}|$)"
        rf"|\b(?P<per2>{PERIOD}|sớm) (?P<word2>mai|nay|mốt|kia)\b"
    )
    short = rf"(?:^|(?<=\| ))(?P<d>\d{{1,2}})(?:/| tháng )(?P<mo>\d{{1,2}})(?= {follow}|$)"
    if hit := line.find(short):
        when.day = _month_day(now, int(hit["d"]), int(hit["mo"]))
        when.vague = when.vague or when.day is None
        line.put(*hit.span(), "|")
    elif hit := line.find(day):
        when.period = _fold(hit["per"]) if hit["per"] else None
        if hit["far"] or hit["next"] or hit["now"]:
            when.day = now.date() + timedelta(days=2 if hit["far"] else 1 if hit["next"] else 0)
        elif hit["d"]:
            when.day = _month_day(now, int(hit["d"]), int(hit["mo"]) if hit["mo"] else None)
            when.vague = when.vague or when.day is None
        else:
            name = hit["wd"]
            index = 6 if not name else int(name) - 2 if name.isdigit() else UNITS[_fold(name)] - 2
            when.day, when.weekday = _weekday(now, index, bool(hit["week"])), True
        line.put(*hit.span(), "|")
    elif hit := line.find(bare):
        per = hit["per"] or hit["per2"]
        when.period = _fold(per) if per else None
        word = _fold(hit["word"] or hit["word2"])
        when.day = now.date() + timedelta(days={"nay": 0, "mai": 1}.get(word, 2))
        line.put(*hit.span(), "|")
    elif found := _day_word(line):
        hit, clear = found
        if clear or line.part(hit.end()).find(rf"^(?:{follow}|$)"):
            when.day = now.date() + timedelta(days=DAY_AHEAD[_fold(hit[0])])
            when.rough = when.rough or not clear
            line.put(*hit.span(), "|")
    if when.period == "som":
        when.period = "sang"
    if (
        when.period is None
        and (hit := line.find(rf"(?:^|\| )(?P<per>{PERIOD})(?= \||$)"))
        or (
            when.period is None
            and line.accented
            and (hit := line.find(rf"^(?P<per>{PERIOD})(?= (?:{RIDE}|đặt|gọi|thuê|tôi|mình)\b)"))
        )
    ):
        when.period = _fold(hit["per"])
        line.put(*hit.span(), "|")
    return when


def _tokens(text: str, accented: bool) -> list[str]:
    out = []
    for word in text.lower().split():
        if not accented:
            word = _fold(word)
        parts = unicodedata.normalize("NFD", word)
        tone = "".join(ch for ch in parts if ch in TONES)
        word = unicodedata.normalize("NFC", "".join(ch for ch in parts if ch not in TONES)) + tone
        out.append(word)
    return out


@lru_cache(maxsize=2)
def _same_words(accented: bool) -> dict[str, str]:
    pairs = (("bố", "ba"), ("cha", "ba"), ("tía", "ba"), ("má", "mẹ"))
    return {_tokens(a, accented)[0]: _tokens(b, accented)[0] for a, b in pairs}


def _key(text: str, accented: bool) -> list[str]:
    same = _same_words(accented)
    drop = set(_tokens("của tôi mình", accented))
    return [same.get(w, w) for w in _tokens(clean(text), accented) if w not in drop]


def match_saved(text: str, accented: bool, places: Sequence[Saved]) -> Saved | None:
    exact, starts = [], []
    for place in places:
        both = accented and _fold(place.label) != place.label.lower()
        said, label = _key(text, both), _key(place.label, both)
        if said and said == label:
            exact.append(place)
        elif len(said) > 1 and label[: len(said)] == said:
            starts.append(place)
    found = exact or starts
    return found[0] if len(found) == 1 else None


def _own(kind: Literal["home", "work"], places: Sequence[Saved]) -> End:
    return End(kind, place=next((p for p in places if p.kind == kind), None))


def _saved_end(place: Saved) -> End:
    kind: EndKind = "home" if place.kind == "home" else "work" if place.kind == "work" else "saved"
    return End(kind, place=place)


def _unread(line: Line, words: str, places: Sequence[Saved]) -> bool:
    rest = line.part(0)
    for place in places:
        at = rest.low.find(place.label.lower())
        if at >= 0:
            rest.put(at, at + len(place.label), "|")
    while rest.drop(STREET_DATE):
        pass
    if words is LEFT_VI and (rest.find(EVENT) or _day_word(rest)):
        return True
    return bool(rest.find(words) or (rest.accented and rest.find(r"\b(?:sáng|tối|mơi)\b")))


def _trim(line: Line) -> None:
    while line.find(rf"^(?:{LEAD_IN}|\|) ") and line.drop(rf"^(?:{LEAD_IN}|\|) "):
        pass
    extra = r"|nha|nhá|hộ|đấy" if line.accented else "|(?<=nha )nha"
    while line.drop(rf"(?:^| )(?:{TAIL}{extra}|\|)$"):
        pass


def _end_vi(line: Line, places: Sequence[Saved]) -> End | None:
    _trim(line)
    if not line.text:
        return None
    if line.find(
        rf"^(?:(?:{AT}) )*(?:đây|này|chỗ này|(?:tôi|@) đang (?:đứng|ngồi|ở)"
        r"|vị trí (?:này|hiện tại|của tôi))$"
    ):
        return End("here")
    if saved := match_saved(line.text, line.accented, places):
        return _saved_end(saved)
    if line.find(rf"^(?:(?:ở|tại) )?(?:căn )?nhà(?: riêng)?{MINE}$"):
        return _own("home", places)
    if line.find(
        rf"^(?:(?:ở|tại) )?(?:công ty|cty|chỗ làm|nơi làm|cơ quan|văn phòng|sở làm|làm)(?: việc)?{MINE}$"
    ):
        return _own("work", places)
    line.drop(r"^(?:(?:ở|tại|chỗ|cái) )+" if line.accented else r"^(?:(?:ở|tại) )+")
    line.drop(r"^nhà (?:(?:tôi|mình|em|anh) )?(?:(?:ở|tại|số) |(?=\d))(?:số )?")
    if not line.find(r"^số \d") and (hit := line.find(rf"^số (?P<n>{NUM})(?= \D)")):
        line.put(*hit.span(), str(number(hit["n"])))
    line.drop(r"^số (?=\d)")
    compound = (
        rf"^(?P<n>(?:{UNIT}) (?:mươi|chục)(?: (?:{UNIT}))?|(?:{UNIT}) (?:mốt|lăm|nhăm)|mười(?: (?:{UNIT}))?)"
        r"(?= (?!tháng|(?:"
        rf"{UNIT}) )\D)"
    )
    if hit := line.find(compound):
        line.put(*hit.span(), str(number(hit["n"])))
    if not line.text or line.find(rf"^(?:{SAYS_NOTHING})$") or not re.search(r"\w\w", line.text):
        return None
    if saved := match_saved(line.text, line.accented, places):
        return _saved_end(saved)
    return End("text", text=line.text)


def _pickup_vi(line: Line, places: Sequence[Saved]) -> End | None:
    stop = rf"(?= (?:\||{RIDE}|{GO}|muốn|cần|đặt|gọi|kêu|thuê|lái|mang|đem|chạy)(?: |$)|$)"
    named = rf"(?P<x>(?:(?:quán|nhà hàng|tiệm) (?:{GO}) \S+|\S+?)(?: \S+?)*?)"
    shapes = (
        rf"\bxe (?:(?:của )?(?:tôi|mình|em|tui|@) )?(?:đang )?(?:{PARKED})(?: (?:{AT}))* {named}{stop}",
        rf"\b(?:{PARKED}) xe(?: (?:{AT}))+ {named}{stop}",
        rf"(?:^|\b(?:{RIDE}) |(?<=\| ))(?:tôi |mình |em |@ )?đang (?:ở|ngồi|đứng|nhậu)(?: (?:ở|tại))? {named}{stop}",
        rf"(?:^|(?<=\| )|(?<=xe ))(?:{GO})(?: (?:{GO}))* {named} (?:đón|rước|lấy|nhận)(?: @| xe)(?= |$)",
        rf"\b(?:đón|rước|lấy|nhận)(?: @)?(?: xe)?(?: \|)?(?: (?:{AT}))+ {named}{stop}",
        rf"\b(?:đón|rước) @ (?!(?:{GO}|{RIDE}|\|)\b){named}{stop}",
        rf"\btừ {named}(?= (?:\||{GO}|{RIDE}|lái|mang|đem)(?: |$)|$)",
        rf"^(?:ở|tại) {named}(?= (?:{RIDE}|{GO})\b)",
    )
    for shape in shapes:
        hit = line.find(shape)
        if hit:
            end = _end_vi(line.part(*hit.span("x")), places)
            if end:
                line.put(*hit.span(), "|")
                return end
    return None


def _errand_vi(line: Line, places: Sequence[Saved]) -> tuple[Errand, End | None, End | None] | None:
    found: tuple[Errand, re.Match[str]] | None = None
    for kind, words in ERRANDS:
        if hit := line.find(rf"\b(?:{words})\b"):
            found = kind, hit
            break
    if not found:
        return None
    fetch = line.find(
        rf"\b(?:lấy|nhận|đón) xe (?:ở|tại|từ) \S+(?: \S+)*?(?= (?:{GO}|đưa|mang|đem)\b)"
    )
    every = "|".join(words for _, words in ERRANDS)
    if fetch and not line.part(fetch.end()).find(rf"\b(?:{every})\b"):
        return None
    with_car = bool(line.find(rf"\b{CAR}\b"))
    if not with_car:
        if line.find(rf"\b(?:{RIDE}) @ (?!(?:đi )?(?:{found[1][0]})\b)"):
            return None
        if line.find(rf"(?:^|\b(?:{GO}) )(?:{STATION})\b"):
            return None
    start = None
    for shape in (
        r"\b(?:từ|tới|đến|qua|ghé|ở|tại|lại) (?P<x>\S+(?: \S+)*?) (?:lấy|đón|nhận|đưa|mang|đem)(?: xe)?(?= |$)",
        rf"\b(?:lấy|nhận|đón) xe (?:ở|tại|từ) (?P<x>\S+(?: \S+)*?)(?= (?:{GO}|đưa|mang|đem)\b)",
        rf"\bxe từ (?P<x>\S+(?: \S+)*?)(?= (?:{GO})\b)",
    ):
        if hit := line.find(shape):
            start = _end_vi(line.part(*hit.span("x")), places)
            if start:
                line.put(*hit.span(), "|")
                break
    words = dict(ERRANDS[:4])[found[0]]
    stop = None
    for shape in (
        rf"\b(?:{words}|xe)\b.*?\b(?:ở|tại|bên|chỗ|tới|đến|qua|ra|vô|vào|lên|xuống) (?P<x>[^|]+)",
        rf"\bđi (?P<x>(?:{STATION}) [^|]+)",
    ):
        if hit := line.find(shape):
            place = line.part(*hit.span("x"))
            place.drop(rf" (?:để )?(?:đi )?(?:{words})$")
            if set(_fold(place.text).split()) - GENERIC_STOP:
                stop = _end_vi(place, places)
    return found[0], start, stop


def _hours_vi(line: Line) -> tuple[bool, int | None]:
    hit = line.find(
        rf"\b(?:(?:trong|khoảng|tầm|chừng|cỡ|vòng) )*(?P<n>{NUM}|nửa) ?(?:tiếng|giờ|h)(?: đồng hồ)?\b(?P<half> rưỡi)?(?: nữa)?"
    )
    if hit and not (_fold(hit[0]).endswith("gio") or _fold(hit[0]).endswith("h")):
        half = _fold(hit["n"]) == "nua" or bool(hit["half"])
        hours = None if half else number(hit["n"])
        line.put(*hit.span(), "|")
        return True, hours if hours and 0 < hours <= 24 else None
    return bool(
        line.drop(r"\b(?:theo|tính) (?:giờ|tiếng)\b|\b(?:cả|nửa) (?:ngày|buổi)\b", "|")
    ), None


def _people_vi(line: Line) -> bool:
    give = rf"(?P<v>\b(?:{RIDE}|hộ|giùm|dùm|giúp))"
    if hit := line.find(rf"{give} (?:{NUM}|cả|mấy) (?:người|đứa)\b"):
        line.put(*hit.span(), f"{hit['v']} @")
    family = SELF.split("|tôi|")[0]
    if hit := line.find(rf"{give} (?:{family})\b"):
        line.put(*hit.span(), f"{hit['v']} @")
    other = line.drop(rf"^(?:{OTHER}){MINE} (?=(?:cần|muốn|đang|phải|mai|mốt)\b)")
    while hit := line.find(rf"{give} (?:{OTHER}){MINE}(?= |$)"):
        line.put(*hit.span(), f"{hit['v']} @")
        other = True
    while hit := line.find(rf"{give} (?:{SELF})(?= |$)"):
        line.put(*hit.span(), f"{hit['v']} @")
    return other


def _give_up_vi(line: Line) -> bool:
    return bool(
        line.find(
            r"\b(?:đừng|chưa|khoan|không|hông|hổng|khỏi) (?:có )?(?:muốn |cần |phải |nên )?"
            rf"(?:{RIDE}|{GO}|đặt|gọi|thuê|kêu)\b"
        )
        or line.find(r"\bà không\b|\b(?:ý|nói|à) (?:lộn|nhầm|quên)\b|\bchứ không\b|^(?:huỷ|hủy)\b")
        or line.find(r"\bthôi (?!$)|\bhoặc\b|\bhay (?:là|về|đi|tới|đến|qua|ra)\b|\bhôm qua\b")
        or line.find(r"\b(?:mấy giờ|khi nào|bao giờ|bao lâu|tại sao|vì sao|ở đâu)\b")
    )


def _vietnamese(text: str, now: datetime, places: Sequence[Saved]) -> Said:
    line = Line(text)
    _trim(line)
    if line.accented:
        while line.drop(r"(?:^| )(?:ờ|ừm|ờm|ơ)(?= |$)"):
            pass
    if not line.text or _give_up_vi(line):
        return UNKNOWN
    other = _people_vi(line)
    line.drop(r"\bcho @(?= (?:đặt|gọi|thuê|xin|hỏi|kêu)\b)")
    line.drop(r"^(?:tôi|mình|em|tui|anh|chị) (?=(?:muốn|cần|phải|định|tính|sẽ|đang|ở|có)\b)")
    line.drop(r"\bqua đêm\b")
    hire = bool(line.find(r"\b(?:thuê|mướn|bao)\b"))
    loose = line.find(
        rf"\b(?:thuê|mướn|bao) (?:(?:tài xế|người lái|lái xe|bác tài|xe) )?{NUM} ?(?:giờ|h)\b(?! nữa)"
    )
    all_day = line.drop(
        rf"\b(?:cả|nguyên|nửa) (?:ngày (?=(?:thứ|chủ|cn|hôm)\b)|(?=ngày (?:mai|mốt|kia|nay|\d)))"
        rf"|\b(?:cả|nguyên) (?=(?:buổi )?(?:{PERIOD}) (?:mai|mốt|nay|hôm|thứ|chủ|ngày)\b)"
    )
    when = _when_vi(line, now)
    hourly, hours = _hours_vi(line)
    hourly = hourly or all_day
    if hire and hours is None and len(when.clocks) == 2:
        (start_h, start_m, part), (end_h, end_m, end_part) = when.clocks
        span = _hour(end_h, end_part) - _hour(start_h, part or end_part)
        if 0 < span <= 24 and start_m == end_m:
            hourly, hours = True, span
            when.clocks = [(start_h, start_m, part or end_part)]
    at, sure = resolve(when, now)
    sure = sure and not (loose and hours is None) and not _unread(line, LEFT_VI, places)
    line.drop(r"\b(?:từ|lúc|vào|bắt đầu)(?= \|)")
    line.drop(rf"\| (?={AT}|{GO})")
    line.drop(r"(?<=@ )\| |(?<=về )\| |(?<=tới )\| |(?<=đến )\| |(?<=đi )\| ")
    _trim(line)
    said = Said("unknown", at=at, at_sure=sure, for_other=other)

    if errand := _errand_vi(line, places):
        kind, start, stop = errand
        return replace(said, intent="errand", errand=kind, pickup=start, dropoff=stop)

    if line.find(r"\b(?:đón|rước)\b(?:(?!\b(?:về|tới|đến|qua|ghé)\b).)*\brồi\b"):
        line.drop(r"\brồi\b")
    if (
        line.find(
            rf"\b(?:{GO}|đón|rước)\b.* (?:rồi|xong)(?: (?:mới|lại|thì))* (?:{GO}|{RIDE}|quay|vòng)\b|\bsau đó\b"
        )
        or line.count(r"\b(?:đón|rước)\b") > 1
    ):
        return UNKNOWN

    asked = bool(line.find(r"\b(?:đón|rước)\b"))
    driver = bool(line.find(r"\b(?:tài xế|người lái|lái xe|bác tài|xế|lái)\b"))
    start = _pickup_vi(line, places)
    if line.find(rf"\bxe (?:\S+ )?(?:đang )?(?:{PARKED})\b|\b(?:{PARKED}) xe\b"):
        return UNKNOWN
    drop = None
    go = line.find(rf"(?:^|\b)(?:{GO})(?: (?:{GO}))* (?P<x>[^|]+)")
    if go:
        rest = line.part(*go.span("x"))
        again = rest.find(
            rf"(?:^|(?P<noun>\b(?:quán|hàng|tiệm)) |\b)(?:{'về|tới|đến' if line.accented else 've'}) "
        )
        if again and not again["noun"]:
            return UNKNOWN
        if line.part(go.end()).find(r"^\| \d+\S* \D"):
            return UNKNOWN
        drop = _end_vi(rest, places)
    elif not (hourly and driver) and (to := line.find(r"\b(?:đưa|chở|cho) @ (?P<x>[^|]+)")):
        drop = _end_vi(line.part(*to.span("x")), places)
    elif not start and not hire and not driver:
        whole = line.part(0)
        end = _end_vi(whole, places)
        if (
            end
            and end.kind != "here"
            and (end.kind != "text" or whole.find(rf"^(?:{PLACE_NOUN})") or _named(whole.text))
        ):
            drop = end

    if hourly:
        if drop and not hire:
            return UNKNOWN
        return replace(said, intent="hourly", hours=hours, pickup=start, dropoff=drop)
    if drop is None:
        if hire and driver:
            return replace(said, intent="hourly", pickup=start)
        if start is None or not asked:
            return UNKNOWN
        return replace(said, intent="place", pickup=start)
    return _ride(said, start, drop)


def _named(text: str) -> bool:
    words = text.split()
    return len(words) > 1 and all(w[0].isupper() or w[0].isdigit() for w in words)


def _ride(said: Said, start: End | None, drop: End) -> Said:
    if drop.kind == "here" or (start and start == drop):
        return UNKNOWN
    intent: Intent = "place" if drop.kind == "text" else drop.kind
    return replace(said, intent=intent, pickup=start, dropoff=drop)


EN_UNITS = dict(
    zip(
        [
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
            "eleven",
            "twelve",
            "thirteen",
            "fourteen",
            "fifteen",
            "sixteen",
            "seventeen",
            "eighteen",
            "nineteen",
        ],
        range(1, 20),
        strict=True,
    )
)
EN_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50}
EN_NUM = (
    rf"(?:\d{{1,2}}|(?:{'|'.join(EN_TENS)})(?:[ -](?:{'|'.join(list(EN_UNITS)[:9])}))?"
    rf"|{'|'.join(sorted(EN_UNITS, key=len, reverse=True))})"
)
EN_MINUTE = (
    rf"(?:{'|'.join(EN_TENS)})(?:[ -](?:{'|'.join(list(EN_UNITS)[:9])}))?|{'|'.join(list(EN_UNITS)[9:])}"
    rf"|oh (?:{'|'.join(list(EN_UNITS)[:9])})|[1-5]\d"
)
EN_DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
EN_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
EN_MONTH = (
    "january|february|march|april|may|june|july|august|september|october|november|december"
    "|jan|feb|mar|apr|jun|jul|aug|sept|sep|oct|nov|dec"
)
EN_PERIOD = {"morning": "sang", "afternoon": "chieu", "evening": "toi", "night": "dem"}
EN_FAMILY = (
    "dad|father|mom|mum|mother|wife|husband|friend|boss|son|daughter|brother|sister|parents|girlfriend"
    "|boyfriend|guest|client|colleague|grandma|grandpa|grandmother|grandfather|uncle|aunt"
)
EN_ERRANDS: tuple[tuple[Errand, str], ...] = (
    ("inspection", "inspection|inspected"),
    ("wash", "wash|washed|cleaned"),
    ("charging", "charge|charged|charging"),
    (
        "maintenance",
        "service|serviced|servicing|maintenance|oil change|repair|repaired|fixed|garage",
    ),
)


def _en_number(words: str) -> int:
    if words.isdigit():
        return int(words)
    return sum(EN_TENS.get(w, EN_UNITS.get(w, 0)) for w in re.split(r"[ -]", words))


def _when_en(line: Line, now: datetime) -> When:
    when = When()
    hit = line.find(
        rf"\b(?:in|after) (?:about |around )?(?:(?P<half>half an hour|half hour)"
        rf"|(?P<h>{EN_NUM}|an|a) (?:hours?|hrs?)(?P<more> and a half)?|(?P<m>{EN_NUM}) ?(?:minutes?|mins?))\b(?: from now)?"
    )
    if hit:
        hours = 1 if hit["h"] in ("an", "a") else _en_number(hit["h"]) if hit["h"] else 0
        minutes = _en_number(hit["m"]) if hit["m"] else 30 if hit["half"] or hit["more"] else 0
        when.relative = timedelta(hours=hours, minutes=minutes)
        line.put(*hit.span(), "|")
        return when
    if line.find(r"\b(?:lunar|tet|new year)\b"):
        when.vague = True
    if line.drop(r"\b(?:the )?day after (?:tomorrow|tmr)\b", "|"):
        when.day = now.date() + timedelta(days=2)
    if line.drop(
        r"\b(?:later|in a (?:bit|while|moment)|(?:next|this) (?:week|weekend|month)|on \d{1,2}/\d{1,2})\b",
        "|",
    ):
        when.vague = True
    if hit := line.find(
        rf"\b(?:in|after) (?P<n>{EN_NUM}|an|a) (?P<u>days?|weeks?|months?)\b(?: from now)?"
    ):
        ahead = 1 if hit["n"] in ("a", "an") else _en_number(hit["n"])
        when.vague = when.vague or hit["u"].startswith("month")
        when.day = now.date() + timedelta(days=ahead * (7 if hit["u"].startswith("week") else 1))
        line.put(*hit.span(), "|")
    elif hit := line.find(
        rf"\b(?:on )?(?:the )?(?:(?P<mo>{EN_MONTH}) (?P<d>\d{{1,2}})(?:st|nd|rd|th)?"
        rf"|(?P<d2>\d{{1,2}})(?:st|nd|rd|th)? (?:of )?(?P<mo2>{EN_MONTH}))\b"
    ):
        month = EN_MONTHS.index((hit["mo"] or hit["mo2"])[:3]) + 1
        when.day = _month_day(now, int(hit["d"] or hit["d2"]), month)
        when.vague = when.vague or when.day is None
        line.put(*hit.span(), "|")
    line.drop(r"\b(?:right now|now|immediately|asap)\b", "|")
    day = (
        rf"\b(?:(?:on|this|next) )*(?:(?P<word>today|tonight|tomorrow|tomorow|tmr)|(?P<wd>{'|'.join(EN_DAYS)})"
        r"|(?P<this>morning|afternoon|evening))(?: (?P<per>morning|afternoon|evening|night))?\b"
    )
    if hit := line.find(r"\b(?:in the|at) (?P<per>morning|afternoon|evening|night)\b"):
        when.period = EN_PERIOD[hit["per"]]
        line.put(*hit.span(), "")
    if hit := line.find(day):
        if hit["per"] or hit["this"]:
            when.period = EN_PERIOD[hit["per"] or hit["this"]]
        if hit["wd"]:
            following = "next" in hit[0] and now.weekday() >= EN_DAYS.index(hit["wd"])
            when.day = _weekday(now, EN_DAYS.index(hit["wd"]), following)
            when.weekday = True
        else:
            tomorrow = (hit["word"] or "").startswith(("tom", "tmr"))
            when.day = now.date() + timedelta(days=int(tomorrow))
            when.period = "toi" if hit["word"] == "tonight" else when.period
        line.put(*hit.span(), "|")
    if hit := line.find(
        rf"(?P<lead>^|\b(?:at|by|around|about) |\| |(?<= ))(?:a )?(?P<q>half|quarter|{EN_NUM})(?: minutes?)?"
        rf" (?P<s>past|after|to|til|till|before) (?P<h>{EN_NUM}|midnight|noon)"
        r"(?= ?(?:\||$|am\b|pm\b|a m\b|p m\b|o'?clock\b|(?:take|pick|drive|bring|get|and|from|to|please)\b))"
    ):
        ahead = {"half": 30, "quarter": 15}.get(hit["q"]) or _en_number(hit["q"])
        hour = 12 if hit["h"] in ("midnight", "noon") else _en_number(hit["h"])
        total = hour * 60 + (ahead if hit["s"] in ("past", "after") else -ahead)
        clock = f"at {total // 60 or 12}:{total % 60:02}"
        if hit["h"] == "midnight":
            when.clocks.append((*divmod(total + 720 if total < 720 else total - 720, 60), "dem"))
            clock = "|"
        elif hit["h"] == "noon":
            when.clocks.append((*divmod(total, 60), "trua" if total >= 720 else "sang"))
            clock = "|"
        line.put(*hit.span(), clock)
        when.vague = ahead > 59 or hour > 12
        if when.clocks:
            return when
    clock = (
        rf"\b(?P<at>(?:at|by|around|about|(?P<rough>after|before)) )*(?:(?P<word>noon|midnight)|(?P<h>{EN_NUM})"
        rf"(?::(?P<mm>\d\d)| (?P<m>{EN_MINUTE})(?= |$))?"
        r"(?P<clk> o'?clock)?(?: ?(?P<ap>am|pm|a m|p m))?)(?P<end>(?= \||$)|\b)"
    )
    for hit in re.finditer(clock, line.low):
        last = line.low[hit.end() :].strip()[:1] in ("", "|")
        time_like = hit["word"] or hit["mm"] or hit["clk"] or hit["ap"]
        if not (
            time_like
            or (
                hit["at"]
                and (last or re.match(r" (?:and|to|from|take|pick)\b", line.low[hit.end() :]))
            )
        ):
            continue
        when.rough = bool(hit["rough"])
        if hit["word"]:
            when.clocks.append((12, 0, "trua" if hit["word"] == "noon" else "dem"))
        else:
            hour = _en_number(hit["h"])
            minute = int(hit["mm"]) if hit["mm"] else _en_number(hit["m"]) if hit["m"] else 0
            ap = (hit["ap"] or "").replace(" ", "")
            if ap == "pm" and hour < 12:
                hour += 12
            part = "sang" if ap == "am" else "chieu" if ap == "pm" else None
            when.clocks.append((hour, minute, part))
        line.put(*hit.span(), "|")
        break
    return when


def _end_en(line: Line, places: Sequence[Saved]) -> End | None:
    while line.drop(
        r"(?:^| )(?:please|thanks|thank you|and|\||for me|now)$|^(?:\||at|to|the|from) "
    ):
        pass
    if not line.text:
        return None
    if line.find(r"^(?:right )?here$|^my (?:current )?location$|^where i am$"):
        return End("here")
    if saved := match_saved(line.text, line.accented, places):
        return _saved_end(saved)
    if line.find(r"^(?:back )?(?:my )?(?:home|house|place)$"):
        return _own("home", places)
    if line.find(r"^(?:my )?(?:work|office|workplace|company)$"):
        return _own("work", places)
    return End("text", text=line.text)


def _english(text: str, now: datetime, places: Sequence[Saved]) -> Said:
    line = Line(text)
    while line.drop(
        r"^(?:hey|hi|hello|uh|um|ok|okay|goan|please) |(?: |^)(?:please|thanks|thank you)$"
    ):
        pass
    if line.find(
        r"\b(?:don'?t|do not|not|never|cancel|no wait|or|then|via|stop by|yesterday|when|why)\b"
    ):
        return UNKNOWN
    other = False
    while hit := line.find(
        rf"\b(?P<v>for|take|drive|bring|get|pick up|pick) (?:my|our) (?:{EN_FAMILY})\b"
    ):
        line.put(*hit.span(), f"{hit['v']} me")
        other = True
    line.drop(r"\bpick up (?:me|him|her|them)\b", "pick me up")
    line.drop(r"\b(?:take|drive|bring|get) (?:him|her|them)\b", "take me")
    car = bool(line.find(r"\b(?:my|the) car\b"))
    length = line.find(
        rf"\bfor (?:about )?(?P<n>{EN_NUM}|an) (?:hours?|hrs?)\b(?P<half> and a half)?"
    )
    hours = None
    if length:
        hours = None if length["half"] else 1 if length["n"] == "an" else _en_number(length["n"])
        line.put(*length.span(), "|")
    hourly = bool(length) or line.drop(r"\bby the hour\b|\bhourly\b", "|")
    when = _when_en(line, now)
    at, sure = resolve(when, now)
    sure = sure and not _unread(line, LEFT_EN, places)
    said = Said("unknown", at=at, at_sure=sure, for_other=other)
    for kind, words in EN_ERRANDS:
        hit = line.find(rf"\b(?:{words})\b")
        if hit and (car or line.find(r"\bcar wash\b")) and not line.find(r"\b(?:take|drive) me\b"):
            where = line.find(
                r"\b(?:at|to) (?!(?:the |a )?(?:garage|inspection|service|charging|be)\b)(?P<x>[^|]+)"
            )
            stop = _end_en(line.part(*where.span("x")), places) if where else None
            return replace(said, intent="errand", errand=kind, dropoff=stop)
    start = None
    pick = line.find(
        r"\bpick me up(?: \|)?(?: (?:at|from|in|outside|near|right))* (?P<x>(?!(?:and|to|\|)\b)[^|]+?)(?= (?:and|to|\||take|drive) |$| \|$)"
    )
    pick = pick or line.find(r"\bfrom (?P<x>[^|]+?)(?= (?:to|\||home)(?: |$)|$)")
    pick = pick or line.find(
        r"^(?:i'?m|i am|we'?re|we are) (?:at|in) (?P<x>[^|]+?)(?= (?:take|drive|bring|get|to)\b)"
    )
    if pick:
        start = _end_en(line.part(*pick.span("x")), places)
        line.put(*pick.span(), "|")
    go = line.find(
        r"\b(?:take|drive|bring|get|go|going|ride|driver|me|head|back|get me|need)(?: me)?(?: \|)?(?: back)? (?:(?P<home>home)\b|to (?!(?:go|get|be|book|take|drive|bring|pick|hire)\b)(?P<x>[^|]+))"
    ) or line.find(r"^(?:\| )?(?:to |(?P<home>home$))(?P<x>[^|]*)")
    drop = None
    if go:
        if go["home"]:
            drop = _own("home", places)
        else:
            rest = line.part(*go.span("x"))
            if rest.find(r"\b(?:and|to)\b"):
                return UNKNOWN
            drop = _end_en(rest, places)
    if hourly:
        return replace(said, intent="hourly", hours=hours, pickup=start) if not drop else UNKNOWN
    if drop:
        return _ride(said, start, drop)
    if line.find(r"\b(?:hire|rent)\b.*\bdriver\b"):
        return replace(said, intent="hourly", pickup=start)
    if start and (start.kind == "text" or when.clocks or when.relative):
        return replace(said, intent="place", pickup=start)
    return UNKNOWN


def parse(text: str, now: datetime, places: Sequence[Saved], english: bool = False) -> Said:
    words = clean(text)
    if not words:
        return UNKNOWN
    readers = (_english, _vietnamese) if english else (_vietnamese, _english)
    for read in readers:
        said = read(words, now, places)
        if said.intent != "unknown":
            return said
    return UNKNOWN
