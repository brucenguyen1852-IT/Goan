"""Bỏ hai chỉ mục vị trí không ai dùng, thêm chỉ mục cho danh sách chuyến ở Console

Revision ID: 0050
Revises: 0049
"""

from alembic import op

revision = "0050"
down_revision = "0049"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_driver_profiles_geo")
    op.drop_index("ix_driver_profiles_location", table_name="driver_profiles")
    op.create_index("ix_trips_created_at", "trips", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_trips_created_at", table_name="trips")
    op.create_index(
        "ix_driver_profiles_location", "driver_profiles", ["current_lat", "current_lng"]
    )
    op.execute(
        "CREATE INDEX ix_driver_profiles_geo ON driver_profiles "
        "USING GIST (geography(ST_MakePoint(current_lng, current_lat))) "
        "WHERE current_lat IS NOT NULL AND current_lng IS NOT NULL"
    )
