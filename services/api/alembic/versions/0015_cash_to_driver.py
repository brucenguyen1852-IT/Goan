"""Khách trả thẳng tài xế: phương thức thanh toán + loại giao dịch ví cho công nợ

Revision ID: 0015
Revises: 0014
"""

from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TYPE payment_method ADD VALUE IF NOT EXISTS 'cash_to_driver'")
        op.execute("ALTER TYPE wallet_transaction_type ADD VALUE IF NOT EXISTS 'cash_collected'")
        op.execute("ALTER TYPE wallet_transaction_type ADD VALUE IF NOT EXISTS 'debt_settlement'")


def downgrade() -> None:
    pass  # Postgres không xoá được giá trị của enum
