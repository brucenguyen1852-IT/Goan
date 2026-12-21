"""An toàn chuyến: biên bản giao/nhận xe, SOS, link theo dõi, đặt hộ, phí chờ

Revision ID: 0016
Revises: 0015
"""

import sqlalchemy as sa

from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None

NEW_EVENTS = (
    "passenger_pin_verified",
    "handover_submitted",
    "handover_confirmed",
    "handover_disputed",
    "sos_raised",
)


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for value in NEW_EVENTS:
            op.execute(f"ALTER TYPE trip_event_type ADD VALUE IF NOT EXISTS '{value}'")

    op.add_column("trips", sa.Column("passenger_name", sa.String(length=80), nullable=True))
    op.add_column("trips", sa.Column("passenger_phone", sa.String(length=20), nullable=True))
    op.add_column("trips", sa.Column("passenger_pin", sa.String(length=8), nullable=True))
    op.add_column(
        "trips",
        sa.Column("passenger_pin_attempts", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "trips", sa.Column("waiting_minutes", sa.Integer(), nullable=False, server_default="0")
    )
    op.add_column(
        "trips", sa.Column("waiting_fee", sa.Numeric(12, 0), nullable=False, server_default="0")
    )
    op.add_column("trips", sa.Column("share_token", sa.String(length=40), nullable=True))
    op.create_index("ix_trips_share_token", "trips", ["share_token"], unique=True)

    op.create_table(
        "trip_handovers",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "trip_id", sa.Uuid(), sa.ForeignKey("trips.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("phase", sa.String(length=10), nullable=False),
        sa.Column("photo_keys", sa.JSON(), nullable=False),
        sa.Column("odometer_km", sa.Integer(), nullable=True),
        sa.Column("fuel_level", sa.String(length=10), nullable=True),
        sa.Column("belongings", sa.Text(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("submitted_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("rider_status", sa.String(length=12), nullable=False, server_default="pending"),
        sa.Column("rider_note", sa.Text(), nullable=True),
        sa.Column("rider_responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ticket_id", sa.Uuid(), nullable=True),
        sa.UniqueConstraint("trip_id", "phase", name="uq_trip_handover_phase"),
    )

    op.create_table(
        "safety_alerts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "trip_id", sa.Uuid(), sa.ForeignKey("trips.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("raised_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("raised_by_role", sa.String(length=10), nullable=False),
        sa.Column("lat", sa.Float(), nullable=True),
        sa.Column("lng", sa.Float(), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("emergency_phone", sa.String(length=20), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="open"),
        sa.Column("ticket_id", sa.Uuid(), nullable=True),
        sa.Column("handled_by", sa.Uuid(), nullable=True),
        sa.Column("handled_note", sa.Text(), nullable=True),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_safety_alerts_status_created", "safety_alerts", ["status", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_safety_alerts_status_created", table_name="safety_alerts")
    op.drop_table("safety_alerts")
    op.drop_table("trip_handovers")
    op.drop_index("ix_trips_share_token", table_name="trips")
    for col in (
        "share_token",
        "waiting_fee",
        "waiting_minutes",
        "passenger_pin_attempts",
        "passenger_pin",
        "passenger_phone",
        "passenger_name",
    ):
        op.drop_column("trips", col)
