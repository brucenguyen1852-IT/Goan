"""Console: tình trạng hệ thống và mã OTP chạy thử (thay cho việc mở Terminal trên máy Mac)."""

import pytest

from app.config import settings
from app.domains.auth import service as auth_service
from app.domains.ops import system_router
from tests.domains.test_iam import staff_headers

pytestmark = pytest.mark.api


async def test_tinh_trang_he_thong(db, api_client, monkeypatch):
    monkeypatch.setattr(system_router, "_ping_workers", lambda: 1)
    headers = await staff_headers(db, api_client, roles=["dispatcher"])
    body = (await api_client.get("/api/v1/ops/system/status", headers=headers)).json()
    assert all(c["ok"] for c in body["checks"]), body
    assert body["rider_android_url"].endswith(".apk")


@pytest.mark.security
async def test_ma_otp_chay_thu_chi_hien_cho_nguoi_co_quyen_va_chi_ma_con_hieu_luc(
    db, api_client, fake_redis, monkeypatch
):
    monkeypatch.setattr(settings, "DEBUG", False)
    monkeypatch.setattr(settings, "SMS_PROVIDER", "log")
    code = await auth_service.request_otp(fake_redis, "0912345678")

    dispatcher = await staff_headers(db, api_client, roles=["dispatcher"], email="d@goan.vn")
    assert (await api_client.get("/api/v1/ops/pilot/otps", headers=dispatcher)).status_code == 403

    lead = await staff_headers(db, api_client, roles=["cs_lead"], email="l@goan.vn")
    body = (await api_client.get("/api/v1/ops/pilot/otps", headers=lead)).json()
    assert body["enabled"] is True
    assert [(i["phone"], i["code"]) for i in body["items"]] == [("0912345678", code)]

    # Dùng mã xong thì không còn hiện.
    await fake_redis.delete("otp:0912345678")
    body = (await api_client.get("/api/v1/ops/pilot/otps", headers=lead)).json()
    assert body["items"] == []

    # Có SMS thật thì trang này tắt.
    monkeypatch.setattr(settings, "SMS_PROVIDER", "esms")
    assert (await api_client.get("/api/v1/ops/pilot/otps", headers=lead)).json() == {
        "enabled": False,
        "items": [],
    }


async def test_cap_nhat_link_tai_app_tren_console(db, api_client, monkeypatch):
    monkeypatch.setattr(system_router, "_ping_workers", lambda: 1)
    admin = await staff_headers(db, api_client, roles=["super_admin"], email="sa@goan.vn")
    r = await api_client.put(
        "/api/v1/ops/system/app-links",
        headers=admin,
        json={
            "rider_android_url": "https://x.test/r.apk",
            "driver_android_url": "https://x.test/d.apk",
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["driver_android_url"] == "https://x.test/d.apk"
    bad = await api_client.put(
        "/api/v1/ops/system/app-links",
        headers=admin,
        json={
            "rider_android_url": "http://x.test/r.apk",
            "driver_android_url": "https://x.test/d.apk",
        },
    )
    assert bad.status_code == 400
