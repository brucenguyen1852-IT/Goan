"""Nâng DB SQLite chạy thử lên schema mới mà không mất dữ liệu (thêm bảng + cột còn thiếu).

Production dùng Alembic (`alembic upgrade head`); script này chỉ cho máy dev dùng init_db.
Chạy: python -m scripts.upgrade_dev_db
"""

import asyncio

from sqlalchemy import inspect, text

from app.database import engine
from app.models_registry import Base

NEW_COLUMNS = {
    "driver_profiles": {"pickup_radius_km": "INTEGER"},
    "bank_transfers": {"order_id": "CHAR(32)"},
    "trips": {
        "promo_code": "VARCHAR(32)",
        "discount_amount": "NUMERIC(12, 0) NOT NULL DEFAULT 0",
    },
}


async def main() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)  # chỉ tạo bảng còn thiếu
        existing = await conn.run_sync(
            lambda sync: {t: {c["name"] for c in inspect(sync).get_columns(t)} for t in NEW_COLUMNS}
        )
        added = []
        for table, cols in NEW_COLUMNS.items():
            for name, ddl in cols.items():
                if name not in existing[table]:
                    await conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))
                    added.append(f"{table}.{name}")
    print("Nâng cấp DB xong" + (f": thêm {', '.join(added)}" if added else " (đã mới nhất)"))


if __name__ == "__main__":
    asyncio.run(main())
