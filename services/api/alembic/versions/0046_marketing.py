"""Marketing: đo theo kênh, lịch đăng bài, xin đồng ý nhận ưu đãi, chiến dịch gửi khách

Revision ID: 0046
Revises: 0045
"""

import sqlalchemy as sa

from alembic import op

revision = "0046"
down_revision = "0045"
branch_labels = None
depends_on = None


def _stamps() -> list[sa.Column]:
    return [
        sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)
        for name in ("created_at", "updated_at")
    ]


def _when(name: str, nullable: bool = True) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _staff(name: str) -> sa.Column:
    return sa.Column(name, sa.Uuid(), sa.ForeignKey("staff_users.id"), nullable=True)


def upgrade() -> None:
    op.add_column("company_entries", sa.Column("channel", sa.String(16), nullable=True))
    op.add_column("users", sa.Column("heard_from", sa.String(16), nullable=True))
    for name in ("offers_push", "offers_email"):
        op.add_column(
            "users", sa.Column(name, sa.Boolean(), server_default=sa.false(), nullable=False)
        )
    op.create_table(
        "marketing_hits",
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("code", sa.String(12), primary_key=True),
        sa.Column("visits", sa.Integer(), nullable=False),
        sa.Column("downloads", sa.Integer(), nullable=False),
    )
    op.create_table(
        "marketing_channels",
        sa.Column("key", sa.String(16), primary_key=True),
        sa.Column("url", sa.String(300), nullable=True),
        sa.Column("review_url", sa.String(300), nullable=True),
        sa.Column("page_id", sa.String(40), nullable=True),
        sa.Column("page_name", sa.String(160), nullable=True),
        sa.Column("token_encrypted", sa.Text(), nullable=True),
        sa.Column("error", sa.String(300), nullable=True),
        *_stamps(),
    )
    op.create_table(
        "marketing_posts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("channel", sa.String(16), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("note", sa.String(600), nullable=True),
        sa.Column("photo", sa.String(40), nullable=True),
        sa.Column("link_id", sa.Uuid(), sa.ForeignKey("marketing_links.id"), nullable=False),
        _when("publish_at"),
        sa.Column("state", sa.String(16), nullable=False),
        _when("posted_at"),
        sa.Column("external_id", sa.String(80), nullable=True),
        sa.Column("external_url", sa.String(500), nullable=True),
        sa.Column("views", sa.Integer(), nullable=True),
        sa.Column("likes", sa.Integer(), nullable=True),
        sa.Column("error", sa.String(300), nullable=True),
        _staff("created_by"),
        *_stamps(),
    )
    op.create_index("ix_marketing_posts_due", "marketing_posts", ["state", "publish_at"])
    op.create_index("ix_marketing_posts_created_by", "marketing_posts", ["created_by"])
    op.create_table(
        "marketing_campaigns",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("audience", sa.String(16), nullable=False),
        sa.Column("auto", sa.Boolean(), nullable=False),
        sa.Column("title", sa.String(60), nullable=False),
        sa.Column("body", sa.String(300), nullable=False),
        sa.Column("promo_code", sa.String(32), nullable=True),
        _when("send_at"),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("review_note", sa.String(300), nullable=True),
        _staff("created_by"),
        _staff("approved_by"),
        _when("approved_at"),
        *_stamps(),
    )
    for name in ("state", "created_by", "approved_by"):
        op.create_index(f"ix_marketing_campaigns_{name}", "marketing_campaigns", [name])
    op.create_index(
        "uq_marketing_campaigns_auto",
        "marketing_campaigns",
        ["audience"],
        unique=True,
        postgresql_where=sa.text("auto AND state = 'approved'"),
        sqlite_where=sa.text("auto AND state = 'approved'"),
    )
    op.create_table(
        "marketing_sends",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "campaign_id", sa.Uuid(), sa.ForeignKey("marketing_campaigns.id"), nullable=False
        ),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("via", sa.String(8), nullable=True),
        _when("sent_at", nullable=False),
        _when("opened_at"),
        sa.UniqueConstraint("campaign_id", "user_id", name="uq_marketing_send_once"),
    )
    op.create_index("ix_marketing_sends_user", "marketing_sends", ["user_id", "sent_at"])
    op.create_table(
        "marketing_consents",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("via", sa.String(8), nullable=False),
        sa.Column("granted", sa.Boolean(), nullable=False),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("wording", sa.String(500), nullable=False),
        _when("created_at", nullable=False),
    )
    op.create_index("ix_marketing_consents_user_id", "marketing_consents", ["user_id"])


def downgrade() -> None:
    for table in (
        "marketing_consents",
        "marketing_sends",
        "marketing_campaigns",
        "marketing_posts",
        "marketing_channels",
        "marketing_hits",
    ):
        op.drop_table(table)
    for name in ("offers_email", "offers_push", "heard_from"):
        op.drop_column("users", name)
    op.drop_column("company_entries", "channel")
