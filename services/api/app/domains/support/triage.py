from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum


class TriageTier(str, Enum):
    SKIP = "skip"
    INFO_ONLY = "info_only"
    TRIP_CONTEXT = "trip_context"
    ACTION_REQUIRED = "action_required"


TIER_ORDER = {
    TriageTier.ACTION_REQUIRED: 0,
    TriageTier.TRIP_CONTEXT: 1,
    TriageTier.INFO_ONLY: 2,
    TriageTier.SKIP: 3,
}

STALE_AFTER = timedelta(minutes=10)

TRIP_CODE = re.compile(r"\bGA\d{3,6}\b", re.IGNORECASE)
TIME_MENTION = re.compile(r"\b([01]?\d|2[0-3])\s*(h|giờ|:)\s*[0-5]?\d?\b", re.IGNORECASE)


def _fold(text: str) -> str:
    text = text.replace("đ", "d").replace("Đ", "D")
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(c for c in nfkd if not unicodedata.combining(c)).lower()


SAFETY = (
    "sos",
    "tai nan",
    "va cham",
    "say",
    "lai au",
    "lai nhanh",
    "so qua",
    "nguy hiem",
    "bi danh",
    "de doa",
    "quay roi",
    "cap cuu",
    "cong an",
    "khong an toan",
)
MONEY = (
    "tru tien",
    "tinh sai",
    "tinh tien",
    "hoan tien",
    "thu them",
    "mat tien",
    "cuoc sai",
    "cuoc cao",
    "bi tru",
    "chuyen khoan",
    "phi huy",
    "rut tien",
    "so du vi",
    "vi goan",
    "ky quy",
)
DAMAGE = ("tray", "xuoc", "mop", "hu xe", "hong xe", "be guong", "va xe")
LOST_ITEM = ("quen do", "de quen", "roi do", "mat do", "bo quen", "quen dien thoai", "quen vi")
QUESTION = (
    "khong a",
    "sao",
    "tai sao",
    "lam sao",
    "bao gio",
    "khi nao",
    "the nao",
    "duoc khong",
    "co the",
    "giup",
    "ho tro",
    "can",
    "nho",
    "o dau",
)
COMPLAINT = (
    "khieu nai",
    "phan nan",
    "te qua",
    "qua te",
    "buc minh",
    "khong hai long",
    "lua dao",
    "thai do",
    "cham qua",
    "doi lau",
)
THANKS = ("cam on", "thanks", "thank", "ok", "da nhan", "duoc roi", "on roi", "tot qua", "hay qua")
AUTOMATED_PREFIX = ("[he thong]", "[tu dong]", "ma xac thuc", "ma otp", "goan: ma")


@dataclass(frozen=True)
class TriageInput:
    ref: str
    sender_type: str
    body: str
    received_at: datetime
    category: str | None = None
    priority: str | None = None
    sla_due_at: datetime | None = None
    first_response_at: datetime | None = None
    last_agent_reply_at: datetime | None = None
    trip_code: str | None = None
    has_attachment: bool = False
    customer_name: str | None = None


@dataclass
class TriageResult:
    ref: str
    tier: TriageTier
    reasons: list[str]
    topic: str
    summary: str
    trip_code: str | None
    draft_reply: str | None
    stale: bool
    overdue: bool
    minutes_to_sla: int | None
    follow_through: list[str] = field(default_factory=list)


_PATTERNS: dict[tuple[str, ...], re.Pattern[str]] = {}


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _has(folded: str, words: tuple[str, ...]) -> bool:
    pattern = _PATTERNS.get(words)
    if pattern is None:
        alt = "|".join(re.escape(w) for w in words)
        pattern = _PATTERNS[words] = re.compile(rf"(?<!\w)(?:{alt})(?!\w)")
    return pattern.search(folded) is not None


def _summary(body: str, limit: int = 90) -> str:
    one_line = " ".join(body.split())
    return one_line if len(one_line) <= limit else one_line[: limit - 1].rstrip() + "…"


def _greeting(item: TriageInput) -> str:
    who = "anh/chị" if item.sender_type == "rider" else "anh"
    name = f" {item.customer_name.split()[-1]}" if item.customer_name else ""
    return f"Chào {who}{name}, em là CSKH GoAn."


def draft_reply(item: TriageInput, topic: str, trip_code: str | None) -> str | None:
    trip = f" chuyến {trip_code}" if trip_code else ""
    hi = _greeting(item)
    if topic == "safety":
        return (
            f"{hi} Em đã nhận tin và đang theo dõi vị trí{trip} ngay lúc này. "
            "Nếu anh/chị đang gặp nguy hiểm, vui lòng gọi 113 trước. "
            "Em sẽ gọi lại cho anh/chị trong vòng 2 phút."
        )
    if topic == "money":
        return (
            f"{hi} Em đã mở lại lộ trình GPS và chi tiết cước{trip} để đối chiếu. "
            "Nếu có sai lệch, khoản chênh sẽ được hoàn về phương thức anh/chị đã thanh toán. "
            "Em sẽ báo kết quả trong hôm nay."
        )
    if topic == "damage":
        return (
            f"{hi} Em rất tiếc về tình trạng xe. Anh/chị gửi giúp em 2–3 ảnh chỗ hư hại và ảnh "
            f"toàn thân xe. Em sẽ đối chiếu với ảnh tài xế chụp lúc nhận xe{trip} rồi báo lại "
            "hướng giải quyết."
        )
    if topic == "lost_item":
        return (
            f"{hi} Em đã liên hệ tài xế{trip} để kiểm tra đồ thất lạc. "
            "Anh/chị mô tả giúp em món đồ và vị trí để trên xe nhé."
        )
    if topic == "complaint":
        return (
            f"{hi} Cảm ơn anh/chị đã phản ánh. Em đã ghi nhận{trip} và chuyển cho bộ phận quản lý "
            "tài xế xem lại. Em sẽ cập nhật kết quả xử lý cho anh/chị."
        )
    if topic in ("question", "trip"):
        return f"{hi} Em đang kiểm tra{trip} và sẽ trả lời anh/chị ngay."
    return None


def follow_through_steps(tier: TriageTier, topic: str) -> list[str]:
    if tier is not TriageTier.ACTION_REQUIRED:
        return []
    steps = [
        "Ghi nhận phản hồi đầu tiên (tự động khi gửi)",
        "Nhận ticket về mình nếu chưa ai nhận (tự động khi gửi)",
        "Chuyển trạng thái sang chờ khách và hẹn kiểm tra lại sau 24 giờ",
    ]
    if topic == "safety":
        steps.insert(0, "Gọi lại cho khách trong 2 phút")
        steps.append("Chuyển hồ sơ cho đội rủi ro xem lại tài xế")
    elif topic == "money":
        steps.append("Đối chiếu GPS và cước, chuyển tài chính nếu cần hoàn tiền")
    elif topic == "damage":
        steps.append(
            "Đối chiếu ảnh lúc nhận xe với ảnh khách gửi, chuyển người phụ trách bồi thường"
        )
    elif topic == "complaint":
        steps.append("Chuyển Driver Ops xem lại đánh giá tài xế")
    return steps


def triage(item: TriageInput, *, now: datetime | None = None) -> TriageResult:
    now = _aware(now) or datetime.now(timezone.utc)
    received_at = _aware(item.received_at) or now
    sla_due_at = _aware(item.sla_due_at)
    last_agent_reply_at = _aware(item.last_agent_reply_at)
    text = item.body or ""
    folded = _fold(text)
    reasons: list[str] = []

    code_match = TRIP_CODE.search(text)
    trip_code = item.trip_code or (code_match.group(0).upper() if code_match else None)

    minutes_to_sla: int | None = None
    overdue = False
    if sla_due_at is not None and item.first_response_at is None:
        minutes_to_sla = int((sla_due_at - now).total_seconds() // 60)
        overdue = minutes_to_sla < 0

    agent_silent_since = last_agent_reply_at is None or last_agent_reply_at < received_at
    stale = (
        item.sender_type in ("rider", "driver")
        and agent_silent_since
        and now - received_at > STALE_AFTER
    )

    def result(tier: TriageTier, topic: str) -> TriageResult:
        return TriageResult(
            ref=item.ref,
            tier=tier,
            reasons=reasons,
            topic=topic,
            summary=_summary(text) if text else ("Gửi ảnh" if item.has_attachment else ""),
            trip_code=trip_code,
            draft_reply=draft_reply(item, topic, trip_code)
            if tier is TriageTier.ACTION_REQUIRED
            else None,
            stale=stale and tier in (TriageTier.ACTION_REQUIRED, TriageTier.TRIP_CONTEXT),
            overdue=overdue and tier is not TriageTier.SKIP,
            minutes_to_sla=minutes_to_sla,
            follow_through=follow_through_steps(tier, topic),
        )

    if item.sender_type in ("system", "bot") or folded.startswith(AUTOMATED_PREFIX):
        reasons.append("Tin tự động của hệ thống")
        return result(TriageTier.SKIP, "auto")

    if item.category == "safety" or item.priority == "urgent" or _has(folded, SAFETY):
        reasons.append("Có dấu hiệu an toàn")
        return result(TriageTier.ACTION_REQUIRED, "safety")
    if item.category in ("payment", "fraud") or _has(folded, MONEY):
        reasons.append("Liên quan đến tiền")
        return result(TriageTier.ACTION_REQUIRED, "money")
    if _has(folded, DAMAGE):
        reasons.append("Báo hư hại xe")
        return result(TriageTier.ACTION_REQUIRED, "damage")
    if _has(folded, LOST_ITEM):
        reasons.append("Báo quên đồ")
        return result(TriageTier.ACTION_REQUIRED, "lost_item")
    if item.category in ("driver_conduct", "rider_conduct") or _has(folded, COMPLAINT):
        reasons.append("Khiếu nại")
        return result(TriageTier.ACTION_REQUIRED, "complaint")
    if "?" in text or _has(folded, QUESTION):
        reasons.append("Có câu hỏi trực tiếp")
        return result(TriageTier.ACTION_REQUIRED, "question")

    if trip_code or TIME_MENTION.search(text) or "diem don" in folded or "dat xe" in folded:
        reasons.append("Nhắc tới một chuyến cụ thể" if trip_code else "Nhắc tới giờ hoặc điểm đón")
        return result(TriageTier.TRIP_CONTEXT, "trip")

    if _has(folded, THANKS) or item.has_attachment or len(folded.strip()) <= 12:
        reasons.append("Cảm ơn hoặc xác nhận, không cần trả lời")
        return result(TriageTier.INFO_ONLY, "thanks")

    reasons.append("Không rõ ý, cần người đọc")
    return result(TriageTier.ACTION_REQUIRED, "question")


def triage_inbox(items: list[TriageInput], *, now: datetime | None = None) -> list[TriageResult]:
    now = now or datetime.now(timezone.utc)
    results = [triage(i, now=now) for i in items]
    by_ref = {i.ref: i for i in items}

    def key(r: TriageResult) -> tuple[int, int, int, float]:
        sla = r.minutes_to_sla if r.minutes_to_sla is not None else 10**6
        received = _aware(by_ref[r.ref].received_at) or now
        return (TIER_ORDER[r.tier], 0 if r.overdue else 1, sla, received.timestamp())

    return sorted(results, key=key)
