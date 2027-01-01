"""Gói tiệc: voucher có ngân sách, đơn do nhân viên tạo không gắn tài khoản khách

Revision ID: 0052
Revises: 0051
"""

import sqlalchemy as sa

from alembic import op

revision = "0052"
down_revision = "0051"
branch_labels = None
depends_on = None


def _text(name: str, size: int) -> sa.Column:
    return sa.Column(name, sa.String(size), nullable=True)


def _staff(name: str) -> sa.Column:
    return sa.Column(name, sa.Uuid(), sa.ForeignKey("staff_users.id"), nullable=True)


def upgrade() -> None:
    op.add_column("promotions", sa.Column("budget", sa.Numeric(12, 0), nullable=True))
    with op.batch_alter_table("rider_orders") as table:
        table.alter_column("user_id", existing_type=sa.Uuid(), nullable=True)
    op.create_table(
        "parties",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "order_id", sa.Uuid(), sa.ForeignKey("rider_orders.id"), nullable=False, unique=True
        ),
        sa.Column("token", sa.String(32), nullable=False, unique=True),
        sa.Column("event_name", sa.String(80), nullable=False),
        sa.Column("event_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("guests", sa.Integer(), nullable=True),
        sa.Column("cap", sa.Numeric(12, 0), nullable=False),
        _text("company_name", 300),
        _text("tax_code", 14),
        _text("address", 300),
        _text("contact", 120),
        _text("phone", 20),
        _text("email", 160),
        _staff("created_by"),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        _staff("voided_by"),
        *(
            sa.Column(
                name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
            )
            for name in ("created_at", "updated_at")
        ),
    )


def downgrade() -> None:
    op.drop_table("parties")
    op.execute("UPDATE promotions SET is_active = false WHERE budget IS NOT NULL")
    op.drop_column("promotions", "budget")
    op.execute(
        "UPDATE bank_transfers SET order_id = NULL "
        "WHERE order_id IN (SELECT id FROM rider_orders WHERE user_id IS NULL)"
    )
    op.execute("DELETE FROM rider_orders WHERE user_id IS NULL")
    with op.batch_alter_table("rider_orders") as table:
        table.alter_column("user_id", existing_type=sa.Uuid(), nullable=False)
