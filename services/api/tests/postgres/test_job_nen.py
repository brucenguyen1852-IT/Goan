"""Job nền chạy nhiều lần trong cùng một tiến trình worker, trên Postgres thật."""

import os

import pytest
from redis.asyncio import ConnectionPool
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app import redis_client
from app.config import settings
from app.workers import tasks

URL = os.environ.get("TEST_POSTGRES_URL", "")
pytestmark = pytest.mark.skipif(not URL, reason="Cần TEST_POSTGRES_URL")


def test_job_chay_lien_tiep_khong_dung_lai_ket_noi_cu(monkeypatch):
    """Mỗi job có vòng lặp riêng. Kết nối còn lại từ lần trước gắn với vòng lặp đã đóng: trên
    production cứ hai lần chạy thì một lần hỏng, trong đó có job nhả tiền vào ví tài xế.
    SQLite không lộ lỗi này."""
    engine = create_async_engine(URL, pool_pre_ping=True)
    # Pool Redis chung có thể còn kết nối từ bài thử trước, gắn với vòng lặp của bài đó.
    monkeypatch.setattr(redis_client, "_pool", ConnectionPool.from_url(settings.REDIS_URL))
    monkeypatch.setattr(tasks, "engine", engine, raising=False)
    monkeypatch.setattr(tasks, "SessionFactory", async_sessionmaker(engine, class_=AsyncSession))

    async def job(db):
        return await db.scalar(text("select 1"))

    assert [tasks._run(job) for _ in range(4)] == [1, 1, 1, 1]
