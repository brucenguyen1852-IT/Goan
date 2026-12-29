"""Bỏ địa chỉ phòng gọi video ngoài: gọi video đi thẳng trong app

Revision ID: 0045
Revises: 0044
"""

import sqlalchemy as sa

from alembic import op

revision = "0045"
down_revision = "0044"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_column("driver_applications", "video_room_url")


def downgrade() -> None:
    op.add_column("driver_applications", sa.Column("video_room_url", sa.String(255), nullable=True))
