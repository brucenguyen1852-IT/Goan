"""Một số điện thoại dùng được cho cả app khách và app tài xế

Hạ cấp chỉ chạy được khi chưa có số nào đứng tên hai tài khoản.

Revision ID: 0033
Revises: 0032
"""

from alembic import op

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("uq_users_phone_role", "users", ["phone", "role"], unique=True)
    op.drop_index("ix_users_phone", table_name="users")


def downgrade() -> None:
    op.create_index("ix_users_phone", "users", ["phone"], unique=True)
    op.drop_index("uq_users_phone_role", table_name="users")
