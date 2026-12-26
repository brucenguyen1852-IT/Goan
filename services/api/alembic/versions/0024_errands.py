"""Đưa xe đi việc, và chốt phần tài xế vào từng chuyến

Revision ID: 0024
Revises: 0023
"""

import sqlalchemy as sa

from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None

COLUMNS = (
    sa.Column("service", sa.String(16), nullable=False, server_default="ride"),
    sa.Column("errand_type", sa.String(16), nullable=True),
    sa.Column("errand_note", sa.String(300), nullable=True),
    sa.Column("errand_tariff", sa.JSON(), nullable=True),
    sa.Column("stop_lat", sa.Float(), nullable=True),
    sa.Column("stop_lng", sa.Float(), nullable=True),
    sa.Column("stop_address", sa.String(255), nullable=True),
    sa.Column("errand_arrived_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("errand_left_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("errand_wait_minutes", sa.Integer(), nullable=False, server_default="0"),
    sa.Column("errand_wait_fee", sa.Numeric(12, 0), nullable=False, server_default="0"),
    sa.Column("driver_share_rate", sa.Numeric(5, 4), nullable=True),
)


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for value in ("errand_arrived", "errand_done"):
            op.execute(f"ALTER TYPE trip_event_type ADD VALUE IF NOT EXISTS '{value}'")
    for column in COLUMNS:
        op.add_column("trips", column.copy())
    # Chuyến đã đặt trước ngày đổi mức chia vẫn theo 58% của hợp đồng cũ.
    op.execute("UPDATE trips SET driver_share_rate = 0.5800")


def downgrade() -> None:
    # Giá trị enum của Postgres không gỡ được; để lại không ảnh hưởng gì.
    for column in reversed(COLUMNS):
        op.drop_column("trips", column.name)
