"""Banner quán nhậu ở trang chủ app khách

Revision ID: 0040
Revises: 0038
"""

import json
import uuid
from pathlib import Path

import sqlalchemy as sa

from alembic import op

revision = "0040"
down_revision = "0038"
branch_labels = None
depends_on = None

STARTERS = Path(__file__).resolve().parents[2] / "app" / "data" / "hot_venues.json"


def upgrade() -> None:
    table = op.create_table(
        "venue_banners",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("address", sa.String(255), nullable=False),
        sa.Column("lat", sa.Float(), nullable=False),
        sa.Column("lng", sa.Float(), nullable=False),
        sa.Column("dishes", sa.String(120), nullable=True),
        sa.Column("sponsored", sa.Boolean(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("photo", sa.String(40), nullable=True),
        sa.Column("google_place_id", sa.String(255), nullable=True),
        sa.Column("google_photo", sa.Integer(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.bulk_insert(
        table,
        [
            {"id": uuid.uuid4(), "sponsored": False, "active": True, **row}
            for row in json.loads(STARTERS.read_text(encoding="utf-8"))
        ],
    )


def downgrade() -> None:
    op.drop_table("venue_banners")
