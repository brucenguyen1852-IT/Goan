"""Tài xế đưa QR rồi kéo khách, quán làm riêng: bắt dấu hiệu, và giữ khách quen ở lại app."""

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.config import settings
from app.core.constants import (
    FraudDetectedBy,
    FraudSeverity,
    FraudType,
    OnlineStatus,
    PartnerType,
    TripStatus,
    WalletTransactionType,
)
from app.core.exceptions import NotFoundError
from app.core.security import create_access_token
from app.domains.chat import service as chat_service
from app.domains.fraud import guards, private_deals
from app.domains.fraud.models import FraudIncident, FraudReviewQueue
from app.domains.matching import service as matching
from app.domains.partners import portal
from app.domains.partners.models import Partner
from app.domains.payments.models import WalletTransaction
from app.domains.trips import repository as trips_repo
from app.domains.trips import service as trips_service
from app.domains.trips.schemas import TripCreate
from app.domains.users import service as users_service
from app.redis_client import DRIVER_GEO_KEY
from tests.conftest import create_driver, create_rider, create_trip
from tests.domains.test_iam import staff_headers

PICKUP, DROPOFF = (10.776, 106.700), (10.800, 106.660)


def _head(user) -> dict:
    return {"Authorization": f"Bearer {create_access_token(str(user.id), user.role.value)}"}


async def _queue(db) -> list[FraudReviewQueue]:
    return list((await db.execute(select(FraudReviewQueue))).scalars().all())


async def _confirmed(db, driver, *, days_ago: int = 1) -> None:
    db.add(
        FraudIncident(
            driver_id=driver.id,
            fraud_type=FraudType.OFF_APP_PAYMENT,
            detected_by=FraudDetectedBy.REPORT,
            severity=FraudSeverity.WARNING,
            created_at=datetime.now(timezone.utc) - timedelta(days=days_ago),
        )
    )
    await db.commit()


# --- Tin nhắn ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [
        "Lần sau anh gọi em trực tiếp nhé",
        "lan sau goi em 0901234567 khoi qua app",
        "Kết bạn Zalo với em đi",
        "anh huỷ chuyến đi rồi em chở, trả tiền mặt",
        "Đi riêng em lấy rẻ hơn app",
    ],
)
def test_nhan_ra_loi_ru_di_rieng_ke_ca_khong_dau(body):
    assert private_deals.is_invite(body)


@pytest.mark.parametrize(
    "body",
    [
        "Em tới cổng rồi anh ơi",
        "Anh chuyển khoản cho em cũng được ạ",  # khách đang trả thẳng tài xế: đây là chuyện thường
        "Anh trả bằng ZaloPay được không",
        "Em gọi anh mà không được",
        "Anh mở app quét mã giúp em",
    ],
)
def test_cau_binh_thuong_khong_bi_nghi(body):
    """Đỏ khi hàng chờ ngập tin vô hại: người duyệt sẽ thôi không đọc nữa."""
    assert not private_deals.is_invite(body)


async def _trip_chat(db):
    rider = await create_rider(db)
    driver, _ = await create_driver(db)
    trip = await create_trip(db, rider, driver)
    conv = await chat_service.get_or_create_trip_conversation(
        db, trip_id=trip.id, rider_id=rider.id, driver_id=driver.id
    )
    return rider, driver, trip, conv


async def test_tai_xe_ru_rieng_thi_console_thay_dung_cau_do(api_client, db):
    """Trước đây tin bị gắn cờ mà không màn hình nào đọc cờ: coi như không bắt."""
    rider, driver, trip, conv = await _trip_chat(db)
    await chat_service.send_message(db, conv, body="Lần sau gọi em trực tiếp", sender_user=rider)
    assert await _queue(db) == []  # khách nói thì không ghi tội cho tài xế
    msg, _ = await chat_service.send_message(
        db, conv, body="Lần sau anh gọi em, khỏi qua app", sender_user=driver
    )
    (item,) = await _queue(db)
    assert item.details["trip_id"] == str(trip.id) and item.details["hold_payout"] is False
    assert "khỏi qua app" not in str(item.details)  # không chép nội dung ra ngoài hạn lưu trữ
    staff = await staff_headers(db, api_client, roles=["risk_analyst"])
    got = (await api_client.get("/api/v1/ops/risk/queue", headers=staff)).json()
    assert got[0]["evidence"]["message"] == msg.body


# --- Huỷ chuyến rồi vẫn chở ---------------------------------------------------------------


async def _met_then_cancelled(db, redis):
    rider = await create_rider(db)
    driver, profile = await create_driver(db)  # đứng ngay điểm đón
    trip = await create_trip(db, rider, driver)
    await trips_service.cancel_trip(db, trip, rider, "Tôi đổi kế hoạch", redis=redis)
    profile.online_status = OnlineStatus.ONLINE
    await db.commit()
    return rider, driver, profile, trip


async def test_huy_chuyen_roi_tai_xe_van_toi_diem_den_thi_bi_ghi(db, fake_redis):
    _, driver, profile, trip = await _met_then_cancelled(db, fake_redis)
    assert not await private_deals.check_position(db, fake_redis, profile, 10.79, 106.68)
    await users_service.update_location(db, fake_redis, profile, *DROPOFF)
    (item,) = await _queue(db)
    assert item.driver_id == driver.id and item.details["hold_payout"] is True
    assert item.details["trip_id"] == str(trip.id)
    await users_service.update_location(db, fake_redis, profile, *DROPOFF)
    assert (await _queue(db))[0].details["occurrences"] == 1  # đứng đó thì chỉ tính một lần


async def test_nhan_chuyen_khac_roi_moi_di_qua_thi_khong_nghi(db, fake_redis):
    _, _, profile, _ = await _met_then_cancelled(db, fake_redis)
    profile.online_status = OnlineStatus.ON_TRIP
    await private_deals.check_position(db, fake_redis, profile, *PICKUP)
    profile.online_status = OnlineStatus.ONLINE
    assert not await private_deals.check_position(db, fake_redis, profile, *DROPOFF)
    assert await _queue(db) == []


async def test_khach_da_di_voi_nguoi_khac_qua_app_thi_khong_nghi(db, fake_redis):
    _, _, profile, trip = await _met_then_cancelled(db, fake_redis)
    trip.status = TripStatus.COMPLETED
    await db.commit()
    assert not await private_deals.check_position(db, fake_redis, profile, *DROPOFF)


async def test_chua_gap_nhau_ma_huy_thi_khong_theo_doi(db, fake_redis):
    rider = await create_rider(db)
    driver, profile = await create_driver(db)
    profile.current_lat, profile.current_lng = 10.90, 106.80
    trip = await create_trip(db, rider, driver)
    await trips_service.cancel_trip(db, trip, rider, None, redis=fake_redis)
    assert not await private_deals.check_position(db, fake_redis, profile, *DROPOFF)


@pytest.mark.money
async def test_dau_hieu_nang_den_sau_van_giu_duoc_tien(db):
    """Gộp vào mục nhẹ mà quên giữ tiền thì tài xế rút sạch trong lúc chờ xem."""
    driver, _ = await create_driver(db)
    common = {"driver_id": driver.id, "kind": FraudType.OFF_APP_PAYMENT}
    await guards.open_review(db, reason="Nhẹ", score=0.4, hold_payout=False, **common)
    assert not await guards.has_payout_hold(db, driver.id)
    item = await guards.open_review(db, reason="Nặng", score=0.8, rider_note="abc", **common)
    assert await guards.has_payout_hold(db, driver.id)
    assert item.details["also"] == "Nặng" and item.details["rider_note"] == "abc"


# --- Khách và quán báo ---------------------------------------------------------------------


@pytest.mark.security
async def test_chi_khach_cua_chuyen_bao_duoc(api_client, db):
    rider = await create_rider(db)
    other = await create_rider(db, phone="0900000009")
    driver, _ = await create_driver(db)
    trip = await create_trip(db, rider, driver)
    url = f"/api/v1/rider/trips/{trip.id}/report-private-deal"
    assert (await api_client.post(url, json={}, headers=_head(other))).status_code == 403
    assert (await api_client.post(url, json={}, headers=_head(driver))).status_code == 403
    assert await _queue(db) == []
    r = await api_client.post(url, json={"note": "Bảo huỷ app"}, headers=_head(rider))
    assert r.status_code == 204
    (item,) = await _queue(db)
    assert item.driver_id == driver.id and item.details["rider_note"] == "Bảo huỷ app"


async def _point(db, driver, **kw) -> Partner:
    p = Partner(
        type=PartnerType.RESTAURANT,
        name="Quán Ba",
        lat=PICKUP[0],
        lng=PICKUP[1],
        qr_code_token=uuid.uuid4().hex[:12],
        created_by_driver_id=driver.id if driver else None,
        **kw,
    )
    db.add(p)
    await db.commit()
    return p


@pytest.mark.security
async def test_quan_bao_qua_link_rieng(api_client, db):
    driver, _ = await create_driver(db)
    point = await _point(db, driver)
    path = "/t/doi-tac/" + (await portal.issue_link(db, point)).rsplit("/", 1)[1]
    shown = await api_client.get(path)
    assert f"action='{path}/bao'" in shown.text
    assert "form-action 'self'" in shown.headers["content-security-policy"]
    assert (await api_client.post(f"{path}/bao", data={"note": " "})).status_code == 400
    assert (await api_client.post("/t/doi-tac/sai/bao", data={"note": "abcdef"})).status_code == 404
    assert await _queue(db) == []
    r = await api_client.post(f"{path}/bao", data={"note": "Bảo khách gọi số riêng"})
    assert r.status_code == 200
    (item,) = await _queue(db)
    assert item.driver_id == driver.id and item.details["venue"] == "Quán Ba"


# --- Hậu quả và phần thưởng -----------------------------------------------------------------


async def test_da_bi_xac_nhan_thi_mat_quyen_moi_truoc_co_thoi_han(db, fake_redis):
    owner, _ = await create_driver(db)
    near, _ = await create_driver(db, phone="0900000006", qr_token="gan")
    await fake_redis.geoadd(DRIVER_GEO_KEY, (106.705, 10.780, str(owner.id)))
    await fake_redis.geoadd(DRIVER_GEO_KEY, (106.7001, 10.7761, str(near.id)))
    point = await _point(db, owner)
    trip = await create_trip(db, await create_rider(db), status=TripStatus.MATCHING)
    trip.restaurant_partner_id = point.id
    await _confirmed(db, owner, days_ago=settings.PRIVATE_DEAL_SIDELINE_DAYS + 1)
    assert await matching._first_choices(db, trip) == [owner.id]  # vi phạm cũ đã hết hạn
    await _confirmed(db, owner)
    first = await matching.send_wave(db, fake_redis, trip)
    assert first[0].driver_id == near.id


async def test_goi_lai_dung_tai_xe_quen_duoc_moi_truoc(db, fake_redis):
    rider = await create_rider(db)
    known, _ = await create_driver(db)
    near, _ = await create_driver(db, phone="0900000006", qr_token="gan")
    await fake_redis.geoadd(DRIVER_GEO_KEY, (106.705, 10.780, str(known.id)))
    await fake_redis.geoadd(DRIVER_GEO_KEY, (106.7001, 10.7761, str(near.id)))
    old = await create_trip(db, rider, known, status=TripStatus.RATED)
    body = {
        "pickup": {"lat": PICKUP[0], "lng": PICKUP[1]},
        "dropoff": {"lat": DROPOFF[0], "lng": DROPOFF[1]},
        "rebook_trip_id": old.id,
    }
    trip, _ = await trips_service.create_trip(db, rider, TripCreate(**body))
    trip.status = TripStatus.MATCHING
    await db.commit()
    assert [d.driver_id for d in await matching.send_wave(db, fake_redis, trip)] == [known.id]
    # Không nhận thì khách không bị kẹt lại chờ.
    assert [d.driver_id for d in await matching.send_wave(db, fake_redis, trip)] == [near.id]


@pytest.mark.security
async def test_khong_goi_lai_duoc_tai_xe_cua_chuyen_nguoi_khac(db):
    known, _ = await create_driver(db)
    old = await create_trip(db, await create_rider(db), known, status=TripStatus.COMPLETED)
    stranger = await create_rider(db, phone="0900000009")
    here = {"lat": PICKUP[0], "lng": PICKUP[1]}
    there = {"lat": DROPOFF[0], "lng": DROPOFF[1]}
    with pytest.raises(NotFoundError):
        await trips_service.create_trip(
            db, stranger, TripCreate(pickup=here, dropoff=there, rebook_trip_id=old.id)
        )


async def _finish_via_point(db, *, rate="0.05", confirmed=False, discount="0", commission="0"):
    """Người đưa mã đang bận, tài xế khác chạy. Trả về (người đưa mã, chuyến, các khoản thưởng)."""
    settings.DRIVER_POINT_BONUS_RATE = Decimal(rate)
    owner, _ = await create_driver(db)
    other, _ = await create_driver(db, phone="0900000006", qr_token="khac")
    if confirmed:
        await _confirmed(db, owner)
    point = await _point(db, owner, commission_rate=Decimal(commission))
    trip = await create_trip(
        db,
        await create_rider(db),
        other,
        status=TripStatus.IN_PROGRESS,
        qr_verified=True,
        started_at=datetime.now(timezone.utc) - timedelta(minutes=20),
    )
    trip.restaurant_partner_id = point.id
    trip.discount_amount = Decimal(discount)
    now = datetime.now(timezone.utc)
    await trips_repo.add_gps_log(db, trip.id, *PICKUP, now)
    await trips_repo.add_gps_log(db, trip.id, *DROPOFF, now + timedelta(seconds=1))
    await db.commit()
    await trips_service.complete_trip(db, trip, other, lat=DROPOFF[0], lng=DROPOFF[1])
    rows = await db.execute(
        select(WalletTransaction).where(
            WalletTransaction.type == WalletTransactionType.INCENTIVE,
            WalletTransaction.trip_id == trip.id,
        )
    )
    return owner, trip, list(rows.scalars().all())


@pytest.fixture
def muc_thuong():
    """Trả mức thưởng về như cũ sau mỗi bài."""
    before = settings.DRIVER_POINT_BONUS_RATE
    yield
    settings.DRIVER_POINT_BONUS_RATE = before


@pytest.mark.money
async def test_nguoi_dua_ma_duoc_thuong_ke_ca_khi_nguoi_khac_chay(db, muc_thuong):
    owner, trip, paid = await _finish_via_point(db)
    assert [(t.driver_id, t.amount) for t in paid] == [
        (owner.id, (trip.final_fare * Decimal("0.05")).quantize(Decimal("1")))
    ]
    # Tiền thưởng từ phần GoAn, không ăn vào phần của người lái.
    assert trip.driver_payout + trip.platform_commission >= trip.final_fare


@pytest.mark.money
async def test_tat_thuong_hoac_da_vi_pham_thi_khong_tra(db, muc_thuong):
    _, _, paid = await _finish_via_point(db, confirmed=True)
    assert paid == []


@pytest.mark.money
async def test_mac_dinh_chua_tra_thuong(db):
    assert settings.DRIVER_POINT_BONUS_RATE == 0
    _, _, paid = await _finish_via_point(db, rate="0")
    assert paid == []


@pytest.mark.money
async def test_thuong_khong_vuot_so_goan_thuc_giu(db, muc_thuong):
    """Quán đã ăn 18% trong 20% của GoAn thì thưởng 5% là lỗ mỗi chuyến."""
    _, trip, paid = await _finish_via_point(db, commission="18")
    quan = (trip.final_fare * Decimal("0.18")).quantize(Decimal("1"))
    assert sum(t.amount for t in paid) == trip.platform_commission - quan
