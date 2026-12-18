"""Bộ phân loại hộp thư CSKH 4 mức — kiểm bằng bảng ví dụ tin nhắn thật."""

from datetime import datetime, timedelta, timezone

import pytest

from app.domains.support.triage import TriageInput, TriageTier, triage, triage_inbox

pytestmark = pytest.mark.unit

NOW = datetime(2026, 12, 12, 23, 30, tzinfo=timezone.utc)


def item(body: str, **kw: object) -> TriageInput:
    base: dict[str, object] = {
        "ref": kw.pop("ref", "TK-1"),
        "sender_type": kw.pop("sender_type", "rider"),
        "body": body,
        "received_at": kw.pop("received_at", NOW - timedelta(minutes=1)),
    }
    base.update(kw)
    return TriageInput(**base)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("body", "tier", "topic"),
    [
        ("[Hệ thống] Chuyến GA1041 đã thanh toán 114.400đ", TriageTier.SKIP, "auto"),
        ("GoAn: Mã xác thực của bạn là 123456", TriageTier.SKIP, "auto"),
        ("Tài xế lái ẩu quá, tôi sợ quá", TriageTier.ACTION_REQUIRED, "safety"),
        ("tai xe say ruou GA1041", TriageTier.ACTION_REQUIRED, "safety"),
        ("Sao bị trừ tiền 2 lần vậy", TriageTier.ACTION_REQUIRED, "money"),
        ("Xe bị trầy cửa sau sau chuyến GA1041", TriageTier.ACTION_REQUIRED, "damage"),
        ("Tôi để quên ví trên xe", TriageTier.ACTION_REQUIRED, "lost_item"),
        ("Cảm ơn em, chị nhận lại được ví rồi nhé", TriageTier.INFO_ONLY, "thanks"),
        ("Tôi bỏ quên điện thoại trên xe", TriageTier.ACTION_REQUIRED, "lost_item"),
        ("Thái độ tài xế không hài lòng", TriageTier.ACTION_REQUIRED, "complaint"),
        ("Bao giờ thì tài xế tới?", TriageTier.ACTION_REQUIRED, "question"),
        ("Chuyến GA1041 tối nay", TriageTier.TRIP_CONTEXT, "trip"),
        ("Tôi đặt xe lúc 22h", TriageTier.TRIP_CONTEXT, "trip"),
        ("Cảm ơn em nhiều", TriageTier.INFO_ONLY, "thanks"),
        ("ok", TriageTier.INFO_ONLY, "thanks"),
    ],
)
def test_classifies_real_messages(body: str, tier: TriageTier, topic: str) -> None:
    r = triage(item(body), now=NOW)
    assert (r.tier, r.topic) == (tier, topic)


def test_safety_beats_trip_context() -> None:
    """Có mã chuyến nhưng có dấu hiệu nguy hiểm thì vẫn là việc khẩn, không rơi xuống tra cứu."""
    r = triage(item("GA1041 tài xế đang say"), now=NOW)
    assert r.tier is TriageTier.ACTION_REQUIRED and r.trip_code == "GA1041"


def test_word_boundaries_avoid_false_positive() -> None:
    """'cạnh' bỏ dấu thành 'canh' — không được khớp nhầm từ 'can' (cần)."""
    r = triage(item("Xe đậu cạnh cổng nhà"), now=NOW)
    assert "Có câu hỏi trực tiếp" not in r.reasons


def test_bot_sender_is_skipped_even_with_money_words() -> None:
    r = triage(item("Hoàn tiền 20.000đ thành công", sender_type="system"), now=NOW)
    assert r.tier is TriageTier.SKIP and not r.stale and not r.overdue


def test_ticket_category_and_priority_drive_tier() -> None:
    assert triage(item("xem giúp", category="payment"), now=NOW).topic == "money"
    assert triage(item("xem giúp", priority="urgent"), now=NOW).topic == "safety"


def test_overdue_and_stale_flags() -> None:
    r = triage(
        item(
            "Sao chưa ai trả lời?",
            received_at=NOW - timedelta(minutes=30),
            sla_due_at=NOW - timedelta(minutes=5),
        ),
        now=NOW,
    )
    assert r.overdue and r.stale and r.minutes_to_sla == -5


def test_answered_message_is_not_stale() -> None:
    r = triage(
        item(
            "Sao chưa ai trả lời?",
            received_at=NOW - timedelta(minutes=30),
            last_agent_reply_at=NOW - timedelta(minutes=20),
            first_response_at=NOW - timedelta(minutes=20),
            sla_due_at=NOW - timedelta(minutes=5),
        ),
        now=NOW,
    )
    assert not r.stale and not r.overdue


def test_draft_only_for_action_and_never_promises_refund() -> None:
    money = triage(item("Bị trừ tiền 2 lần GA1041"), now=NOW)
    assert money.draft_reply and "GA1041" in money.draft_reply
    assert "sẽ được hoàn" in money.draft_reply and "Nếu có sai lệch" in money.draft_reply
    assert triage(item("Cảm ơn"), now=NOW).draft_reply is None


def test_safety_follow_through_starts_with_callback() -> None:
    r = triage(item("SOS"), now=NOW)
    assert r.follow_through[0].startswith("Gọi lại")


def test_inbox_order() -> None:
    items = [
        item("Cảm ơn", ref="a"),
        item("[Hệ thống] OTP", ref="b", sender_type="system"),
        item("Chuyến GA1001", ref="c"),
        item("Bị trừ tiền?", ref="d", sla_due_at=NOW + timedelta(minutes=50)),
        item("Tài xế say", ref="e", sla_due_at=NOW + timedelta(minutes=1)),
    ]
    assert [r.ref for r in triage_inbox(items, now=NOW)] == ["e", "d", "c", "a", "b"]


def test_naive_datetimes_from_sqlite_are_treated_as_utc() -> None:
    """SQLite trả datetime không múi giờ; endpoint từng lỗi 500 vì trừ naive với aware."""
    naive_now = NOW.replace(tzinfo=None)
    items = [
        item(
            "Sao bị trừ tiền?",
            ref="x",
            received_at=naive_now - timedelta(minutes=30),
            sla_due_at=naive_now - timedelta(minutes=5),
        ),
        item("Cảm ơn", ref="y", received_at=naive_now - timedelta(minutes=2)),
    ]
    results = triage_inbox(items, now=NOW)
    assert results[0].ref == "x" and results[0].overdue and results[0].minutes_to_sla == -5
