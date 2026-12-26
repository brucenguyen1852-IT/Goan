"""Trang công khai và cổng cho quán, gara."""

import re
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.config import settings
from app.core.constants import PartnerType, TripStatus
from app.domains.partners.models import Partner, PartnerCommission
from app.integrations import email as mailer
from tests.conftest import create_rider, create_trip
from tests.domains.test_iam import staff_headers

pytestmark = pytest.mark.api


@pytest.mark.parametrize("path", ["/gioi-thieu", "/xoa-tai-khoan", "/dieu-khoan", "/bao-mat"])
async def test_trang_cong_khai_mo_duoc_khong_can_dang_nhap(api_client, path):
    r = await api_client.get(path)
    assert r.status_code == 200 and "noindex" not in r.text  # chợ ứng dụng phải đọc được
    assert "__" not in re.sub(r"<(script|style).*?</\1>", "", r.text, flags=re.S)


async def test_chua_co_sms_thi_khong_moi_gui_ma_qua_tin_nhan(api_client, monkeypatch):
    """Nút gửi mã mà mã không bao giờ tới thì tệ hơn là nói thẳng."""
    monkeypatch.setattr(settings, "DEBUG", False)
    monkeypatch.setattr(settings, "SMS_PROVIDER", "log")
    monkeypatch.setattr(mailer, "configured", lambda: True)
    html = (await api_client.get("/xoa-tai-khoan")).text
    assert 'value="email"' in html and 'value="phone"' not in html
    monkeypatch.setattr(settings, "SMS_PROVIDER", "esms")
    assert 'value="phone"' in (await api_client.get("/xoa-tai-khoan")).text


async def test_script_chi_chay_dung_doan_cua_trang(api_client):
    r = await api_client.get("/xoa-tai-khoan")
    nonce = re.search(r'<script nonce="([^"]+)"', r.text).group(1)  # type: ignore[union-attr]
    assert f"'nonce-{nonce}'" in r.headers["content-security-policy"]
    assert nonce not in (await api_client.get("/xoa-tai-khoan")).text


async def _quan(db, **kw) -> Partner:
    p = Partner(
        type=PartnerType.RESTAURANT,
        name="Quán <b>Biển</b>",
        address="2 Võ Nguyên Giáp",
        qr_code_token="abc123",
        commission_rate=Decimal("5"),
        scan_count=9,
        **kw,
    )
    db.add(p)
    await db.commit()
    return p


@pytest.mark.security
@pytest.mark.money
async def test_cong_cho_quan_hien_dung_tien_va_khong_lo_khach(db, api_client):
    quan = await _quan(db)
    khach = await create_rider(db)
    for tien, da_tra in ((15000, False), (20000, True)):
        t = await create_trip(db, khach, status=TripStatus.COMPLETED)
        t.restaurant_partner_id, t.completed_at = quan.id, datetime.now(timezone.utc)
        db.add(
            PartnerCommission(
                partner_id=quan.id,
                trip_id=t.id,
                amount=Decimal(tien),
                paid_at=datetime.now(timezone.utc) if da_tra else None,
            )
        )
    await db.commit()

    h = await staff_headers(db, api_client, roles=["super_admin"])
    url = f"/api/v1/ops/qr-points/{quan.id}/portal"
    link = (await api_client.post(url, headers=h)).json()["url"]
    path = link.removeprefix(settings.PUBLIC_BASE_URL)
    r = await api_client.get(path)
    assert r.status_code == 200 and r.headers["x-robots-tag"] == "noindex"
    assert "15.000đ" in r.text and "20.000đ" in r.text and "<b>2</b> chuyến" in r.text
    assert "<b>Biển</b>" not in r.text  # tên quán do người ngoài gõ
    assert khach.phone not in r.text and khach.full_name not in r.text
    await db.refresh(quan)
    assert path.rsplit("/", 1)[1] not in (quan.portal_key_hash or "")

    moi = (
        (await api_client.post(url, headers=h)).json()["url"].removeprefix(settings.PUBLIC_BASE_URL)
    )
    assert (await api_client.get(path)).status_code == 404  # link cũ chết ngay
    assert (await api_client.get(moi)).status_code == 200
    assert (await api_client.delete(url, headers=h)).status_code == 204
    assert (await api_client.get(moi)).status_code == 404


@pytest.mark.security
async def test_cap_link_can_quyen_sua_doi_tac(db, api_client):
    quan = await _quan(db)
    h = await staff_headers(db, api_client, roles=["risk_analyst"])
    r = await api_client.post(f"/api/v1/ops/qr-points/{quan.id}/portal", headers=h)
    assert r.status_code == 403
    assert (await api_client.get("/t/doi-tac/doan-bua")).status_code == 404
