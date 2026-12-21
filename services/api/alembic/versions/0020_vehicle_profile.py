"""Xe của khách và người liên hệ khẩn cấp lưu ở máy chủ; chuyến chụp lại thông tin xe

Revision ID: 0020
Revises: 0019
"""

import sqlalchemy as sa

from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None

USER_COLS = [
    ("vehicle_model", 60),
    ("vehicle_plate", 20),
    ("vehicle_gearbox", 10),
    ("emergency_name", 80),
    ("emergency_phone", 20),
]
TRIP_COLS = [("vehicle_model", 60), ("vehicle_plate", 20), ("vehicle_gearbox", 10)]


def upgrade() -> None:
    for name, size in USER_COLS:
        op.add_column("users", sa.Column(name, sa.String(length=size), nullable=True))
    for name, size in TRIP_COLS:
        op.add_column("trips", sa.Column(name, sa.String(length=size), nullable=True))


def downgrade() -> None:
    for name, _ in TRIP_COLS:
        op.drop_column("trips", name)
    for name, _ in USER_COLS:
        op.drop_column("users", name)
