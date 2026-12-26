"""Gọi thoại trong app: ai được gọi ai, chuông, gác máy và nhật ký cuộc gọi."""

import base64
import hashlib
import hmac
import time

import pytest
from sqlalchemy import select

from app.config import settings
from app.core.constants import TripStatus
from app.core.security import create_access_token
from app.domains.chat.models import Message
from app.redis_client import CALL_KEY
from tests.conftest import create_driver, create_rider, create_trip

SDP = "v=0\r\no=- 1 1 IN IP4 127.0.0.1\r\n"


def _auth(user) -> dict:
    return {"Authorization": f"Bearer {create_access_token(str(user.id), user.role.value)}"}


@pytest.fixture(autouse=True)
def sent(monkeypatch):
    """Ghi lại sự kiện và push thay cho WebSocket thật."""
    log: list[tuple[str, str]] = []

    async def notify_user(user_id, event, **_):
        log.append((str(user_id), event.value))

    async def notify_users(user_ids, event, **_):
        log.extend((str(u), event.value) for u in user_ids)

    async def push_soon(_db, user_id, *, title, body, data=None):
        log.append((str(user_id), f"push:{title}|{body}"))

    monkeypatch.setattr("app.domains.notifications.service.notify_user", notify_user)
    monkeypatch.setattr("app.domains.notifications.service.notify_users", notify_users)
    monkeypatch.setattr("app.domains.notifications.service.push_soon", push_soon)
    return log


@pytest.fixture
async def ride(db):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await create_trip(db, rider, driver=driver, status=TripStatus.DRIVER_ARRIVING)
    return rider, driver, trip


async def _start(client, user, trip, side):
    return await client.post(f"/api/v1/{side}/calls/trips/{trip.id}", headers=_auth(user))


async def _logs(db):
    rows = (await db.execute(select(Message))).scalars().all()
    return [m.body for m in rows if m.kind.value == "system"]


@pytest.mark.api
async def test_goi_nghe_noi_va_gac_may_tron_vong(db, api_client, ride, sent):
    """QA-CALL-01: đỏ khi hai máy không lấy được lời chào của nhau hoặc cuộc gọi không vào nhật ký."""
    rider, driver, trip = ride
    call = (await _start(api_client, rider, trip, "rider")).json()
    assert (call["status"], call["role"], call["peer_name"]) == ("ringing", "caller", "Tài Xế Test")
    assert (str(driver.id), "call.incoming") in sent
    url = f"/calls/{call['id']}"

    inc = (await api_client.get("/api/v1/driver/calls/incoming", headers=_auth(driver))).json()
    assert (inc["id"], inc["role"]) == (call["id"], "callee")

    ok = await api_client.post(f"/api/v1/rider{url}/sdp", json={"sdp": SDP}, headers=_auth(rider))
    assert ok.status_code == 204
    ans = (await api_client.post(f"/api/v1/driver{url}/answer", headers=_auth(driver))).json()
    assert (ans["status"], ans["offer"]) == ("active", SDP)
    await api_client.post(
        f"/api/v1/driver{url}/sdp", json={"sdp": SDP + "b"}, headers=_auth(driver)
    )
    seen = (await api_client.get(f"/api/v1/rider{url}", headers=_auth(rider))).json()
    assert (seen["status"], seen["answer"]) == ("active", SDP + "b")

    # Hai bên cùng gác: chỉ một dòng nhật ký.
    for side, who in (("rider", rider), ("driver", driver)):
        r = await api_client.post(f"/api/v1/{side}{url}/end", json={}, headers=_auth(who))
        assert r.status_code == 204
    logs = await _logs(db)
    assert len(logs) == 1 and logs[0].startswith("Cuộc gọi thoại, 0 phút")


@pytest.mark.api
@pytest.mark.security
async def test_nguoi_ngoai_chuyen_khong_goi_khong_nghe_len_duoc(db, api_client, ride):
    """QA-CALL-02: biết id chuyến hay id cuộc gọi cũng không chen vào được."""
    rider, _, trip = ride
    la = await create_rider(db, phone="0900000077")
    assert (await _start(api_client, la, trip, "rider")).status_code == 403

    call = (await _start(api_client, rider, trip, "rider")).json()
    base = f"/api/v1/rider/calls/{call['id']}"
    assert (await api_client.get(base, headers=_auth(la))).status_code == 404
    assert (await api_client.post(f"{base}/answer", headers=_auth(la))).status_code == 404
    assert (
        await api_client.post(f"{base}/sdp", json={"sdp": SDP}, headers=_auth(la))
    ).status_code == 404
    assert (await api_client.post(f"{base}/end", json={}, headers=_auth(la))).status_code == 404
    # Người gọi cũng không tự nghe máy thay bên kia được.
    assert (await api_client.post(f"{base}/answer", headers=_auth(rider))).status_code == 403


@pytest.mark.api
@pytest.mark.security
@pytest.mark.parametrize("status", [TripStatus.COMPLETED, TripStatus.CANCELLED_BY_RIDER])
async def test_het_chuyen_la_het_duong_goi(db, api_client, status):
    """QA-CALL-03: cùng luật với số điện thoại — khách cũ không gọi được tài xế lúc 2h sáng."""
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await create_trip(db, rider, driver=driver, status=status)
    assert (await _start(api_client, rider, trip, "rider")).status_code == 409


@pytest.mark.api
async def test_hai_ben_goi_cung_luc_thi_gap_nhau_trong_mot_cuoc(api_client, ride):
    """QA-CALL-04: tạo hai cuộc thì cả hai máy cùng đổ chuông chờ nhau mãi."""
    rider, driver, trip = ride
    first = (await _start(api_client, rider, trip, "rider")).json()
    second = (await _start(api_client, driver, trip, "driver")).json()
    assert (second["id"], second["role"]) == (first["id"], "callee")


@pytest.mark.api
async def test_khong_ai_nghe_thi_thanh_cuoc_goi_nho(db, api_client, ride, fake_redis):
    """QA-CALL-05: máy gọi bị tắt giữa chừng thì chuông bên kia cũng phải tự dừng."""
    rider, driver, trip = ride
    call = (await _start(api_client, rider, trip, "rider")).json()
    row = fake_redis.hashes[CALL_KEY.format(call_id=call["id"])]
    row["created_at"] = str(time.time() - settings.CALL_RING_SECONDS - 1)

    inc = await api_client.get("/api/v1/driver/calls/incoming", headers=_auth(driver))
    assert inc.json() is None
    late = await api_client.post(f"/api/v1/driver/calls/{call['id']}/answer", headers=_auth(driver))
    assert late.status_code == 409
    assert await _logs(db) == ["Cuộc gọi nhỡ"]


@pytest.mark.api
async def test_tu_choi_roi_goi_lai_duoc_ngay(db, api_client, ride):
    """QA-CALL-06: cuộc cũ không được giữ chỗ làm người gọi phải chờ."""
    rider, driver, trip = ride
    call = (await _start(api_client, rider, trip, "rider")).json()
    await api_client.post(f"/api/v1/driver/calls/{call['id']}/end", json={}, headers=_auth(driver))
    seen = (await api_client.get(f"/api/v1/rider/calls/{call['id']}", headers=_auth(rider))).json()
    assert (seen["status"], seen["end_reason"]) == ("ended", "declined")
    again = await _start(api_client, rider, trip, "rider")
    assert again.status_code == 200 and again.json()["id"] != call["id"]


@pytest.mark.api
@pytest.mark.security
async def test_goi_don_dap_thi_bi_chan(api_client, ride, monkeypatch):
    """QA-CALL-07: chuông reo liên tục là quấy rối, nhất là khi tài xế đang cầm lái."""
    rider, _, trip = ride
    monkeypatch.setattr(settings, "CALL_MAX_PER_10_MINUTES", 2)
    codes = [(await _start(api_client, rider, trip, "rider")).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


@pytest.mark.api
@pytest.mark.security
async def test_mat_khau_turn_co_han_va_push_khong_lo_ten(api_client, ride, sent, monkeypatch):
    """QA-CALL-08: mật khẩu cố định trong app là ai cũng dùng ké máy chủ chuyển tiếp được."""
    rider, driver, trip = ride
    monkeypatch.setattr(settings, "TURN_SECRET", "khoa-chung")
    call = (await _start(api_client, rider, trip, "rider")).json()
    turn = call["ice_servers"][1]
    assert turn["urls"][0] == "turn:test:3478?transport=udp"
    assert time.time() < int(turn["username"].split(":")[0]) < time.time() + 3 * 3600
    want = hmac.new(b"khoa-chung", turn["username"].encode(), hashlib.sha1).digest()
    assert base64.b64decode(turn["credential"]) == want
    assert "khoa-chung" not in str(call)

    push = next(e for u, e in sent if u == str(driver.id) and e.startswith("push:"))
    assert rider.full_name not in push


@pytest.mark.api
async def test_goi_xong_thi_khong_giu_dia_chi_mang(api_client, ride, fake_redis):
    """QA-CALL-09: SDP chứa địa chỉ IP của hai máy, hết cuộc là phải xoá."""
    rider, _, trip = ride
    call = (await _start(api_client, rider, trip, "rider")).json()
    base = f"/api/v1/rider/calls/{call['id']}"
    await api_client.post(f"{base}/sdp", json={"sdp": SDP}, headers=_auth(rider))
    await api_client.post(f"{base}/end", json={}, headers=_auth(rider))
    assert "offer" not in fake_redis.hashes[CALL_KEY.format(call_id=call["id"])]


@pytest.mark.api
async def test_dat_ho_thi_tai_xe_goi_so_cua_nguoi_di(db, api_client, ride):
    """QA-CALL-10: gọi trong app sẽ đổ chuông ở máy người đặt, không phải người đang đứng chờ xe."""
    rider, driver, trip = ride
    url = f"/trips/{trip.id}/contact"
    card = await api_client.get(f"/api/v1/driver{url}", headers=_auth(driver))
    assert card.json()["can_call_in_app"] is True
    trip.passenger_name, trip.passenger_phone = "Người Đi", "0911000222"
    await db.commit()
    card = await api_client.get(f"/api/v1/driver{url}", headers=_auth(driver))
    assert card.json()["can_call_in_app"] is False
    card = await api_client.get(f"/api/v1/rider{url}", headers=_auth(rider))
    assert card.json()["can_call_in_app"] is True
