"""Cách khách chọn trả tiền cho tài xế

Revision ID: 0038
Revises: 0037
"""

import sqlalchemy as sa

from alembic import op

revision = "0038"
down_revision = "0037"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "trips", sa.Column("pay_with", sa.String(16), nullable=False, server_default="cash")
    )


def downgrade() -> None:
    op.drop_column("trips", "pay_with")
