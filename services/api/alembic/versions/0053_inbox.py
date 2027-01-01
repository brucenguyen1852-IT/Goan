"""Hộp thông báo trong app khách, do Marketing gửi

Revision ID: 0053
Revises: 0051
"""

import sqlalchemy as sa

from alembic import op

revision = "0053"
down_revision = "0051"
branch_labels = None
depends_on = None

COUNTS = ("inbox_past", "opened_past", "riders_past")


def upgrade() -> None:
    op.add_column("marketing_campaigns", sa.Column("photo", sa.String(40), nullable=True))
    op.add_column("marketing_campaigns", sa.Column("screen", sa.String(16), nullable=True))
    op.add_column(
        "marketing_campaigns",
        sa.Column("inbox_only", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "marketing_campaigns", sa.Column("inbox_at", sa.DateTime(timezone=True), nullable=True)
    )
    for name in COUNTS:
        op.add_column(
            "marketing_campaigns",
            sa.Column(name, sa.Integer(), server_default="0", nullable=False),
        )
    op.create_table(
        "marketing_inbox",
        sa.Column("campaign_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["campaign_id"], ["marketing_campaigns.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("campaign_id", "user_id"),
    )
    op.create_index("ix_marketing_inbox_user", "marketing_inbox", ["user_id", "created_at"])
    op.create_table(
        "notice_reads",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("notice_id", sa.Uuid(), nullable=False),
        sa.Column("seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["notice_id"], ["company_notices.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("user_id", "notice_id"),
    )


def downgrade() -> None:
    op.drop_table("notice_reads")
    op.drop_table("marketing_inbox")
    for name in (*COUNTS, "inbox_at", "inbox_only", "screen", "photo"):
        op.drop_column("marketing_campaigns", name)
