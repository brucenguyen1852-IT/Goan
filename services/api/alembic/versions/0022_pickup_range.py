"""Phạm vi nhận chuyến do tài xế tự chọn

Revision ID: 0022
Revises: 0021

NULL = chưa chọn, dùng mức mặc định của hệ thống.
"""

import sqlalchemy as sa

from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("driver_profiles", sa.Column("pickup_radius_km", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("driver_profiles") as b:
        b.drop_column("pickup_radius_km")
