"""Nút của banner trang chủ: bật tắt, chữ trên nút, link

Revision ID: 0058
Revises: 0057
"""

import sqlalchemy as sa

from alembic import op

revision = "0058"
down_revision = "0057"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "marketing_banners",
        sa.Column("show_button", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.add_column("marketing_banners", sa.Column("button", sa.String(24), nullable=True))
    op.add_column("marketing_banners", sa.Column("link", sa.String(500), nullable=True))


def downgrade() -> None:
    op.drop_column("marketing_banners", "link")
    op.drop_column("marketing_banners", "button")
    op.drop_column("marketing_banners", "show_button")
