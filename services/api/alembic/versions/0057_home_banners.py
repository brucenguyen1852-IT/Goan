"""Dải banner ở trang chủ app khách, kèm bốn banner mẫu

Revision ID: 0057
Revises: 0056
"""

import uuid

import sqlalchemy as sa

from alembic import op

revision = "0057"
down_revision = "0056"
branch_labels = None
depends_on = None

SAMPLES = (
    ("Tiệc vui, về an toàn", "Gói tài xế cho cả bàn tiệc", "sunset", "party", "party"),
    ("Tài xế riêng theo giờ", "Đi nhiều nơi, giá chốt từ đầu", "sea", "clock", "hourly"),
    ("Ngủ ngon, sáng dậy đầy pin", "Tài xế đưa xe đi sạc qua đêm", "mint", "charger", "errand"),
    ("Góc ưu đãi GoAn", "Xem mã dùng được hôm nay", "night", "ticket", "promotions"),
)


def upgrade() -> None:
    now = sa.func.now()
    table = op.create_table(
        "marketing_banners",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("title", sa.String(40), nullable=False),
        sa.Column("line", sa.String(60), nullable=True),
        sa.Column("theme", sa.String(16), nullable=False),
        sa.Column("art", sa.String(16), nullable=False),
        sa.Column("photo", sa.String(40), nullable=True),
        sa.Column("screen", sa.String(16), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
    )
    op.bulk_insert(
        table,
        [
            {
                "id": uuid.uuid4(),
                "title": title,
                "line": line,
                "theme": theme,
                "art": art,
                "screen": screen,
                "active": True,
                "position": n,
            }
            for n, (title, line, theme, art, screen) in enumerate(SAMPLES, 1)
        ],
    )


def downgrade() -> None:
    op.drop_table("marketing_banners")
