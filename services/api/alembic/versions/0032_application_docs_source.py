"""Hồ sơ tài xế ghi nguồn ảnh giấy tờ: chụp bản gốc hay lấy từ VNeID

Revision ID: 0032
Revises: 0031
"""

import sqlalchemy as sa

from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "driver_applications",
        sa.Column("docs_source", sa.String(10), server_default="photo", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("driver_applications", "docs_source")
