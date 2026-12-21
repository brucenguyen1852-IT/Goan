"""Hẹn giờ, địa chỉ quen, chế độ về nhà của tài xế, nộp công nợ qua chuyển khoản

Revision ID: 0017
Revises: 0016
"""

import sqlalchemy as sa

from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("trips", sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_trips_scheduled", "trips", ["status", "scheduled_at"])

    for name, col in (
        ("home_lat", sa.Float()),
        ("home_lng", sa.Float()),
        ("home_address", sa.String(length=255)),
        ("home_mode_radius_km", sa.Integer()),
        ("home_mode_day", sa.String(length=10)),
    ):
        op.add_column("driver_profiles", sa.Column(name, col, nullable=True))
    op.add_column(
        "driver_profiles",
        sa.Column("home_mode_uses", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("driver_profiles", sa.Column("debt_code", sa.String(length=12), nullable=True))
    op.create_unique_constraint("uq_driver_profiles_debt_code", "driver_profiles", ["debt_code"])

    op.create_table(
        "saved_places",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("label", sa.String(length=60), nullable=False),
        sa.Column("address", sa.String(length=255), nullable=False),
        sa.Column("lat", sa.Float(), nullable=False),
        sa.Column("lng", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_saved_places_user", "saved_places", ["user_id"])

    op.create_table(
        "bank_transfers",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("provider_ref", sa.String(length=80), nullable=False, unique=True),
        sa.Column("amount", sa.Numeric(12, 0), nullable=False),
        sa.Column("content", sa.String(length=500), nullable=False),
        sa.Column("driver_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("matched", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )


def downgrade() -> None:
    op.drop_table("bank_transfers")
    op.drop_index("ix_saved_places_user", table_name="saved_places")
    op.drop_table("saved_places")
    op.drop_constraint("uq_driver_profiles_debt_code", "driver_profiles", type_="unique")
    for name in (
        "debt_code",
        "home_mode_uses",
        "home_mode_day",
        "home_mode_radius_km",
        "home_address",
        "home_lng",
        "home_lat",
    ):
        op.drop_column("driver_profiles", name)
    op.drop_index("ix_trips_scheduled", table_name="trips")
    op.drop_column("trips", "scheduled_at")
