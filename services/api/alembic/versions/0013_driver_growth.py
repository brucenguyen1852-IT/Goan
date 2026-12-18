"""Hợp đồng tài xế, thưởng chương trình, khuyến mãi & giới thiệu bạn

Revision ID: 0013
Revises: 0012
"""

import sqlalchemy as sa

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def _ts(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        nullable=nullable,
        server_default=None if nullable else sa.func.now(),
    )


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TYPE wallet_transaction_type ADD VALUE IF NOT EXISTS 'incentive'")

    op.add_column("trips", sa.Column("promo_code", sa.String(length=32), nullable=True))
    op.add_column(
        "trips", sa.Column("discount_amount", sa.Numeric(12, 0), nullable=False, server_default="0")
    )

    op.create_table(
        "driver_contract_signatures",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("driver_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("version", sa.String(length=20), nullable=False),
        sa.Column("content_sha256", sa.String(length=64), nullable=False),
        sa.Column("signer_name", sa.String(length=120), nullable=False),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column("user_agent", sa.String(length=255), nullable=True),
        sa.Column("signed_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("driver_id", "version", name="uq_contract_driver_version"),
    )
    op.create_index(
        "ix_driver_contract_signatures_driver_id", "driver_contract_signatures", ["driver_id"]
    )

    op.create_table(
        "promotions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False, server_default="public"),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("percent_off", sa.Integer(), nullable=True),
        sa.Column("amount_off", sa.Numeric(12, 0), nullable=True),
        sa.Column("max_discount", sa.Numeric(12, 0), nullable=True),
        sa.Column("min_fare", sa.Numeric(12, 0), nullable=False, server_default="0"),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("total_limit", sa.Integer(), nullable=True),
        sa.Column("per_user_limit", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("first_trip_only", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("owner_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        _ts("created_at"),
    )
    op.create_index("ix_promotions_code", "promotions", ["code"], unique=True)

    op.create_table(
        "promotion_redemptions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("promotion_id", sa.Uuid(), sa.ForeignKey("promotions.id"), nullable=False),
        sa.Column("rider_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("trip_id", sa.Uuid(), sa.ForeignKey("trips.id"), nullable=False, unique=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="reserved"),
        sa.Column("discount_amount", sa.Numeric(12, 0), nullable=False, server_default="0"),
        _ts("created_at"),
    )
    op.create_index(
        "ix_promotion_redemptions_promotion_id", "promotion_redemptions", ["promotion_id"]
    )
    op.create_index("ix_promotion_redemptions_rider_id", "promotion_redemptions", ["rider_id"])

    op.create_table(
        "referral_rewards",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("referrer_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("referred_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("trip_id", sa.Uuid(), sa.ForeignKey("trips.id"), nullable=False),
        sa.Column("reward_promotion_id", sa.Uuid(), sa.ForeignKey("promotions.id"), nullable=False),
        _ts("created_at"),
        sa.UniqueConstraint("referred_user_id", name="uq_referral_reward_referred"),
    )
    op.create_index(
        "ix_referral_rewards_referrer_user_id", "referral_rewards", ["referrer_user_id"]
    )

    op.create_table(
        "incentive_awards",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("driver_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("program_code", sa.String(length=32), nullable=False),
        sa.Column("period_key", sa.String(length=16), nullable=False),
        sa.Column("amount", sa.Numeric(12, 0), nullable=False),
        sa.Column("trip_id", sa.Uuid(), sa.ForeignKey("trips.id"), nullable=True),
        sa.Column(
            "wallet_transaction_id",
            sa.Uuid(),
            sa.ForeignKey("wallet_transactions.id"),
            nullable=True,
        ),
        _ts("created_at"),
        sa.UniqueConstraint(
            "driver_id", "program_code", "period_key", name="uq_incentive_award_period"
        ),
    )
    op.create_index("ix_incentive_awards_driver_id", "incentive_awards", ["driver_id"])


def downgrade() -> None:
    op.drop_index("ix_incentive_awards_driver_id", table_name="incentive_awards")
    op.drop_table("incentive_awards")
    op.drop_index("ix_referral_rewards_referrer_user_id", table_name="referral_rewards")
    op.drop_table("referral_rewards")
    op.drop_index("ix_promotion_redemptions_rider_id", table_name="promotion_redemptions")
    op.drop_index("ix_promotion_redemptions_promotion_id", table_name="promotion_redemptions")
    op.drop_table("promotion_redemptions")
    op.drop_index("ix_promotions_code", table_name="promotions")
    op.drop_table("promotions")
    op.drop_index(
        "ix_driver_contract_signatures_driver_id", table_name="driver_contract_signatures"
    )
    op.drop_table("driver_contract_signatures")
    op.drop_column("trips", "discount_amount")
    op.drop_column("trips", "promo_code")
    # Postgres không xoá được một giá trị enum; 'incentive' để lại vô hại.
