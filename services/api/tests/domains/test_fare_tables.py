"""Bảng giá hai phần (Giá 1 / Giá 2), người được sửa giá, voucher có duyệt và chuyển nhượng.

Mỗi test trả lời "đỏ khi nào": sai tiền một chuyến, người không được phép mà sửa được giá,
voucher chưa duyệt mà chạy, hoặc voucher chuyển nhầm chủ.
"""

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.core.constants import TimeBand
from app.core.exceptions import AppError, ConflictError
from app.core.security import create_access_token
from app.domains.iam.constants import ROLES
from app.domains.pricing import service as pricing_service
from app.domains.pricing import tables
from app.domains.pricing.constants import Tariff
from app.domains.pricing.models import FareTable, PricingEditor
from app.domains.promotions import service as promo_service
from app.domains.promotions.models import Promotion, PromotionRedemption, VoucherTransfer
from app.domains.trips import service as trips_service
from app.domains.trips.schemas import TripCreate
from tests.conftest import create_driver, create_rider, create_trip
from tests.domains.test_iam import make_staff, staff_headers

NOW = datetime.now(timezone.utc)
STD = {
    "kind": "standard",
    "name": "Giá 2 chuẩn",
    "a_km": Decimal("2"),
    "a_price": Decimal("60000"),
    "b_price_per_km": Decimal("15000"),
    "b_until_km": Decimal("20"),
    "b_factor": Decimal("0.8"),
    "starts_at": None,
    "ends_at": None,
}
PROMO = dict(
    STD,
    kind="promo",
    name="Giá 1 cuối tuần",
    a_price=Decimal("50000"),
    b_price_per_km=Decimal("12000"),
    starts_at=NOW - timedelta(hours=1),
    ends_at=NOW + timedelta(hours=5),
)


async def _editor(db, email="gia@goan.vn"):
    staff = await make_staff(db, email=email, roles=["pricing_manager"])
    db.add(PricingEditor(staff_id=staff.id))
    await db.commit()
    return staff


async def _publish(db, data) -> FareTable:
    staff = await _editor(db, email=f"{uuid.uuid4().hex[:8]}@goan.vn")
    t = await tables.create_draft(db, staff, **data)
    await tables.publish(db, staff, t.id)
    await db.commit()
    return t


def _user_headers(user) -> dict:
    return {"Authorization": f"Bearer {create_access_token(str(user.id), user.role.value)}"}


# --- Tính tiền ------------------------------------------------------------------------


@pytest.mark.money
@pytest.mark.unit
def test_phan_a_tron_goi_phan_b_theo_km_qua_moc_thi_nhan_he_so():
    """Đỏ khi: tính phần A theo km, hoặc quên hệ số sau mốc km, hoặc áp hệ số cả đoạn trước mốc."""
    t = Tariff(
        a_km=Decimal("2"),
        a_price=Decimal("60000"),
        b_price_per_km=Decimal("15000"),
        b_until_km=Decimal("20"),
        b_factor=Decimal("0.8"),
    )
    # Ngắn hơn phần A vẫn trả trọn gói A.
    assert pricing_service.tariff_fare(t, Decimal("0.6"), TimeBand.NORMAL) == Decimal("60000")
    # 10 km: A + 8 km × 15.000.
    assert pricing_service.tariff_fare(t, Decimal("10"), TimeBand.NORMAL) == Decimal("180000")
    # 30 km: A + 18 km × 15.000 + 10 km × 15.000 × 0,8.
    assert pricing_service.tariff_fare(t, Decimal("30"), TimeBand.NORMAL) == Decimal("450000")
    # Giờ đêm nhân hệ số khung giờ (1,2) cho cả A và B.
    assert pricing_service.tariff_fare(t, Decimal("10"), TimeBand.NIGHT) == Decimal("216000")


@pytest.mark.money
async def test_chua_xuat_ban_bang_nao_thi_van_tinh_bieu_gia_cu(db):
    """Đỏ khi: nâng cấp xong mà giá chạy thật đổi ngay, trước khi người sửa giá xuất bản."""
    rule = await pricing_service.get_fare_rule(db, TimeBand.NORMAL, at=NOW)
    assert rule.tariff is None and rule.base_fee == Decimal("30000")


@pytest.mark.money
async def test_chuyen_moi_tinh_theo_gia_2_va_giu_nguyen_bang_da_chot(db):
    """Đỏ khi: xuất bản bảng mới làm đổi cước của chuyến đã đặt trước đó."""
    old = await _publish(db, STD)
    rider = await create_rider(db)
    trip, est = await trips_service.create_trip(
        db,
        rider,
        TripCreate(pickup={"lat": 16.06, "lng": 108.22}, dropoff={"lat": 16.08, "lng": 108.24}),
    )
    assert trip.fare_table_id == old.id
    assert est.time_fee == Decimal("0") and est.base_fee in (
        Decimal("60000"),
        Decimal("72000"),
        Decimal("81000"),
    )
    await _publish(db, dict(STD, name="Giá 2 tăng", a_price=Decimal("90000")))
    await db.refresh(old)
    assert old.status == "retired"
    locked = await pricing_service.get_fare_rule(db, trip.time_band, table_id=trip.fare_table_id)
    assert locked.tariff is not None and locked.tariff.a_price == Decimal("60000")


@pytest.mark.money
async def test_trong_gio_gia_1_tinh_gia_1_het_gio_quay_ve_gia_2(db):
    """Đỏ khi: Giá 1 hết hạn mà hệ thống vẫn tính Giá 1 (thất thu) hoặc không quay về Giá 2."""
    await _publish(db, STD)
    promo = await _publish(db, PROMO)
    during = await pricing_service.get_fare_rule(db, TimeBand.NORMAL, at=NOW)
    assert during.table_id == promo.id and during.table_kind == "promo"
    after = await pricing_service.get_fare_rule(db, TimeBand.NORMAL, at=NOW + timedelta(hours=6))
    assert after.table_kind == "standard"


async def test_gia_1_khong_duoc_chong_thoi_gian(db):
    await _publish(db, PROMO)
    staff = await _editor(db, email="khac@goan.vn")
    t = await tables.create_draft(
        db, staff, **dict(PROMO, name="Trùng", starts_at=NOW + timedelta(hours=2))
    )
    with pytest.raises(ConflictError, match="Trùng thời gian"):
        await tables.publish(db, staff, t.id)


async def test_bang_da_xuat_ban_khong_sua_duoc_va_gia_2_khong_tu_tat_duoc(db):
    """Đỏ khi: sửa lặng lẽ bảng đã chạy, hoặc tắt Giá 2 làm hệ thống rơi về biểu giá cũ."""
    t = await _publish(db, STD)
    with pytest.raises(ConflictError):
        await tables.update_draft(db, t.id, **STD)
    with pytest.raises(AppError, match="Giá 2 mới"):
        await tables.retire(db, t.id)


async def test_gia_2_khong_co_thoi_han_gia_1_bat_buoc_co(db):
    staff = await _editor(db)
    with pytest.raises(AppError, match="không có thời hạn"):
        await tables.create_draft(db, staff, **dict(STD, ends_at=NOW))
    with pytest.raises(AppError, match="bắt đầu và kết thúc"):
        await tables.create_draft(db, staff, **dict(PROMO, ends_at=None))


# --- Ai được sửa giá ------------------------------------------------------------------


@pytest.mark.security
@pytest.mark.unit
def test_marketing_khong_con_quyen_sua_gia():
    """Đỏ khi: ai đó trả lại quyền sửa giá cho Marketing — tạo voucher và sửa giá phải tách."""
    assert "pricing:rule:write" not in ROLES["marketing"][1]
    assert "pricing:rule:write" in ROLES["pricing_manager"][1]


@pytest.mark.security
async def test_co_quyen_gia_nhung_khong_co_ten_trong_danh_sach_thi_bi_tu_choi(db, api_client):
    """Đỏ khi: chỉ cần vai trò là sửa được giá — yêu cầu là vai trò VÀ người được chỉ định."""
    h = await staff_headers(db, api_client, roles=["pricing_manager"], email="chua@goan.vn")
    body = {
        **STD,
        "a_km": "2",
        "a_price": "60000",
        "b_price_per_km": "15000",
        "b_until_km": "20",
        "b_factor": "0.8",
    }
    r = await api_client.post("/api/v1/ops/pricing/tables", json=body, headers=h)
    assert r.status_code == 403 and "danh sách" in r.json()["error"]["message"]

    staff = (await db.execute(select(PricingEditor))).scalars().all()
    assert staff == []
    from app.domains.iam.models import StaffUser

    me = (await db.execute(select(StaffUser).where(StaffUser.email == "chua@goan.vn"))).scalar_one()
    db.add(PricingEditor(staff_id=me.id))
    await db.commit()
    ok = await api_client.post("/api/v1/ops/pricing/tables", json=body, headers=h)
    assert ok.status_code == 201, ok.text
    assert ok.json()["status"] == "draft"


@pytest.mark.security
async def test_marketing_khong_tao_duoc_bang_gia_va_khong_tu_them_minh_vao_danh_sach(
    db, api_client
):
    h = await staff_headers(db, api_client, roles=["marketing"], email="mkt@goan.vn")
    body = {
        **STD,
        "a_km": "2",
        "a_price": "60000",
        "b_price_per_km": "15000",
        "b_until_km": "20",
        "b_factor": "0.8",
    }
    assert (
        await api_client.post("/api/v1/ops/pricing/tables", json=body, headers=h)
    ).status_code == 403
    r = await api_client.post(
        "/api/v1/ops/pricing/editors", json={"email": "mkt@goan.vn"}, headers=h
    )
    assert r.status_code == 403


@pytest.mark.security
async def test_chi_them_vao_danh_sach_nguoi_da_co_vai_tro_quan_ly_gia(db, api_client):
    h = await staff_headers(db, api_client, roles=["super_admin"], email="admin@goan.vn")
    await make_staff(db, email="mkt2@goan.vn", roles=["marketing"])
    r = await api_client.post(
        "/api/v1/ops/pricing/editors", json={"email": "mkt2@goan.vn"}, headers=h
    )
    assert r.status_code == 400 and "Quản lý giá" in r.json()["error"]["message"]


# --- Voucher: duyệt và áp theo Giá 1 --------------------------------------------------


@pytest.mark.security
async def test_marketing_tao_voucher_cho_duyet_nguoi_sua_gia_duyet_moi_chay(db, api_client):
    """Đỏ khi: voucher tạo xong chạy ngay, Marketing tự duyệt, hoặc người duyệt tự duyệt mã mình tạo."""
    mkt = await staff_headers(db, api_client, roles=["marketing"], email="mkt@goan.vn")
    r = await api_client.post(
        "/api/v1/ops/promotions",
        json={
            "code": "TET30",
            "title": "Tết giảm 30k",
            "amount_off": "30000",
            "level": 2,
            "purpose": "Kích cầu Tết",
        },
        headers=mkt,
    )
    assert r.status_code == 201, r.text
    assert r.json()["approval_status"] == "pending" and r.json()["created_by"] == "mkt@goan.vn"

    rider = await create_rider(db)
    with pytest.raises(AppError, match="chưa được duyệt"):
        await promo_service.quote(db, rider, "TET30", Decimal("200000"))

    assert (
        await api_client.post("/api/v1/ops/promotions/TET30/approve", json={}, headers=mkt)
    ).status_code == 403

    editor = await _editor(db, email="duyet@goan.vn")
    from tests.domains.test_iam import PASSWORD, totp_now

    login = await api_client.post(
        "/api/v1/ops/auth/login",
        json={"email": editor.email, "password": PASSWORD, "totp_code": totp_now(editor)},
    )
    eh = {"Authorization": f"Bearer {login.json()['access_token']}"}
    ok = await api_client.post("/api/v1/ops/promotions/TET30/approve", json={}, headers=eh)
    assert ok.status_code == 200 and ok.json()["approved_by"] == "duyet@goan.vn"
    q = await promo_service.quote(db, rider, "TET30", Decimal("200000"))
    assert q.discount == Decimal("30000")

    # Người sửa giá tự tạo voucher thì cũng không tự duyệt được.
    await api_client.post(
        "/api/v1/ops/promotions",
        json={"code": "TUTAO", "title": "Tự tạo", "amount_off": "1000"},
        headers=await staff_headers(db, api_client, roles=["super_admin"], email="sa@goan.vn"),
    )
    sa = (await db.execute(select(Promotion).where(Promotion.code == "TUTAO"))).scalar_one()
    sa.created_by_staff_id = editor.id
    await db.commit()
    self_ok = await api_client.post("/api/v1/ops/promotions/TUTAO/approve", json={}, headers=eh)
    assert self_ok.status_code == 403


@pytest.mark.money
async def test_gia_2_khong_ap_voucher_gia_1_thi_ap(db):
    """Đỏ khi: khách dùng voucher lúc đang tính Giá 2 (spec: Giá 2 không áp voucher)."""
    await _publish(db, STD)
    rider = await create_rider(db)
    db.add(Promotion(code="CN20", title="CN", amount_off=Decimal("20000")))
    await db.commit()
    with pytest.raises(AppError, match="giá ưu đãi"):
        await promo_service.quote(db, rider, "CN20", Decimal("200000"))
    await _publish(db, PROMO)
    assert (await promo_service.quote(db, rider, "CN20", Decimal("200000"))).discount == Decimal(
        "20000"
    )


@pytest.mark.money
async def test_voucher_gia_giam_dung_phan_chenh_so_voi_gia_1(db):
    """Đỏ khi: voucher giá giảm sai — số giảm phải bằng cước Giá 1 trừ cước theo giá của voucher."""
    await _publish(db, STD)
    await _publish(db, PROMO)
    rider = await create_rider(db)
    db.add(
        Promotion(
            code="KM9K",
            title="Km sau 9k",
            b_price_per_km=Decimal("9000"),
            min_distance_km=Decimal("3"),
        )
    )
    await db.commit()
    # 10 km giờ thường: Giá 1 = 50.000 + 8 × 12.000; voucher = 50.000 + 8 × 9.000 → giảm 24.000.
    q = await promo_service.quote(
        db, rider, "KM9K", Decimal("146000"), distance_km=Decimal("10"), time_band=TimeBand.NORMAL
    )
    assert q.discount == Decimal("24000")
    with pytest.raises(AppError, match="3 km"):
        await promo_service.quote(db, rider, "KM9K", Decimal("50000"), distance_km=Decimal("1"))


# --- Tra cứu và chuyển nhượng ---------------------------------------------------------


async def _reward(db, owner, code="QUA50"):
    p = Promotion(
        code=code, kind="reward", title="Quà", amount_off=Decimal("50000"), owner_user_id=owner.id
    )
    db.add(p)
    await db.commit()
    return p


@pytest.mark.security
async def test_nguoi_chua_dang_nhap_tra_ma_khong_biet_chu_voucher(db, api_client):
    owner = await create_rider(db)
    await _reward(db, owner)
    r = await api_client.get("/api/v1/public/vouchers/lookup/qua50")
    assert r.status_code == 200
    body = r.json()
    assert body["personal"] is True and body["owned"] is None and body["usable"] is False
    assert str(owner.id) not in r.text and owner.phone not in r.text
    # Mã chưa duyệt: trả như không tồn tại, không lộ chương trình sắp chạy.
    db.add(Promotion(code="SAPCHAY", title="x", amount_off=Decimal("1"), approval_status="pending"))
    await db.commit()
    assert (await api_client.get("/api/v1/public/vouchers/lookup/SAPCHAY")).status_code == 404


@pytest.mark.security
async def test_chuyen_voucher_cho_nguoi_khac_va_chi_chu_moi_dung_duoc(db, api_client):
    """Đỏ khi: người không sở hữu chuyển được, chuyển xong chủ cũ vẫn dùng, hoặc mất dấu lịch sử."""
    a = await create_rider(db, phone="0901111111")
    b = await create_rider(db, phone="0902222222")
    driver, _ = await create_driver(db, phone="0903333333")
    await _reward(db, a)

    # Tài xế không phải chủ → không chuyển được.
    r = await api_client.post(
        "/api/v1/driver/vouchers/QUA50/transfer",
        json={"phone": "0902222222"},
        headers=_user_headers(driver),
    )
    assert r.status_code == 400 and "không thuộc" in r.json()["error"]["message"]

    ok = await api_client.post(
        "/api/v1/rider/vouchers/QUA50/transfer",
        json={"phone": "0902222222"},
        headers=_user_headers(a),
    )
    assert ok.status_code == 200, ok.text
    with pytest.raises(AppError, match="không thuộc"):
        await promo_service.quote(db, a, "QUA50", Decimal("200000"))
    assert (await promo_service.quote(db, b, "QUA50", Decimal("200000"))).discount == Decimal(
        "50000"
    )
    mine = await api_client.get("/api/v1/rider/vouchers", headers=_user_headers(b))
    assert [v["code"] for v in mine.json()] == ["QUA50"]
    hist = (await db.execute(select(VoucherTransfer))).scalars().all()
    assert [(h.from_user_id, h.to_user_id) for h in hist] == [(a.id, b.id)]


@pytest.mark.security
async def test_khong_chuyen_voucher_da_dung_hoac_qua_so_lan(db):
    a = await create_rider(db, phone="0901111111")
    b = await create_rider(db, phone="0902222222")
    p = await _reward(db, a)
    p.transfer_count = 3
    await db.commit()
    with pytest.raises(AppError, match="đủ 3 lần"):
        await promo_service.transfer(db, a, "QUA50", "0902222222")

    p2 = await _reward(db, a, code="DADUNG")
    trip = await create_trip(db, a)
    db.add(
        PromotionRedemption(promotion_id=p2.id, rider_id=a.id, trip_id=trip.id, status="applied")
    )
    await db.commit()
    with pytest.raises(AppError, match="đã được dùng"):
        await promo_service.transfer(db, a, "DADUNG", "0902222222")
    await _reward(db, b, code="CUAB")
    with pytest.raises(AppError, match="chính mình"):
        await promo_service.transfer(db, b, "CUAB", b.phone)


@pytest.mark.security
async def test_tai_xe_tra_ma_biet_minh_khong_dung_nhung_chuyen_duoc_cho_khach(db, api_client):
    driver, _ = await create_driver(db, phone="0903333333")
    await _reward(db, driver, code="TXQUA")
    r = await api_client.get("/api/v1/driver/vouchers/TXQUA", headers=_user_headers(driver))
    body = r.json()
    assert body["owned"] is True and body["usable"] is False and body["transferable"] is True
