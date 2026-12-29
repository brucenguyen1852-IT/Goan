"""Ghi chú nội bộ trong phiếu hỗ trợ

Revision ID: 0036
Revises: 0035
"""

from alembic import op

revision = "0036"
down_revision = "0035"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        with op.get_context().autocommit_block():
            op.execute("ALTER TYPE ticket_event_type ADD VALUE IF NOT EXISTS 'note'")


def downgrade() -> None:
    op.execute("DELETE FROM ticket_events WHERE event_type = 'note'")
