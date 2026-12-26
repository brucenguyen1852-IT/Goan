"""Tiền về không tự khớp và hoa hồng trả cho quán: chỗ người thật cầm tiền thật."""

from decimal import Decimal

import pytest

from app.config import settings
from app.core.constants import PartnerType, TripStatus
from app.domains.partners.models import Partner, PartnerCommission
from app.domains.payments.service import driver_balance
from tests.conftest import create_driver, create_rider, create_trip
from tests.domains.test_iam import staff_headers

pytestmark = [pytest.mark.money, pytest.mark.api]
URL = "/api/v1/ops/finance/loose-transfers"


@pytest.fixture(autouse=True)
def ngan_hang(monkeypatch):
    monkeypatch.setattr(settings, "RIDER_STORE_OPEN", True)
    monkeypatch.setattr(settings, "BANK_BIN", "970436")
    monkeypatch.setattr(settings, "BANK_ACCOUNT_NO", "0123")
    monkeypatch.setattr(settings, "BANK_WEBHOOK_KEY", "khoa")


async def _tien_ve(client, ref, so_tien, noi_dung):
    r = await client.post(
        "/api/v1/public/bank-webhook",
        json={"id": ref, "transferType": "in", "transferAmount": so_tien, "content": noi_dung},
        headers={"Authorization": "Apikey khoa"},
    )
    assert r.json()["matched"] is False


async def test_go_sai_ma_thi_gan_lai_dung_mot_lan(db, api_client):
    """Bấm hai lần mà trừ nợ hai lần là GoAn mất tiền."""
    tai_xe, ho_so = await create_driver(db)
    ho_so.debt_code = "TXABC234"
    await db.commit()
    await _tien_ve(api_client, "1", 100000, "GOAN TXABC23Z")
    h = await staff_headers(db, api_client, roles=["super_admin"])
    [khoan] = (await api_client.get(URL, headers=h)).json()
    gan = f"{URL}/{khoan['id']}/match"
    assert (await api_client.post(gan, json={"code": "TXSAI999"}, headers=h)).status_code == 404
    assert (
        await api_client.post(gan, json={"code": "goan txabc234"}, headers=h)
    ).status_code == 204
    assert (await api_client.post(gan, json={"code": "TXABC234"}, headers=h)).status_code == 409
    assert await driver_balance(db, tai_xe.id) == Decimal("100000")
    assert (await api_client.get(URL, headers=h)).json() == []


async def test_chuyen_thieu_thi_khong_phat_hanh_the(db, api_client):
    from app.domains.loyalty import service as loyalty

    khach = await create_rider(db)
    gia = settings.GIFT_CARD_AMOUNTS[0]
    don = await loyalty.create_order(db, khach, loyalty.GIFT, gia)
    await _tien_ve(api_client, "2", int(gia) - 1000, f"GOAN {don.code}")
    h = await staff_headers(db, api_client, roles=["super_admin"])
    [khoan] = (await api_client.get(URL, headers=h)).json()
    r = await api_client.post(f"{URL}/{khoan['id']}/match", json={"code": don.code}, headers=h)
    assert r.status_code == 409
    dong = f"{URL}/{khoan['id']}/close"
    r = await api_client.post(dong, json={"note": "đã chuyển trả khách"}, headers=h)
    assert r.status_code == 204
    await db.refresh(don)
    assert don.status == "pending"
    assert (await api_client.get(URL, headers=h)).json() == []


async def test_go_sai_ma_don_thi_gan_lai_van_nhan_duoc_the(db, api_client):
    from app.domains.loyalty import service as loyalty

    khach = await create_rider(db)
    gia = settings.GIFT_CARD_AMOUNTS[0]
    don = await loyalty.create_order(db, khach, loyalty.GIFT, gia)
    await _tien_ve(api_client, "3", int(gia), "chuyen tien the qua")
    h = await staff_headers(db, api_client, roles=["super_admin"])
    [khoan] = (await api_client.get(URL, headers=h)).json()
    r = await api_client.post(f"{URL}/{khoan['id']}/match", json={"code": don.code}, headers=h)
    assert r.status_code == 204
    await db.refresh(don)
    assert don.status == "paid" and don.promotion_id is not None


@pytest.mark.security
async def test_xem_duoc_khong_co_nghia_la_xu_ly_duoc(db, api_client):
    await _tien_ve(api_client, "4", 5000, "abc")
    h = await staff_headers(db, api_client, roles=["finance_manager"])
    [khoan] = (await api_client.get(URL, headers=h)).json()
    dong = f"{URL}/{khoan['id']}/close"
    assert (await api_client.post(dong, json={"note": "x" * 9}, headers=h)).status_code == 403


async def test_hoa_hong_chi_danh_dau_tra_dung_so_vua_xem(db, api_client):
    """Chuyến mới chen vào giữa lúc xem và lúc bấm thì khoản mới không được thành "đã trả"."""
    quan = Partner(type=PartnerType.RESTAURANT, name="Quán", qr_code_token="q1", address="1 A B")
    gara = Partner(type=PartnerType.GARAGE, name="Gara", qr_code_token="q2", address="1 A B")
    db.add_all([quan, gara])
    khach = await create_rider(db)
    chuyen = await create_trip(db, khach, status=TripStatus.COMPLETED)
    await db.flush()
    khoan = PartnerCommission(partner_id=quan.id, trip_id=chuyen.id, amount=Decimal("15000"))
    db.add(khoan)
    await db.commit()
    h = await staff_headers(db, api_client, roles=["super_admin"])
    url = f"/api/v1/ops/finance/partners/{quan.id}/commission-paid"
    assert (await api_client.post(url, json={"amount": "10000"}, headers=h)).status_code == 409
    items = (await api_client.get("/api/v1/ops/qr-points", headers=h)).json()["items"]
    assert {i["name"]: i["commission_owed"] for i in items} == {"Quán": "15000", "Gara": "0"}
    assert (await api_client.post(url, json={"amount": "15000"}, headers=h)).status_code == 204
    await db.refresh(khoan)
    assert khoan.paid_at is not None
    assert (await api_client.post(url, json={"amount": "15000"}, headers=h)).status_code == 409

    sua = {"name": "Gara", "address": "1 A B", "active": True, "commission_rate": "5"}
    r = await api_client.put(f"/api/v1/ops/qr-points/{gara.id}", json=sua, headers=h)
    assert r.status_code == 409  # gara không có hoa hồng: đặt tỉ lệ là hứa điều không trả
