"""Ảnh chân dung chụp tại văn phòng và kết quả đối chiếu giấy tờ qua VNeID

Revision ID: 0026
Revises: 0025
"""

import sqlalchemy as sa

from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None

COLUMNS = {
    "office_portrait": sa.String(255),
    "office_portrait_at": sa.DateTime(timezone=True),
    "office_portrait_confirmed_at": sa.DateTime(timezone=True),
    "office_portrait_confirmed_by": sa.Uuid(),
    "vneid_verified_at": sa.DateTime(timezone=True),
    "vneid_verified_by": sa.Uuid(),
    "license_expires_on": sa.Date(),
}


def upgrade() -> None:
    for name, kind in COLUMNS.items():
        op.add_column("driver_applications", sa.Column(name, kind, nullable=True))


def downgrade() -> None:
    for name in reversed(COLUMNS):
        op.drop_column("driver_applications", name)
