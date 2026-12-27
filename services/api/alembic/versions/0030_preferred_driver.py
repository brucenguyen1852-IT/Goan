"""Khách gọi lại đúng tài xế quen: chuyến ghi người được mời trước

Revision ID: 0030
Revises: 0029
"""

import sqlalchemy as sa

from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("trips", sa.Column("preferred_driver_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_trips_preferred_driver_id",
        "trips",
        "users",
        ["preferred_driver_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_trips_preferred_driver_id", "trips", type_="foreignkey")
    op.drop_column("trips", "preferred_driver_id")
