"""Tranh chấp đồng thời, chạy trên Postgres THẬT với hai kết nối song song.

SQLite trong bộ nhớ bỏ qua `FOR UPDATE` nên không bài nào ở chỗ khác đỏ được khi ai đó gỡ khoá.
Bật bằng biến môi trường TEST_POSTGRES_URL (CI đặt sẵn ở job "Model khớp migration").
"""

import asyncio
import os
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.constants import OnlineStatus, TripStatus, UserStatus
from app.core.exceptions import AppError
from app.domains.escrow import service as escrow_service
from app.domains.matching import service as matching
from app.domains.payments import service as payments_service
from app.domains.payments.models import DriverWallet, WalletTransaction
from app.domains.support.models import SupportTicket
from app.domains.trips import service as trips_service
from app.domains.trips.models import Trip
from app.domains.users import repository as users_repo
from app.domains.users.models import DriverProfile, User
from app.redis_client import TRIP_OFFER_KEY
from tests.conftest import create_driver, create_rider, create_trip

URL = os.environ.get("TEST_POSTGRES_URL", "")
pytestmark = [
    pytest.mark.money,
    pytest.mark.skipif(not URL, reason="Cần TEST_POSTGRES_URL trỏ vào Postgres đã chạy migration"),
]


@pytest_asyncio.fixture
async def factory():
    engine = create_async_engine(URL, poolclass=NullPool)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@pytest.fixture(autouse=True)
def _khong_gui_thong_bao(monkeypatch):
    async def nothing(*args, **kwargs):
        return None

    for name in ("notify_user", "notify_users", "push_soon", "send_push"):
        monkeypatch.setattr(f"app.domains.notifications.service.{name}", nothing)


def _phone() -> str:
    return "09" + str(uuid.uuid4().int)[:8]


async def _run(factory, *jobs):
    """Mỗi việc một phiên DB riêng, cùng xuất phát."""

    async def one(job):
        async with factory() as db:
            try:
                return await job(db)
            except AppError as exc:
                return exc

    return await asyncio.gather(*(one(j) for j in jobs))


async def test_bam_ket_thuc_hai_lan_cung_luc_chi_cong_tien_mot_lan(factory):
    """QA-RACE-01: hai request kết thúc song song từng cùng thấy "đang chạy" và cùng cộng tiền."""
    async with factory() as db:
        rider = await create_rider(db, phone=_phone())
        driver, _ = await create_driver(db, phone=_phone())
        t0 = datetime.now(timezone.utc) - timedelta(minutes=30)
        trip = await create_trip(
            db, rider, driver, status=TripStatus.IN_PROGRESS, started_at=t0, qr_verified=True
        )

    async def finish(db):
        t = await db.get(Trip, trip.id)
        d = await db.get(User, driver.id)
        return await trips_service.complete_trip(db, t, d, lat=10.800, lng=106.660)

    results = await _run(factory, finish, finish, finish)

    async with factory() as db:
        n = await db.scalar(
            select(func.count(WalletTransaction.id)).where(
                WalletTransaction.driver_id == driver.id, WalletTransaction.amount > 0
            )
        )
        profile = await db.scalar(select(DriverProfile).where(DriverProfile.user_id == driver.id))
    assert n == 1, [type(r).__name__ for r in results]
    assert profile.total_trips == 1


async def test_khach_huy_dung_luc_tai_xe_nhan_thi_chi_mot_ben_thang(factory, fake_redis):
    """QA-RACE-02: không được có chuyến "đã huỷ" mà tài xế vẫn đang chạy tới."""
    for _ in range(5):
        async with factory() as db:
            rider = await create_rider(db, phone=_phone())
            driver, _p = await create_driver(db, phone=_phone())
            trip = await create_trip(db, rider, status=TripStatus.MATCHING)
        await fake_redis.sadd(TRIP_OFFER_KEY.format(trip_id=trip.id), str(driver.id))

        async def accept(db, tid=trip.id, did=driver.id):
            return await matching.accept_offer(db, fake_redis, await db.get(Trip, tid), did)

        async def cancel(db, tid=trip.id, rid=rider.id):
            t, u = await db.get(Trip, tid), await db.get(User, rid)
            return await trips_service.cancel_trip(db, t, u, "đổi ý")

        await _run(factory, accept, cancel)
        async with factory() as db:
            t = await db.get(Trip, trip.id)
            p = await db.scalar(select(DriverProfile).where(DriverProfile.user_id == driver.id))
        assert t.status is TripStatus.CANCELLED_BY_RIDER
        assert p.online_status is OnlineStatus.ONLINE, "Chuyến đã huỷ thì tài xế phải được rảnh"


async def test_mot_tai_xe_nhan_hai_chuyen_cung_luc_chi_duoc_mot(factory, fake_redis):
    """QA-RACE-03: hai lời mời tới gần như cùng lúc, bấm nhận cả hai."""
    async with factory() as db:
        driver, _ = await create_driver(db, phone=_phone())
        trips = [
            await create_trip(
                db, await create_rider(db, phone=_phone()), status=TripStatus.MATCHING
            )
            for _ in range(2)
        ]
    for t in trips:
        await fake_redis.sadd(TRIP_OFFER_KEY.format(trip_id=t.id), str(driver.id))

    def accept(tid):
        async def job(db):
            return await matching.accept_offer(db, fake_redis, await db.get(Trip, tid), driver.id)

        return job

    await _run(factory, *(accept(t.id) for t in trips))
    async with factory() as db:
        n = await db.scalar(select(func.count(Trip.id)).where(Trip.driver_id == driver.id))
    assert n == 1


async def test_cong_vi_song_song_khong_mat_khoan_nao(factory):
    """QA-RACE-04: "đọc số dư rồi ghi lại" không khoá thì 10 khoản cộng còn lại vài khoản."""
    async with factory() as db:
        driver, _ = await create_driver(db, phone=_phone())
        await payments_service.get_or_create_wallet(db, driver.id)
        await db.commit()

    async def credit(db):
        await payments_service.credit_driver_wallet(db, driver.id, Decimal("10000"))
        await db.commit()

    await _run(factory, *([credit] * 10))
    async with factory() as db:
        w = await db.get(DriverWallet, driver.id)
    assert w.pending_balance == Decimal("100000")


async def test_hai_worker_cung_nha_tien_cho_thi_moi_khoan_chi_nha_mot_lan(factory):
    """QA-RACE-05: job nhả ví chạy trùng (worker khởi động lại) không được nhân đôi tiền."""
    async with factory() as db:
        driver, _ = await create_driver(db, phone=_phone())
        await payments_service.credit_driver_wallet(db, driver.id, Decimal("50000"))
        await db.commit()
    later = datetime.now(timezone.utc) + timedelta(hours=25)

    async def release(db):
        n = await payments_service.release_pending_balances(db, now=later)
        await db.commit()
        return n

    await _run(factory, release, release, release)
    async with factory() as db:
        w = await db.get(DriverWallet, driver.id)
    assert (w.available_balance, w.pending_balance) == (Decimal("50000"), Decimal("0"))


async def test_hai_worker_cung_chi_hoan_ky_quy_thi_chi_mot_lan(factory):
    """QA-RACE-06: chi hoàn ký quỹ hai lần là GoAn mất tiền thật. SQLite bỏ qua khoá dòng nên chỉ đỏ ở đây."""
    async with factory() as db:
        driver, _ = await create_driver(db, phone=_phone(), escrow_balance=Decimal("1000000"))
        driver.status = UserStatus.SUSPENDED
        await db.commit()
        loaded = await users_repo.lock_driver_profile(db, driver.id)
        due = (await escrow_service.request_refund(db, loaded)).scheduled_payout_date

    async def pay(db):
        return await escrow_service.process_due_refunds(db, now=due)

    await _run(factory, pay, pay, pay)
    async with factory() as db:
        tickets = await db.scalar(
            select(func.count(SupportTicket.id)).where(SupportTicket.subject_id == driver.id)
        )
        p = await db.scalar(select(DriverProfile).where(DriverProfile.user_id == driver.id))
    assert p.escrow_balance == Decimal("0")
    assert tickets == 1
