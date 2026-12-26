"""Mục Tài khoản của khách: hạng, thẻ quà tặng, gói hội viên, ví ZaloPay, đăng xuất máy khác."""

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.config import settings
from app.core.constants import TripStatus
from app.core.exceptions import AppError
from app.core.security import create_access_token, decrypt_national_id
from app.domains.auth import service as auth_service
from app.domains.loyalty import service as loyalty
from app.domains.payments.models import BankTransfer
from app.domains.promotions import service as promo_service
from app.domains.promotions.models import Promotion
from app.domains.wallets.models import WalletLink
from app.integrations import zalopay
from tests.conftest import create_driver, create_rider, create_trip


def _auth(user) -> dict:
    return {"Authorization": f"Bearer {create_access_token(str(user.id), user.role.value)}"}


@pytest.fixture
def store(monkeypatch):
    for k, v in {
        "RIDER_STORE_OPEN": True,
        "BANK_BIN": "970436",
        "BANK_ACCOUNT_NO": "0123",
        "BANK_WEBHOOK_KEY": "khoa",
    }.items():
        monkeypatch.setattr(settings, k, v)


async def _pay(client, ref, amount, note, key="khoa"):
    return await client.post(
        "/api/v1/public/bank-webhook",
        json={"id": ref, "transferType": "in", "transferAmount": amount, "content": f"NV A {note}"},
        headers={"Authorization": f"Apikey {key}"},
    )


async def _order(client, user, **body) -> dict:
    r = await client.post("/api/v1/rider/membership/orders", json=body, headers=_auth(user))
    assert r.status_code == 201, r.text
    return r.json()


# --- Hạng -----------------------------------------------------------------------------


async def test_hang_chi_tinh_chuyen_that_trong_12_thang(db):
    """Chuyến huỷ, chuyến vài trăm mét và chuyến quá cũ mà được tính thì hạng thành vô nghĩa."""
    rider = await create_rider(db)
    for _ in range(9):
        await create_trip(db, rider, status=TripStatus.COMPLETED)
    await create_trip(db, rider, status=TripStatus.CANCELLED_BY_RIDER)
    await create_trip(db, rider, status=TripStatus.COMPLETED, optimal_distance_km=Decimal("0.30"))
    old = await create_trip(db, rider, status=TripStatus.COMPLETED)
    old.requested_at = datetime.now(timezone.utc) - timedelta(days=400)
    await db.commit()
    r = await loyalty.rank_of(db, rider.id)
    assert (r.tier.key, r.trips) == ("member", 9)
    await create_trip(db, rider, status=TripStatus.RATED)
    r = await loyalty.rank_of(db, rider.id)
    assert (r.tier.key, r.next_tier.key) == ("silver", "gold")


async def test_hang_vang_duoc_uu_tien_ho_tro(db, api_client):
    """App ghi "ưu tiên hỗ trợ" thì máy chủ phải làm thật."""
    rider = await create_rider(db)
    body = {"subject": "Quên đồ", "category": "other"}
    url = "/api/v1/rider/support/tickets"
    assert (await api_client.post(url, json=body, headers=_auth(rider))).json()[
        "priority"
    ] == "normal"
    for _ in range(30):
        await create_trip(db, rider, status=TripStatus.COMPLETED)
    assert (await api_client.post(url, json=body, headers=_auth(rider))).json()[
        "priority"
    ] == "high"


# --- Thẻ quà tặng, gói hội viên ----------------------------------------------------------


@pytest.mark.money
async def test_chua_mo_ban_thi_khong_tao_duoc_don(db, api_client, store, monkeypatch):
    """Thiếu webhook thì khách trả tiền xong không nhận được gì, nên coi như chưa mở bán."""
    rider = await create_rider(db)
    monkeypatch.setattr(settings, "BANK_WEBHOOK_KEY", "")
    r = await api_client.post(
        "/api/v1/rider/membership/orders",
        json={"kind": "gift_card", "amount": "100000"},
        headers=_auth(rider),
    )
    assert r.status_code == 409


@pytest.mark.money
async def test_the_qua_chi_phat_hanh_khi_tien_ve_du_va_dung_mot_lan(db, api_client, store):
    rider = await create_rider(db)
    o = await _order(api_client, rider, kind="gift_card", amount="100000")
    assert o["status"] == "pending" and o["voucher_code"] is None

    assert (await _pay(api_client, 1, 100000, o["transfer_note"], key="sai")).status_code == 403
    thieu = await _pay(api_client, 2, 99000, o["transfer_note"])
    assert thieu.json()["matched"] is False
    assert (await _pay(api_client, 3, 100000, o["transfer_note"])).json()["matched"] is True
    # Ngân hàng gửi lặp, rồi khách lỡ chuyển thêm lần nữa: không phát hành thẻ thứ hai.
    assert (await _pay(api_client, 3, 100000, o["transfer_note"])).json()["duplicate"] is True
    assert (await _pay(api_client, 4, 100000, o["transfer_note"])).json()["matched"] is False

    promos = (await db.scalars(select(Promotion))).all()
    assert [(p.kind, p.amount_off, p.owner_user_id) for p in promos] == [
        ("reward", Decimal("100000"), rider.id)
    ]
    assert len((await db.scalars(select(BankTransfer))).all()) == 3  # mọi khoản đều còn dấu vết


@pytest.mark.money
async def test_menh_gia_la_thi_bi_tu_choi(db, api_client, store):
    rider = await create_rider(db)
    for amount in ("1", "150000", None):
        r = await api_client.post(
            "/api/v1/rider/membership/orders",
            json={"kind": "gift_card", "amount": amount},
            headers=_auth(rider),
        )
        assert r.status_code == 400


@pytest.mark.money
async def test_cuoc_that_thap_hon_the_thi_the_con_nguyen(db):
    """Thẻ đã trả tiền: chuyến không giảm được đồng nào thì không được tiêu mất thẻ."""
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    db.add(
        Promotion(
            code="QT1",
            kind="reward",
            title="Thẻ",
            amount_off=Decimal("100000"),
            min_fare=Decimal("100000"),
            total_limit=1,
            owner_user_id=rider.id,
        )
    )
    trip = await create_trip(db, rider, driver)
    trip.estimated_fare = Decimal("120000")
    await db.commit()
    await promo_service.reserve(db, rider, trip, "QT1")
    trip.final_fare = Decimal("90000")
    assert await promo_service.apply_on_complete(db, trip) == 0
    assert (await promo_service.quote(db, rider, "QT1", Decimal("150000"))).discount == 100000


@pytest.mark.money
async def test_goi_hoi_vien_khong_chuyen_duoc_va_het_luot_thi_thoi(db, api_client, store):
    rider = await create_rider(db)
    friend = await create_rider(db, phone="0900000009")
    # App gửi giá tự chế: máy chủ bỏ qua, lấy giá trong cấu hình.
    o = await _order(api_client, rider, kind="membership", amount="1000")
    assert Decimal(o["amount"]) == settings.MEMBERSHIP_PRICE
    await _pay(api_client, 7, int(settings.MEMBERSHIP_PRICE), o["transfer_note"])
    code = (
        await api_client.get(f"/api/v1/rider/membership/orders/{o['id']}", headers=_auth(rider))
    ).json()["voucher_code"]

    q = await promo_service.quote(db, rider, code, Decimal("1000000"))
    assert q.discount == settings.MEMBERSHIP_MAX_DISCOUNT
    with pytest.raises(AppError):
        await promo_service.quote(db, friend, code, Decimal("200000"))
    with pytest.raises(AppError):
        await promo_service.transfer(db, rider, code, friend.phone)
    # Còn hạn thì không bán chồng thêm gói nữa.
    again = await api_client.post(
        "/api/v1/rider/membership/orders", json={"kind": "membership"}, headers=_auth(rider)
    )
    assert again.status_code == 409


@pytest.mark.security
async def test_khong_xem_duoc_don_cua_nguoi_khac(db, api_client, store):
    a, b = await create_rider(db), await create_rider(db, phone="0900000009")
    o = await _order(api_client, a, kind="gift_card", amount="100000")
    r = await api_client.get(f"/api/v1/rider/membership/orders/{o['id']}", headers=_auth(b))
    assert r.status_code == 404


# --- ZaloPay ------------------------------------------------------------------------------


@pytest.fixture
def zlp(monkeypatch):
    for k, v in {"ZALOPAY_APP_ID": "2553", "ZALOPAY_KEY1": "k1", "ZALOPAY_KEY2": "k2"}.items():
        monkeypatch.setattr(settings, k, v)
    sent: list[tuple[str, dict]] = []
    state = {"status": None}

    async def fake_post(path, form):
        sent.append((path, form))
        if path == "bind":
            return {"return_code": 1, "deep_link": "zalopay://launch/x"}
        if path == "query" and state["status"]:
            return {
                "return_code": 1,
                "data": {
                    "status": state["status"],
                    "binding_id": "b1",
                    "pay_token": "token-bi-mat",
                    "masked_user_phone": "****6938",
                },
            }
        return {"return_code": 1}

    monkeypatch.setattr(zalopay, "_post", fake_post)
    return sent, state


URL = "/api/v1/rider/payment-methods"


@pytest.mark.security
async def test_lien_ket_zalopay_chi_tin_ket_qua_hoi_thang_zalopay(db, api_client, zlp):
    sent, state = zlp
    rider = await create_rider(db)
    r = await api_client.post(f"{URL}/zalopay", headers=_auth(rider))
    assert r.json()["deep_link"].startswith("zalopay://")
    form = sent[0][1]
    parts = ("app_id", "app_trans_id", "binding_data", "binding_type", "identifier", "max_amount")
    raw = "|".join(str(form[k]) for k in (*parts, "req_date"))
    assert form["mac"] == zalopay.sign("k1", raw)  # đúng thứ tự trường trong tài liệu ZaloPay

    data = json.dumps({"app_trans_id": form["app_trans_id"], "status": 1})
    cb = "/api/v1/public/zalopay/callback"
    fake = await api_client.post(cb, json={"data": data, "mac": "gia"})
    assert fake.json()["return_code"] == -1
    # Chữ ký đúng nhưng ZaloPay chưa xác nhận thì vẫn chưa tính là liên kết.
    good = {"data": data, "mac": zalopay.sign("k2", data), "type": 2}
    await api_client.post(cb, json=good)
    assert (await api_client.get(URL, headers=_auth(rider))).json()["zalopay"][
        "status"
    ] == "pending"

    state["status"] = 1
    await api_client.post(cb, json=good)
    out = await api_client.get(URL, headers=_auth(rider))
    assert out.json()["zalopay"] == {
        "available": True,
        "status": "linked",
        "masked_phone": "****6938",
    }
    link = await db.get(WalletLink, rider.id)
    assert "token-bi-mat" not in out.text and link.pay_token_encrypted != "token-bi-mat"
    assert decrypt_national_id(link.pay_token_encrypted) == "token-bi-mat"

    assert (await api_client.delete(f"{URL}/zalopay", headers=_auth(rider))).status_code == 204
    assert sent[-1][0] == "unbind"
    assert (await api_client.get(URL, headers=_auth(rider))).json()["zalopay"]["status"] == "none"


async def test_chua_co_khoa_zalopay_thi_bao_chua_mo(db, api_client):
    rider = await create_rider(db)
    assert (await api_client.get(URL, headers=_auth(rider))).json()["zalopay"]["available"] is False
    assert (await api_client.post(f"{URL}/zalopay", headers=_auth(rider))).status_code == 409


# --- Bảo mật, thông tin -----------------------------------------------------------------------


@pytest.mark.security
async def test_dang_xuat_may_khac_giu_lai_may_dang_dung(db, api_client, fake_redis, monkeypatch):
    import app.domains.auth.tokens as tokens

    rider = await create_rider(db)
    mine = await auth_service.issue_tokens(fake_redis, rider)
    lost = await auth_service.issue_tokens(fake_redis, rider)
    real = tokens.time.time
    monkeypatch.setattr(tokens.time, "time", lambda: real() + 2)
    r = await api_client.post(
        "/api/v1/rider/auth/logout-others",
        headers={"Authorization": f"Bearer {mine.access_token}"},
    )
    assert r.status_code == 204
    refresh = "/api/v1/public/auth/refresh"
    assert (
        await api_client.post(refresh, json={"refresh_token": lost.refresh_token})
    ).status_code == 401
    assert (
        await api_client.post(refresh, json={"refresh_token": mine.refresh_token})
    ).status_code == 200


async def test_dieu_khoan_va_cong_ty_xem_duoc_trong_app(api_client):
    terms = (await api_client.get("/api/v1/rider/info/legal/terms")).json()
    assert terms["title"] and len(terms["sections"]) > 5
    assert (await api_client.get("/api/v1/rider/info/legal/khong-co")).status_code == 422
    assert "driver_app_android_url" in (await api_client.get("/api/v1/rider/info/company")).json()
