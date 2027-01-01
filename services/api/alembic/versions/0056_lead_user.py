"""Yêu cầu gửi từ app nhớ tài khoản đã gửi, để xoá tài khoản thì gỡ được

Revision ID: 0056
Revises: 0054
"""

import sqlalchemy as sa

from alembic import op

revision = "0056"
down_revision = "0054"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("company_leads") as table:
        table.add_column(sa.Column("user_id", sa.Uuid(), nullable=True))
        table.create_foreign_key("fk_company_leads_user_id_users", "users", ["user_id"], ["id"])


def downgrade() -> None:
    with op.batch_alter_table("company_leads") as table:
        table.drop_constraint("fk_company_leads_user_id_users", type_="foreignkey")
        table.drop_column("user_id")
