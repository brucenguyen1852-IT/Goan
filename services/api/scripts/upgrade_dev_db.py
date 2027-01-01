import asyncio

from sqlalchemy import inspect, text

from app.database import engine
from app.models_registry import Base

NEW_COLUMNS = {
    "push_tokens": {"card": "VARCHAR(10)", "login": "VARCHAR(64)"},
    "marketing_campaigns": {
        "photo": "VARCHAR(40)",
        "screen": "VARCHAR(16)",
        "inbox_only": "BOOLEAN NOT NULL DEFAULT 0",
        "inbox_at": "DATETIME",
        "inbox_past": "INTEGER NOT NULL DEFAULT 0",
        "opened_past": "INTEGER NOT NULL DEFAULT 0",
        "riders_past": "INTEGER NOT NULL DEFAULT 0",
    },
    "saved_places": {"icon": "VARCHAR(20)"},
    "driver_applications": {
        "office_portrait": "VARCHAR(255)",
        "office_portrait_at": "DATETIME",
        "office_portrait_confirmed_at": "DATETIME",
        "office_portrait_confirmed_by": "CHAR(32)",
        "vneid_verified_at": "DATETIME",
        "vneid_verified_by": "CHAR(32)",
        "license_expires_on": "DATE",
        "docs_source": "VARCHAR(10) DEFAULT 'photo' NOT NULL",
        "gender": "VARCHAR(3)",
        "national_id_issued_on": "DATE",
        "license_issued_on": "DATE",
        "scan": "JSON",
    },
    "driver_profiles": {
        "pickup_radius_km": "INTEGER",
        "bank_bin": "VARCHAR(6)",
        "bank_account_no": "VARCHAR(20)",
        "bank_account_name": "VARCHAR(80)",
        "selfie_requested_at": "DATETIME",
        "selfie_attempts": "INTEGER NOT NULL DEFAULT 0",
    },
    "users": {
        "inspection_due": "DATE",
        "inspection_reminded": "SMALLINT",
        "login_email": "VARCHAR(255)",
        "phone_verified": "BOOLEAN NOT NULL DEFAULT 1",
    },
    "partners": {
        "created_by_driver_id": "CHAR(32)",
        "scan_count": "INTEGER NOT NULL DEFAULT 0",
        "portal_key_hash": "VARCHAR(64)",
    },
    "promotions": {"budget": "NUMERIC(12, 0)"},
    "company_leads": {"user_id": "CHAR(32)"},
    "bank_transfers": {
        "order_id": "CHAR(32)",
        "handled_at": "DATETIME",
        "handled_note": "VARCHAR(300)",
        "handled_by": "CHAR(32)",
    },
    "trips": {
        "after_trip_id": "CHAR(32)",
        "promo_code": "VARCHAR(32)",
        "discount_amount": "NUMERIC(12, 0) NOT NULL DEFAULT 0",
        "pay_with": "VARCHAR(16) NOT NULL DEFAULT 'cash'",
        "service": "VARCHAR(16) NOT NULL DEFAULT 'ride'",
        "errand_type": "VARCHAR(16)",
        "errand_note": "VARCHAR(300)",
        "errand_tariff": "JSON",
        "stop_lat": "FLOAT",
        "stop_lng": "FLOAT",
        "stop_address": "VARCHAR(255)",
        "errand_arrived_at": "DATETIME",
        "errand_left_at": "DATETIME",
        "errand_wait_minutes": "INTEGER NOT NULL DEFAULT 0",
        "errand_wait_fee": "NUMERIC(12, 0) NOT NULL DEFAULT 0",
        "driver_share_rate": "NUMERIC(5, 4)",
        "settlement": "JSON",
        "errand_overnight": "BOOLEAN NOT NULL DEFAULT 0",
        "key_spot": "VARCHAR(200)",
        "prepaid_at": "DATETIME",
        "hourly_tariff": "JSON",
        "hire_notice": "SMALLINT NOT NULL DEFAULT 0",
    },
}


async def main() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        existing = await conn.run_sync(
            lambda sync: {t: {c["name"] for c in inspect(sync).get_columns(t)} for t in NEW_COLUMNS}
        )
        added = []
        for table, cols in NEW_COLUMNS.items():
            for name, ddl in cols.items():
                if name not in existing[table]:
                    await conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))
                    added.append(f"{table}.{name}")
        await conn.execute(text("DROP INDEX IF EXISTS ix_users_phone"))
        await conn.execute(
            text("CREATE UNIQUE INDEX IF NOT EXISTS uq_users_phone_role ON users (phone, role)")
        )
    print("Nâng cấp DB xong" + (f": thêm {', '.join(added)}" if added else " (đã mới nhất)"))


if __name__ == "__main__":
    asyncio.run(main())
