"""Link riêng cho chủ quán, gara xem số liệu

Revision ID: 0028
Revises: 0027
"""

import sqlalchemy as sa

from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("partners", sa.Column("portal_key_hash", sa.String(64), nullable=True))
    op.create_unique_constraint("uq_partners_portal_key_hash", "partners", ["portal_key_hash"])


def downgrade() -> None:
    op.drop_constraint("uq_partners_portal_key_hash", "partners", type_="unique")
    op.drop_column("partners", "portal_key_hash")
