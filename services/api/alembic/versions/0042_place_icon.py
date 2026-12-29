"""Icon khách tự chọn cho địa chỉ đã lưu

Revision ID: 0042
Revises: 0041
"""

import sqlalchemy as sa

from alembic import op

revision = "0042"
down_revision = "0041"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("saved_places", sa.Column("icon", sa.String(length=20), nullable=True))


def downgrade() -> None:
    op.drop_column("saved_places", "icon")
