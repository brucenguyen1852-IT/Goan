"""Chat chuẩn hoá: tin mới nhất, trả lời của CSKH tới tay, ảnh thật trên đĩa, đã xem, mở lại ticket."""

import os

import pytest

from app.config import get_settings
from app.core.constants import TripStatus, UserRole
from app.core.security import create_access_token
from app.domains.chat import delivery, service
from app.domains.chat.constants import ConversationKind
from app.domains.chat.models import Conversation, MessageAttachment
from app.domains.notifications import service as notifications
from app.domains.support import service as support
from app.domains.support.constants import TicketCategory, TicketStatus
from app.integrations.storage import LocalStorageProvider
from app.websocket.events import ServerEvent
from tests.conftest import create_driver, create_rider, create_trip

JPEG = b"\xff\xd8\xff\xe0" + os.urandom(4000)


def _h(user, role):
    return {"Authorization": f"Bearer {create_access_token(str(user.id), role.value)}"}


@pytest.fixture
def events(monkeypatch):
    seen = []

    async def spy(user_id, event, **payload):
        seen.append((str(user_id), event))

    monkeypatch.setattr(notifications, "notify_user", spy)
    return seen


@pytest.fixture
def disk(monkeypatch, tmp_path):
    monkeypatch.setattr(get_settings(), "STORAGE_PROVIDER", "local")
    monkeypatch.setattr(LocalStorageProvider, "ROOT", tmp_path)
    return tmp_path


async def _chat(db):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await create_trip(db, rider, driver, status=TripStatus.DRIVER_ARRIVING)
    conv = await service.get_or_create_trip_conversation(
        db, trip_id=trip.id, rider_id=rider.id, driver_id=driver.id
    )
    return rider, driver, conv


async def test_hoi_thoai_dai_mo_ra_thay_tin_moi_nhat(db):
    """QA-CHAT-20. Lỗi thật: quá 50 tin thì app chỉ tải 50 tin đầu, tin mới không bao giờ hiện."""
    rider, _, conv = await _chat(db)
    for i in range(8):
        await service.send_message(db, conv, body=f"Tin {i}", sender_user=rider)
    rows = await service.list_messages(db, conv, limit=3)
    assert [m.body for m in rows] == ["Tin 5", "Tin 6", "Tin 7"]


@pytest.mark.api
async def test_da_xem_bao_cho_ben_kia_dung_mot_lan(api_client, db, events):
    """QA-CHAT-21. Đọc lại tin cũ không được bắn sự kiện: hai máy sẽ hỏi nhau liên tục."""
    rider, driver, conv = await _chat(db)
    msg, _ = await service.send_message(db, conv, body="Tôi ở cổng sau", sender_user=rider)
    url = f"/api/v1/driver/chat/conversations/{conv.id}"
    for _ in range(2):
        r = await api_client.post(
            f"{url}/read", json={"message_id": str(msg.id)}, headers=_h(driver, UserRole.DRIVER)
        )
        assert r.status_code == 200
    assert events == [(str(rider.id), ServerEvent.CHAT_READ)]
    seen = await api_client.get(
        f"/api/v1/rider/chat/conversations/{conv.id}", headers=_h(rider, UserRole.RIDER)
    )
    assert seen.json()["peer_read_at"] and seen.json()["peer_name"] == driver.full_name


@pytest.mark.security
async def test_nguoi_ngoai_khong_xem_duoc_chi_tiet_hoi_thoai(api_client, db):
    """QA-CHAT-22. Tên và mốc đã đọc của hai người lạ cũng là dữ liệu cá nhân."""
    _, _, conv = await _chat(db)
    other = await create_rider(db, phone="0901000777")
    r = await api_client.get(
        f"/api/v1/rider/chat/conversations/{conv.id}", headers=_h(other, UserRole.RIDER)
    )
    assert r.status_code == 403


async def test_tra_loi_cua_cskh_toi_duoc_nguoi_hoi(db, events, monkeypatch):
    """QA-CHAT-23. Lỗi thật: Console chỉ ghi DB, người hỏi không được báo gì."""
    pushed = []
    monkeypatch.setattr(get_settings(), "PUSH_ON_MESSAGE_ENABLED", True)
    monkeypatch.setattr(delivery, "enqueue", lambda *a, **k: pushed.append(a[2]))
    rider = await create_rider(db)
    ticket = await support.create_ticket(
        db, user=rider, subject="Nhắn CSKH", category=TicketCategory.OTHER, body="Cho hỏi"
    )
    conv = await db.get(Conversation, ticket.conversation_id)
    assert conv is not None and conv.kind is ConversationKind.SUPPORT
    msg, _ = await service.send_message(db, conv, body="Dạ GoAn nghe")  # không có người gửi khách
    await delivery.deliver(db, msg)
    assert events == [(str(rider.id), ServerEvent.CHAT_MESSAGE)] and pushed == [str(rider.id)]


@pytest.mark.api
async def test_nhan_tiep_vao_ticket_da_ket_luan_thi_mo_lai(api_client, db):
    """QA-CHAT-24. Không mở lại thì tin rơi vào ticket không còn trong hàng đợi, không ai trả lời."""
    driver, _ = await create_driver(db)
    ticket = await support.create_ticket(
        db, user=driver, subject="Nhắn CSKH", category=TicketCategory.OTHER, body="Lỗi ví"
    )
    ticket.status = TicketStatus.RESOLVED
    await db.commit()
    r = await api_client.post(
        f"/api/v1/driver/chat/conversations/{ticket.conversation_id}/messages",
        json={"body": "Vẫn chưa được ạ", "client_msg_id": "x1"},
        headers=_h(driver, UserRole.DRIVER),
    )
    assert r.status_code == 201
    await db.refresh(ticket)
    assert ticket.status is TicketStatus.NEW and ticket.reopened_count == 1


async def _presign(api_client, conv, rider):
    r = await api_client.post(
        "/api/v1/rider/chat/attachments",
        json={"conversation_id": str(conv.id), "content_type": "image/jpeg", "size_bytes": 4004},
        headers=_h(rider, UserRole.RIDER),
    )
    assert r.status_code == 201
    out = r.json()
    return out["attachment_id"], "/api/v1" + out["upload_url"].split("/api/v1", 1)[1]


@pytest.mark.security
async def test_anh_tai_len_that_xem_bang_url_co_han_va_khong_trao_duoc(api_client, db, disk):
    """QA-CHAT-25. Ảnh là bằng chứng khiếu nại: tráo được sau khi gửi thì mất giá trị."""
    rider, driver, conv = await _chat(db)
    att, put_url = await _presign(api_client, conv, rider)

    async def send():
        return await api_client.post(
            f"/api/v1/rider/chat/conversations/{conv.id}/messages",
            json={"body": "[Ảnh]", "client_msg_id": "p1", "attachment_id": att},
            headers=_h(rider, UserRole.RIDER),
        )

    assert (await send()).status_code == 409  # chưa tải lên
    assert (await api_client.put(put_url[:-1] + "z", content=JPEG)).status_code == 403
    assert (await api_client.put(put_url, content=b"<script>alert(1)</script>")).status_code >= 400
    assert (await api_client.put(put_url, content=JPEG)).status_code == 204
    assert (await api_client.put(put_url, content=JPEG)).status_code == 204  # gửi lại do mất sóng
    assert (await api_client.put(put_url, content=JPEG + b"x")).status_code == 409
    assert (await send()).status_code == 201

    got = await api_client.get(
        f"/api/v1/driver/chat/attachments/{att}", headers=_h(driver, UserRole.DRIVER)
    )
    view = "/api/v1" + got.json()["download_url"].split("/api/v1", 1)[1]
    assert (await api_client.get(view)).content == JPEG
    assert (await api_client.get(view.split("?")[0])).status_code == 422
    # Chữ ký tải lên không dùng để xem được, và ngược lại.
    assert (await api_client.get(put_url)).status_code == 403


@pytest.mark.security
async def test_anh_qua_co_bi_chan_giua_chung(api_client, db, disk, monkeypatch):
    """QA-CHAT-26. Cỡ tệp do client tự khai nên phải đếm byte thật."""
    monkeypatch.setattr(get_settings(), "ATTACHMENT_MAX_BYTES", 5000)
    rider, _, conv = await _chat(db)
    _, put_url = await _presign(api_client, conv, rider)
    assert (await api_client.put(put_url, content=JPEG + os.urandom(3000))).status_code == 409
    assert not list(disk.rglob("*.jpg"))


async def test_qua_han_luu_tru_thi_xoa_ca_tep_anh(db, disk):
    """QA-CHAT-27. Ẩn danh chữ mà ảnh giấy tờ còn trên đĩa thì chưa phải ẩn danh."""
    from datetime import datetime, timedelta, timezone

    rider, _, conv = await _chat(db)
    att, _ = await service.create_upload(
        db, conv, content_type="image/jpeg", size_bytes=4004, uploader_user=rider
    )
    LocalStorageProvider().write(att.storage_key, JPEG)
    await service.send_message(db, conv, body="[Ảnh]", sender_user=rider, attachment=att)
    db.expire_all()
    later = datetime.now(timezone.utc) + timedelta(days=400)
    assert await service.anonymize_expired_conversations(db, now=later) == 1
    assert not list(disk.rglob("*.jpg"))
    assert await db.get(MessageAttachment, att.id) is not None
