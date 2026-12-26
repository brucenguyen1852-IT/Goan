"""Mốc gọi selfie và số lần chụp chưa khớp của tài xế

Revision ID: 0027
Revises: 0026
"""

import sqlalchemy as sa

from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "driver_profiles",
        sa.Column("selfie_requested_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "driver_profiles",
        sa.Column("selfie_attempts", sa.Integer(), server_default="0", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("driver_profiles", "selfie_attempts")
    op.drop_column("driver_profiles", "selfie_requested_at")
