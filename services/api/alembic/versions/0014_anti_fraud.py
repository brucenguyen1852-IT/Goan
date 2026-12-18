"""Chống gian lận: thêm loại vi phạm (fake GPS, thông đồng, huỷ hàng loạt, lạm dụng mã)

Revision ID: 0014
Revises: 0013
"""

from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None

NEW_FRAUD_TYPES = ("gps_spoofing", "collusion", "cancel_abuse", "promo_abuse")


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for value in NEW_FRAUD_TYPES:
            op.execute(f"ALTER TYPE fraud_type ADD VALUE IF NOT EXISTS '{value}'")


def downgrade() -> None:
    # Postgres không xoá được giá trị của một enum; để nguyên.
    pass
