"""Người ngoài cuộc không xem, không sửa được dữ liệu của chuyến, hội thoại, ví người khác.

Danh sách đường dẫn lấy thẳng từ ứng dụng chứ không chép tay: endpoint mới có tham số mà quên kiểm
quyền sở hữu là lỗi dễ mắc nhất và khó thấy nhất, vì mọi test luồng chính vẫn xanh.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from fastapi.routing import APIRoute

from app.core.constants import TripStatus
from app.core.security import create_access_token
from app.main import app
from tests.conftest import create_driver, create_rider, create_trip

pytestmark = [pytest.mark.api, pytest.mark.security]

# Thân request hợp lệ: thiếu thì server trả 422 trước khi tới bước kiểm quyền và test không chứng minh được gì.
BODIES: dict[str, dict] = {
    "verify_qr": {"qr_token": "x" * 20},
    "verify_passenger_pin": {"pin": "1234"},
    "complete_trip": {"actual_distance_km": "5"},
    "gps_ping": {"lat": 16.06, "lng": 108.22},
    "rate_trip": {"stars": 5},
    "withdraw": {"amount": "50000"},
    "send_message": {"body": "xin chào", "client_msg_id": uuid.uuid4().hex},
    "mark_read": {"message_id": str(uuid.uuid4())},
    "appeal_violation": {"reason": "Tôi không làm việc này, xin xem lại giúp."},
    "submit_handover": {"phase": "pickup", "photo_keys": ["a", "b", "c", "d"]},
    "respond_handover": {"agree": True},
    "send_call_sdp": {"sdp": "v=0" * 20, "type": "offer"},
}
# Voucher tra được theo mã, có test riêng. Nhận và từ chối lời mời: tài xế nào cũng gọi được, quyền nằm ở
# danh sách được mời (test_matching). Ảnh biên bản gửi bằng form, kiểm ngay bên dưới.
SKIP = {"check_voucher", "transfer_voucher", "accept_trip", "decline_trip", "upload_handover_photo"}


def _deps(dependant, out: set[str]) -> set[str]:
    for d in dependant.dependencies:
        out.add(getattr(d.call, "__qualname__", str(d.call)))
        _deps(d, out)
    return out


def _user_routes() -> list[tuple[str, str, str, bool, bool]]:
    seen, rows = set(), []
    for r in app.routes:
        if not isinstance(r, APIRoute) or "{" not in r.path or r.endpoint in seen:
            continue
        deps = _deps(r.dependant, set())
        if not any("get_current_user" in d for d in deps) or r.name in SKIP:
            continue
        if any("require_permission" in d or "admin" in d or "staff" in d for d in deps):
            continue
        seen.add(r.endpoint)
        rider = not any("get_current_driver" in d or "driver_profile" in d for d in deps)
        driver = not any("get_current_rider" in d for d in deps)
        rows += [(m, r.path, r.name, rider, driver) for m in sorted(r.methods or ())]
    return rows


async def test_nguoi_ngoai_khong_cham_duoc_du_lieu_cua_nguoi_khac(db, api_client):
    """Đỏ khi một endpoint trả dữ liệu (2xx) hoặc xử lý tiếp (409, 422, 500) cho người không liên quan."""
    from app.domains.chat import service as chat

    rider = await create_rider(db)
    driver, _ = await create_driver(db, escrow_balance=Decimal("3000000"))
    trip = await create_trip(db, rider, driver, status=TripStatus.DRIVER_ARRIVING)
    convo = await chat.get_or_create_trip_conversation(
        db, trip_id=trip.id, rider_id=rider.id, driver_id=driver.id
    )
    await db.commit()

    out_rider = await create_rider(db, phone="0900000091")
    out_driver, _ = await create_driver(db, phone="0900000092", qr_token="qr-nguoi-ngoai")
    tokens = {
        "rider": create_access_token(str(out_rider.id), out_rider.role.value),
        "driver": create_access_token(str(out_driver.id), out_driver.role.value),
    }
    ids = {
        "trip_id": trip.id,
        "conversation_id": convo.id,
        "driver_id": driver.id,
        "phase": "pickup",
    }
    routes = _user_routes()
    assert len(routes) > 35, "không quét được endpoint nào thì test này vô nghĩa"

    bad = []
    for method, path, name, as_rider, as_driver in routes:
        params = {
            p: ids.get(p, uuid.uuid4()) for p in (s[1:-1] for s in path.split("/") if s[:1] == "{")
        }
        for who, allowed in (("rider", as_rider), ("driver", as_driver)):
            if not allowed:
                continue
            res = await api_client.request(
                method,
                path.format(**params),
                json=BODIES.get(name, {}) if method == "POST" else None,
                headers={
                    "Authorization": f"Bearer {tokens[who]}",
                    "Idempotency-Key": uuid.uuid4().hex,
                },
            )
            if res.status_code not in (403, 404):
                bad.append(f"{who} {method} {path} ({name}) -> {res.status_code} {res.text[:140]}")
    res = await api_client.post(
        f"/api/v1/trips/{trip.id}/handover/photos",
        files={"file": ("a.jpg", b"\xff\xd8\xff" + b"0" * 64, "image/jpeg")},
        headers={"Authorization": f"Bearer {tokens['driver']}"},
    )
    if res.status_code not in (403, 404):
        bad.append(f"driver POST handover/photos -> {res.status_code} {res.text[:140]}")
    assert not bad, "\n" + "\n".join(bad)
