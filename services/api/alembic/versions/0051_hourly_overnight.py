"""Thuê tài xế theo giờ và sạc xe qua đêm

Revision ID: 0051
Revises: 0050
"""

import sqlalchemy as sa

from alembic import op

revision = "0051"
down_revision = "0050"
branch_labels = None
depends_on = None

COLUMNS = (
    sa.Column("errand_overnight", sa.Boolean(), nullable=False, server_default=sa.false()),
    sa.Column("key_spot", sa.String(200), nullable=True),
    sa.Column("prepaid_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("hourly_tariff", sa.JSON(), nullable=True),
    sa.Column("hire_notice", sa.SmallInteger(), nullable=False, server_default="0"),
)


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TYPE trip_event_type ADD VALUE IF NOT EXISTS 'prepaid'")
    for column in COLUMNS:
        op.add_column("trips", column.copy())


def downgrade() -> None:
    for column in reversed(COLUMNS):
        op.drop_column("trips", column.name)
