"""Tìm tài xế theo đợt, và tài xế nhả chuyến thì tự tìm người khác."""

import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.config import settings
from app.core.constants import OnlineStatus, TripEventType, TripStatus
from app.core.exceptions import AppError, PermissionDeniedError
from app.domains.chat import service as chat_service
from app.domains.chat.models import Conversation
from app.domains.matching import service as matching
from app.domains.trips import events as trip_events
from app.domains.trips import repository as trips_repo
from app.domains.trips import service as trips_service
from app.domains.users import service as users_service
from app.redis_client import DRIVER_GEO_KEY, DRIVER_SEEN_KEY, TRIP_OFFER_KEY, TRIP_WAVE_KEY
from tests.conftest import create_driver, create_rider, create_trip

LAT, LNG = 10.776, 106.700


@pytest.fixture(autouse=True)
def _ws_gia(monkeypatch, fake_redis):
    """Ghi lại ai được gửi gì, thay cho WebSocket thật."""
    sent: list[tuple[str, str]] = []

    async def notify_user(user_id, event, **data):
        sent.append((str(user_id), event.value))

    async def notify_users(user_ids, event, **data):
        for uid in user_ids:
            sent.append((str(uid), event.value))

    monkeypatch.setattr("app.domains.notifications.service.notify_user", notify_user)
    monkeypatch.setattr("app.domains.notifications.service.notify_users", notify_users)
    return sent


async def _drivers(db, redis, n: int):
    out = []
    for i in range(n):
        user, profile = await create_driver(db, phone=f"09010000{i:02d}")
        await redis.geoadd(DRIVER_GEO_KEY, [LNG, LAT + (i + 1) * 0.002, str(user.id)])
        out.append((user, profile))
    return out


async def _searching_trip(db, rider):
    trip = await create_trip(db, rider, status=TripStatus.REQUESTED)
    trip.matched_at = None
    await db.commit()
    return trip


def _offered(sent):
    return [uid for uid, ev in sent if ev == "trip_offer"]


async def _qua_han_dot(redis, trip):
    old = time.time() - settings.MATCHING_OFFER_TTL_SECONDS - 1
    await redis.set(TRIP_WAVE_KEY.format(trip_id=trip.id), str(old))


async def test_het_dot_dau_thi_moi_nhom_ke_tiep_khong_moi_lai_nguoi_cu(
    db, fake_redis, _ws_gia, monkeypatch
):
    """QA-MATCH-20: trước đây mời 5 người một lần rồi thôi — cả 5 không để ý máy là khách mất chuyến
    dù ngay phía sau còn hàng chục tài xế rảnh."""
    monkeypatch.setattr(settings, "MATCHING_OFFER_FANOUT", 2)
    ds = await _drivers(db, fake_redis, 5)
    trip = await _searching_trip(db, await create_rider(db))

    await matching.start_matching(db, fake_redis, trip)
    assert _offered(_ws_gia) == [str(u.id) for u, _ in ds[:2]]

    assert await matching.advance_searches(db, fake_redis) == 0, "Chưa hết hạn trả lời thì chưa mời"
    await _qua_han_dot(fake_redis, trip)
    await matching.advance_searches(db, fake_redis)

    assert _offered(_ws_gia) == [str(u.id) for u, _ in ds[:4]]
    assert trip.status is TripStatus.MATCHING


async def test_tat_ca_bo_qua_thi_moi_dot_moi_ngay(db, fake_redis, _ws_gia, monkeypatch):
    """QA-MATCH-21: ai cũng đã bấm bỏ qua thì chờ thêm chỉ làm khách sốt ruột."""
    monkeypatch.setattr(settings, "MATCHING_OFFER_FANOUT", 1)
    ds = await _drivers(db, fake_redis, 2)
    trip = await _searching_trip(db, await create_rider(db))
    await matching.start_matching(db, fake_redis, trip)
    await matching.decline_offer(fake_redis, trip.id, ds[0][0].id)
    await fake_redis.set(TRIP_WAVE_KEY.format(trip_id=trip.id), str(time.time() - 4))

    await matching.advance_searches(db, fake_redis)

    assert _offered(_ws_gia)[-1] == str(ds[1][0].id)


async def test_khong_co_ai_gan_thi_van_tim_tai_xe_vua_bat_ca_duoc_moi(db, fake_redis, _ws_gia):
    """QA-MATCH-22: chưa có ai lúc đặt không có nghĩa là 30 giây sau cũng không có."""
    trip = await _searching_trip(db, await create_rider(db))
    await matching.start_matching(db, fake_redis, trip)
    assert trip.status is TripStatus.MATCHING

    ds = await _drivers(db, fake_redis, 1)
    await fake_redis.set(TRIP_WAVE_KEY.format(trip_id=trip.id), str(time.time() - 6))
    await matching.advance_searches(db, fake_redis)

    assert _offered(_ws_gia) == [str(ds[0][0].id)]


async def test_het_gio_tim_thi_bao_khong_co_tai_xe(db, fake_redis):
    """QA-MATCH-23: tìm mãi cũng phải có điểm dừng."""
    trip = await _searching_trip(db, await create_rider(db))
    await matching.start_matching(db, fake_redis, trip)
    trip.requested_at = datetime.now(timezone.utc) - timedelta(
        seconds=settings.MATCHING_TIMEOUT_SECONDS + 1
    )
    await db.commit()

    await matching.advance_searches(db, fake_redis)

    assert trip.status is TripStatus.NO_DRIVER_FOUND


async def test_tai_xe_ban_dung_gan_khong_che_mat_nguoi_ranh(db, fake_redis, monkeypatch):
    """QA-MATCH-24: giờ cao điểm những người gần nhất đều đang chở khách. Chỉ xét vài người gần
    nhất thì báo "không có tài xế" trong khi người rảnh đứng ngay phía sau."""
    monkeypatch.setattr(settings, "MATCHING_OFFER_FANOUT", 2)
    ds = await _drivers(db, fake_redis, 9)
    for _, p in ds[:8]:
        p.online_status = OnlineStatus.ON_TRIP
    await db.commit()

    found = await matching.find_nearby_drivers(db, fake_redis, lat=LAT, lng=LNG)

    assert [d.driver_id for d in found] == [ds[8][0].id]


async def _nhan_roi_nha(db, redis):
    ds = await _drivers(db, redis, 2)
    rider = await create_rider(db)
    trip = await _searching_trip(db, rider)
    await matching.start_matching(db, redis, trip)
    await matching.accept_offer(db, redis, trip, ds[0][0].id)
    return rider, ds, trip


@pytest.mark.money
async def test_tai_xe_huy_truoc_khi_toi_thi_chuyen_duoc_chuyen_cho_nguoi_khac(
    db, fake_redis, _ws_gia
):
    """QA-MATCH-25: khách không phải đặt lại vì việc của tài xế; phụ phí đón của người cũ bị xoá."""
    rider, ds, trip = await _nhan_roi_nha(db, fake_redis)
    first, first_profile = ds[0]
    trip.pickup_surcharge = Decimal("15000")
    await db.commit()
    assert trips_service.can_rematch_after_driver_cancel(trip, first)
    _ws_gia.clear()

    await matching.release_by_driver(db, fake_redis, trip, first.id, "Xe tôi hỏng")

    assert trip.status is TripStatus.MATCHING
    assert trip.driver_id is None and trip.matched_at is None
    assert trip.pickup_surcharge == 0
    assert first_profile.online_status is OnlineStatus.ONLINE
    assert _offered(_ws_gia) == [str(ds[1][0].id)], "Người vừa nhả không được mời lại"
    with pytest.raises(PermissionDeniedError):
        await matching.accept_offer(db, fake_redis, trip, first.id)

    await matching.accept_offer(db, fake_redis, trip, ds[1][0].id)
    assert trip.driver_id == ds[1][0].id


@pytest.mark.security
async def test_doi_tai_xe_thi_nguoi_cu_roi_chat_nguoi_moi_vao(db, fake_redis):
    """QA-MATCH-26: người cũ đọc tiếp được tin nhắn là lộ địa chỉ, giờ về nhà của khách."""
    rider, ds, trip = await _nhan_roi_nha(db, fake_redis)
    await matching.release_by_driver(db, fake_redis, trip, ds[0][0].id, "Kẹt xe")
    await matching.accept_offer(db, fake_redis, trip, ds[1][0].id)

    conv = (
        await db.execute(select(Conversation).where(Conversation.trip_id == trip.id))
    ).scalar_one()
    await db.refresh(conv)
    trong_cuoc = {m.user_id for m in conv.members if m.left_at is None}
    assert trong_cuoc == {rider.id, ds[1][0].id}
    assert len(conv.members) == 3, "Rời hội thoại là ghi mốc, không xoá dòng"
    assert chat_service  # giữ import: module phải nạp được độc lập


@pytest.mark.security
async def test_nha_chuyen_van_bi_dem_la_huy_va_bat_buoc_ly_do(db, fake_redis):
    """QA-MATCH-27: chuyến không còn mang tên tài xế, nhưng số lần nhả vẫn phải đếm được."""
    _, ds, trip = await _nhan_roi_nha(db, fake_redis)
    with pytest.raises(AppError):
        await matching.release_by_driver(db, fake_redis, trip, ds[0][0].id, "  ")

    await matching.release_by_driver(db, fake_redis, trip, ds[0][0].id, "Bận đột xuất")

    since = datetime.now(timezone.utc) - timedelta(hours=1)
    assert await trips_repo.count_driver_cancellations(db, ds[0][0].id, since) == 1
    kinds = [e.event_type for e in await trip_events.list_for_trip(db, trip.id)]
    assert TripEventType.MATCHING_RETRIED in kinds


async def test_da_toi_noi_moi_huy_thi_la_huy_that(db, fake_redis):
    """QA-MATCH-28: đã đứng ở điểm đón mà huỷ (khách không có mặt) thì không gọi người khác tới."""
    _, ds, trip = await _nhan_roi_nha(db, fake_redis)
    trip.driver_arrived_at = datetime.now(timezone.utc)

    assert not trips_service.can_rematch_after_driver_cancel(trip, ds[0][0])


async def test_app_tai_xe_im_lang_qua_lau_thi_tu_tat_nhan_chuyen(db, fake_redis):
    """QA-MATCH-29: tắt máy đi ngủ mà vẫn "đang nhận chuyến" là lời mời gửi vào khoảng không."""
    im, im_p = await create_driver(db, phone="0901000001")
    moi, moi_p = await create_driver(db, phone="0901000002")
    await fake_redis.hset(DRIVER_SEEN_KEY, str(im.id), str(int(time.time()) - 31 * 60))
    await fake_redis.hset(DRIVER_SEEN_KEY, str(moi.id), str(int(time.time()) - 5 * 60))

    assert await users_service.offline_idle_drivers(db, fake_redis) == 1

    assert im_p.online_status is OnlineStatus.OFFLINE
    assert moi_p.online_status is OnlineStatus.ONLINE


async def test_moi_lai_luot_moi_thi_quen_danh_sach_cu(db, fake_redis, _ws_gia):
    """QA-MATCH-30: khách bấm "Tìm lại" thì người đã được mời lần trước phải được mời lại."""
    ds = await _drivers(db, fake_redis, 1)
    trip = await _searching_trip(db, await create_rider(db))
    await matching.start_matching(db, fake_redis, trip)
    await matching.mark_no_driver_found(db, trip)
    _ws_gia.clear()

    await matching.retry_matching(db, fake_redis, trip, trip.rider_id)

    assert _offered(_ws_gia) == [str(ds[0][0].id)]
    assert str(ds[0][0].id) in await fake_redis.smembers(TRIP_OFFER_KEY.format(trip_id=trip.id))
