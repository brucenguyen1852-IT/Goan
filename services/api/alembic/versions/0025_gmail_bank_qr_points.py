"""Đăng nhập bằng Gmail, tài khoản ngân hàng của tài xế, mã QR tài xế đưa quán và gara

Revision ID: 0025
Revises: 0024
"""

import sqlalchemy as sa

from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TYPE partner_type ADD VALUE IF NOT EXISTS 'garage'")
    op.add_column("users", sa.Column("login_email", sa.String(255), nullable=True))
    # Mọi tài khoản đang có đều tạo bằng OTP nên số điện thoại đã được chứng minh.
    op.add_column(
        "users",
        sa.Column("phone_verified", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_index("uq_users_login_email_role", "users", ["login_email", "role"], unique=True)
    op.add_column("driver_profiles", sa.Column("bank_bin", sa.String(6), nullable=True))
    op.add_column("driver_profiles", sa.Column("bank_account_no", sa.String(20), nullable=True))
    op.add_column("driver_profiles", sa.Column("bank_account_name", sa.String(80), nullable=True))
    op.add_column("partners", sa.Column("created_by_driver_id", sa.Uuid(), nullable=True))
    op.add_column(
        "partners", sa.Column("scan_count", sa.Integer(), nullable=False, server_default="0")
    )
    op.create_foreign_key(
        "fk_partners_created_by_driver_id_users",
        "partners",
        "users",
        ["created_by_driver_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_partners_created_by_driver_id", "partners", ["created_by_driver_id"])


def downgrade() -> None:
    # Giá trị enum của Postgres không gỡ được; để lại không ảnh hưởng gì.
    op.drop_index("ix_partners_created_by_driver_id", table_name="partners")
    op.drop_constraint("fk_partners_created_by_driver_id_users", "partners", type_="foreignkey")
    op.drop_column("partners", "scan_count")
    op.drop_column("partners", "created_by_driver_id")
    op.drop_column("driver_profiles", "bank_account_name")
    op.drop_column("driver_profiles", "bank_account_no")
    op.drop_column("driver_profiles", "bank_bin")
    op.drop_index("uq_users_login_email_role", table_name="users")
    op.drop_column("users", "phone_verified")
    op.drop_column("users", "login_email")
