"""Khoản chuyển khoản không tự khớp: ghi ai xử lý, lúc nào, xử lý ra sao

Revision ID: 0029
Revises: 0028
"""

import sqlalchemy as sa

from alembic import op

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "bank_transfers", sa.Column("handled_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("bank_transfers", sa.Column("handled_note", sa.String(300), nullable=True))
    op.add_column("bank_transfers", sa.Column("handled_by", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_bank_transfers_handled_by", "bank_transfers", "staff_users", ["handled_by"], ["id"]
    )


def downgrade() -> None:
    op.drop_constraint("fk_bank_transfers_handled_by", "bank_transfers", type_="foreignkey")
    op.drop_column("bank_transfers", "handled_by")
    op.drop_column("bank_transfers", "handled_note")
    op.drop_column("bank_transfers", "handled_at")
