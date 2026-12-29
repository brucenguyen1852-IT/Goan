"""Thông tin quét từ CCCD và bằng lái trong hồ sơ tài xế

Revision ID: 0044
Revises: 0043
"""

import sqlalchemy as sa

from alembic import op

revision = "0044"
down_revision = "0043"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("driver_applications", sa.Column("gender", sa.String(3), nullable=True))
    op.add_column(
        "driver_applications", sa.Column("national_id_issued_on", sa.Date(), nullable=True)
    )
    op.add_column("driver_applications", sa.Column("license_issued_on", sa.Date(), nullable=True))
    op.add_column("driver_applications", sa.Column("scan", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("driver_applications", "scan")
    op.drop_column("driver_applications", "license_issued_on")
    op.drop_column("driver_applications", "national_id_issued_on")
    op.drop_column("driver_applications", "gender")
