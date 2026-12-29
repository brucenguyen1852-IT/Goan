"""Chuyến nối tiếp và nhắc hạn đăng kiểm

Revision ID: 0043
Revises: 0042
"""

import sqlalchemy as sa

from alembic import op

revision = "0043"
down_revision = "0042"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("trips", sa.Column("after_trip_id", sa.Uuid(), nullable=True))
    op.add_column("users", sa.Column("inspection_due", sa.Date(), nullable=True))
    op.add_column("users", sa.Column("inspection_reminded", sa.SmallInteger(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "inspection_reminded")
    op.drop_column("users", "inspection_due")
    op.drop_column("trips", "after_trip_id")
