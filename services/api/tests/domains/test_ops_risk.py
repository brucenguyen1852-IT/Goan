"""Console: tổng quan và hàng chờ kiểm soát gian lận."""

import pytest
from sqlalchemy import select

from app.core.constants import FraudReviewStatus, TripStatus
from app.domains.fraud.models import FraudIncident, FraudReviewQueue
from tests.conftest import create_driver, create_rider, create_trip
from tests.domains.test_iam import staff_headers

pytestmark = pytest.mark.api


async def test_tong_quan_dem_chuyen_va_hang_cho(db, api_client):
    headers = await staff_headers(db, api_client, roles=["dispatcher"])
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    await create_trip(db, rider, driver, status=TripStatus.IN_PROGRESS)
    db.add(
        FraudReviewQueue(
            driver_id=driver.id, reason="x", details={"kind": "collusion", "hold_payout": True}
        )
    )
    await db.commit()

    body = (await api_client.get("/api/v1/ops/overview", headers=headers)).json()
    assert body["active_trips"] == 1
    assert body["risk_pending"] == 1 and body["risk_payout_holds"] == 1
    assert len(body["last_7_days"]) == 7 and len(body["hourly_today"]) == 24


@pytest.mark.security
async def test_hang_cho_che_so_dien_thoai_va_can_quyen_duyet(db, api_client):
    driver, _ = await create_driver(db, phone="0922333444")
    db.add(
        FraudReviewQueue(
            driver_id=driver.id,
            reason="Vị trí nhảy",
            signal_score=0.6,
            details={"kind": "gps_spoofing", "hold_payout": True, "jump_m": 9000},
        )
    )
    await db.commit()

    analyst = await staff_headers(db, api_client, roles=["risk_analyst"])
    resp = await api_client.get("/api/v1/ops/risk/queue", headers=analyst)
    assert resp.status_code == 200
    assert "0922333444" not in resp.text
    item = resp.json()[0]
    assert (
        item["kind_label"] == "Dùng phần mềm giả lập vị trí" and item["evidence"]["jump_m"] == 9000
    )

    # Chuyên viên (maker) không tự duyệt được.
    r = await api_client.post(
        f"/api/v1/ops/risk/queue/{item['id']}/decide",
        headers=analyst,
        json={"confirmed": True, "note": "đã xem lộ trình"},
    )
    assert r.status_code == 403


async def test_xac_nhan_thanh_vi_pham_bo_qua_thi_mo_rut_tien(db, api_client):
    manager = await staff_headers(db, api_client, roles=["ops_manager"])
    driver, profile = await create_driver(db)
    a = FraudReviewQueue(
        driver_id=driver.id, reason="a", details={"kind": "collusion", "hold_payout": True}
    )
    b = FraudReviewQueue(
        driver_id=driver.id, reason="b", details={"kind": "cancel_abuse", "hold_payout": True}
    )
    db.add_all([a, b])
    await db.commit()

    r = await api_client.post(
        f"/api/v1/ops/risk/queue/{a.id}/decide",
        headers=manager,
        json={"confirmed": True, "note": "khách và tài xế cùng một nhà"},
    )
    assert r.status_code == 200, r.text
    await db.refresh(profile)
    assert profile.fraud_strikes == 1
    incident = (await db.execute(select(FraudIncident))).scalar_one()
    assert incident.fraud_type.value == "collusion"

    r = await api_client.post(
        f"/api/v1/ops/risk/queue/{b.id}/decide",
        headers=manager,
        json={"confirmed": False, "note": "khách huỷ, không phải tài xế"},
    )
    assert r.json()["status"] == FraudReviewStatus.CLEARED.value
    assert r.json()["hold_payout"] is False

    again = await api_client.post(
        f"/api/v1/ops/risk/queue/{b.id}/decide",
        headers=manager,
        json={"confirmed": True, "note": "đổi ý giữa chừng"},
    )
    assert again.status_code == 409
