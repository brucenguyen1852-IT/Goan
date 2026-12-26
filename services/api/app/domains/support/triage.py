"""Phân loại hộp thư CSKH theo 4 mức — áp dụng mô hình "chief of staff" cho Support Desk.

Bối cảnh: một agent mở ca thấy 60 ticket và hàng trăm tin nhắn. Phần lớn là tin tự động hoặc
lời cảm ơn, nhưng lẫn trong đó có một tin "tài xế lái ẩu, tôi sợ quá". Bộ phân loại này xếp mọi
thứ vào bốn mức để agent đọc theo đúng thứ tự cần đọc:

    skip             tin tự động, bot, hệ thống — chỉ đếm, không hiện
    info_only        khách cảm ơn, xác nhận, gửi ảnh không kèm câu hỏi — tóm một dòng
    trip_context     nhắc tới một chuyến cụ thể (mã GA…, giờ đặt, điểm đón) — tra chuyến
                     trước khi trả lời
    action_required  câu hỏi trực tiếp, khiếu nại, tiền, an toàn — soạn sẵn câu trả lời

Khác bản gốc ở một chỗ có chủ đích: bản gốc xét theo thứ tự skip → info → meeting → action.
Ở đây tín hiệu AN TOÀN và TIỀN được xét ngay sau skip, trước mọi mức khác — một tin "GA1041
tài xế say" vừa có mã chuyến vừa là việc khẩn, và nó không bao giờ được rơi xuống mức tra cứu.

Module này thuần tuý: không đụng DB, không biết HTTP. Router dựng `TriageInput` từ ticket và
tin nhắn cuối, gọi `triage()`, trả kết quả. Nhờ vậy luật phân loại test được bằng bảng ví dụ.

Câu trả lời soạn sẵn chỉ là bản nháp. Gửi đi vẫn qua `POST /ops/support/tickets/{id}/reply`,
nơi hệ thống TỰ ghi first_response và nhận việc — bước "làm tiếp sau khi gửi" do code bảo đảm,
không dựa vào agent nhớ (nguyên tắc "hook thay cho lời dặn" của mô hình gốc).
"""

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


# Thứ tự hiển thị: việc cần làm lên đầu, tin bỏ qua cuối cùng.
TIER_ORDER = {
    TriageTier.ACTION_REQUIRED: 0,
    TriageTier.TRIP_CONTEXT: 1,
    TriageTier.INFO_ONLY: 2,
    TriageTier.SKIP: 3,
}

# Khách nhắn mà agent chưa đáp quá chừng này thì gắn cờ "đang chờ".
STALE_AFTER = timedelta(minutes=10)
# Hẹn kiểm tra lại sau khi đã trả lời và chuyển ticket sang chờ khách.
FOLLOW_UP_AFTER = timedelta(hours=24)

TRIP_CODE = re.compile(r"\bGA\d{3,6}\b", re.IGNORECASE)
TIME_MENTION = re.compile(r"\b([01]?\d|2[0-3])\s*(h|giờ|:)\s*[0-5]?\d?\b", re.IGNORECASE)


def _fold(text: str) -> str:
    """Bỏ dấu và viết thường để khớp từ khoá: khách gõ 'tai xe say' hay 'tài xế say' như nhau."""
    text = text.replace("đ", "d").replace("Đ", "D")
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(c for c in nfkd if not unicodedata.combining(c)).lower()


# Từ khoá viết không dấu, so trên văn bản đã `_fold`.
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
    """Một mục trong hộp thư: thường là một ticket kèm tin nhắn mới nhất của khách."""

    ref: str  # mã ticket hoặc id hội thoại, để giao diện mở đúng chỗ
    sender_type: str  # rider | driver | staff | system | bot
    body: str
    received_at: datetime
    category: str | None = None  # TicketCategory.value nếu là ticket
    priority: str | None = None  # TicketPriority.value
    sla_due_at: datetime | None = None
    first_response_at: datetime | None = None
    last_agent_reply_at: datetime | None = None
    trip_code: str | None = None  # chuyến đã gắn sẵn vào ticket
    has_attachment: bool = False
    customer_name: str | None = None


@dataclass
class TriageResult:
    ref: str
    tier: TriageTier
    reasons: list[str]
    topic: str  # safety | money | damage | lost_item | complaint | question | trip | thanks | auto
    summary: str
    trip_code: str | None
    draft_reply: str | None
    stale: bool
    overdue: bool
    minutes_to_sla: int | None
    follow_through: list[str] = field(default_factory=list)


_PATTERNS: dict[tuple[str, ...], re.Pattern[str]] = {}


def _aware(dt: datetime | None) -> datetime | None:
    """SQLite trả datetime không múi giờ (Postgres thì có). Coi giá trị không múi giờ là UTC."""
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _has(folded: str, words: tuple[str, ...]) -> bool:
    """Khớp nguyên từ: 'can' (cần) không được khớp nhầm vào 'canh' hay 'cang'."""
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
    """Bản nháp theo chủ đề. Không hứa điều agent chưa kiểm chứng (ví dụ: chưa hứa hoàn tiền)."""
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
    """Việc phải làm SAU khi gửi — hiển thị thành checklist, phần lớn do backend tự làm."""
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
        steps.append("Đối chiếu ảnh nhận và trả xe, chuyển người phụ trách bồi thường")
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
            # Lời cảm ơn không cần trả lời nên không tính là "đang chờ".
            stale=stale and tier in (TriageTier.ACTION_REQUIRED, TriageTier.TRIP_CONTEXT),
            overdue=overdue and tier is not TriageTier.SKIP,
            minutes_to_sla=minutes_to_sla,
            follow_through=follow_through_steps(tier, topic),
        )

    # 1. Bỏ qua: tin tự động. Xét trước tiên vì một tin OTP có thể chứa chữ "tiền".
    if item.sender_type in ("system", "bot") or folded.startswith(AUTOMATED_PREFIX):
        reasons.append("Tin tự động của hệ thống")
        return result(TriageTier.SKIP, "auto")

    # 2. An toàn và tiền: luôn là việc cần làm, bất kể có mã chuyến hay không.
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

    # 3. Ngữ cảnh chuyến: nhắc tới chuyến, giờ, điểm đón mà không hỏi gì.
    if trip_code or TIME_MENTION.search(text) or "diem don" in folded or "dat xe" in folded:
        reasons.append("Nhắc tới một chuyến cụ thể" if trip_code else "Nhắc tới giờ hoặc điểm đón")
        return result(TriageTier.TRIP_CONTEXT, "trip")

    # 4. Chỉ để biết: cảm ơn, xác nhận, ảnh không kèm câu hỏi.
    if _has(folded, THANKS) or item.has_attachment or len(folded.strip()) <= 12:
        reasons.append("Cảm ơn hoặc xác nhận, không cần trả lời")
        return result(TriageTier.INFO_ONLY, "thanks")

    # Không khớp luật nào: để agent đọc, còn hơn bỏ sót.
    reasons.append("Không rõ ý, cần người đọc")
    return result(TriageTier.ACTION_REQUIRED, "question")


def triage_inbox(items: list[TriageInput], *, now: datetime | None = None) -> list[TriageResult]:
    """Phân loại cả hộp thư và sắp: mức quan trọng trước, trong cùng mức thì quá hạn, rồi gần
    hạn SLA nhất, rồi đang chờ lâu nhất."""
    now = now or datetime.now(timezone.utc)
    results = [triage(i, now=now) for i in items]
    by_ref = {i.ref: i for i in items}

    def key(r: TriageResult) -> tuple[int, int, int, float]:
        sla = r.minutes_to_sla if r.minutes_to_sla is not None else 10**6
        received = _aware(by_ref[r.ref].received_at) or now
        return (TIER_ORDER[r.tier], 0 if r.overdue else 1, sla, received.timestamp())

    return sorted(results, key=key)
