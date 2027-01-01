"""Máy nào vẽ được thẻ chuyến trên màn hình khoá

Revision ID: 0054
Revises: 0053
"""

import sqlalchemy as sa

from alembic import op

revision = "0054"
down_revision = "0053"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("push_tokens", sa.Column("card", sa.String(10), nullable=True))
    op.add_column("push_tokens", sa.Column("login", sa.String(64), nullable=True))
    op.create_index("ix_push_tokens_login", "push_tokens", ["login"])


def downgrade() -> None:
    op.drop_index("ix_push_tokens_login", table_name="push_tokens")
    op.drop_column("push_tokens", "login")
    op.drop_column("push_tokens", "card")
