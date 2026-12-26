"""Đơn mua thẻ quà tặng, gói hội viên và ví điện tử liên kết

Revision ID: 0023
Revises: 0022
"""

import sqlalchemy as sa

from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "rider_orders",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("amount", sa.Numeric(12, 0), nullable=False),
        sa.Column("code", sa.String(12), nullable=False, unique=True),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("promotion_id", sa.Uuid(), sa.ForeignKey("promotions.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_rider_orders_user_created", "rider_orders", ["user_id", "created_at"])
    op.create_table(
        "wallet_links",
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("provider", sa.String(16), nullable=False),
        sa.Column("app_trans_id", sa.String(40), nullable=False, unique=True),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("binding_id", sa.String(128), nullable=True),
        sa.Column("pay_token_encrypted", sa.Text(), nullable=True),
        sa.Column("masked_phone", sa.String(20), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.add_column("bank_transfers", sa.Column("order_id", sa.Uuid(), nullable=True))
    if op.get_bind().dialect.name != "sqlite":  # SQLite không thêm được khoá ngoại vào bảng đã có
        op.create_foreign_key(
            "bank_transfers_order_id_fkey", "bank_transfers", "rider_orders", ["order_id"], ["id"]
        )


def downgrade() -> None:
    if op.get_bind().dialect.name != "sqlite":
        op.drop_constraint("bank_transfers_order_id_fkey", "bank_transfers", type_="foreignkey")
    op.drop_column("bank_transfers", "order_id")
    op.drop_table("wallet_links")
    op.drop_index("ix_rider_orders_user_created", table_name="rider_orders")
    op.drop_table("rider_orders")
