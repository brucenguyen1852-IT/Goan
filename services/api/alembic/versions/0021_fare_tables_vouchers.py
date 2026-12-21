"""Bảng giá hai phần (Giá 1/Giá 2), danh sách người được sửa giá, voucher có duyệt và chuyển nhượng

Revision ID: 0021
Revises: 0020

Kèm một bước dữ liệu: bỏ quyền `pricing:rule:write` khỏi vai trò Marketing đã seed trong DB
(seed chỉ BỔ SUNG quyền, không tự gỡ). Từ bản này Marketing chỉ tạo voucher, không sửa giá.
"""

import sqlalchemy as sa

from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def promo_cols() -> list[sa.Column]:
    return [
        sa.Column("approval_status", sa.String(16), server_default="approved", nullable=False),
        sa.Column("created_by_staff_id", sa.Uuid(), sa.ForeignKey("staff_users.id"), nullable=True),
        sa.Column(
            "approved_by_staff_id", sa.Uuid(), sa.ForeignKey("staff_users.id"), nullable=True
        ),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_note", sa.String(500), nullable=True),
        sa.Column("level", sa.Integer(), server_default="1", nullable=False),
        sa.Column("purpose", sa.String(200), nullable=True),
        sa.Column("conditions_note", sa.String(500), nullable=True),
        sa.Column("a_price", sa.Numeric(12, 0), nullable=True),
        sa.Column("b_price_per_km", sa.Numeric(12, 0), nullable=True),
        sa.Column("min_distance_km", sa.Numeric(6, 2), nullable=True),
        sa.Column("transfer_count", sa.Integer(), server_default="0", nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "fare_tables",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("a_km", sa.Numeric(6, 2), nullable=False),
        sa.Column("a_price", sa.Numeric(12, 0), nullable=False),
        sa.Column("b_price_per_km", sa.Numeric(12, 0), nullable=False),
        sa.Column("b_until_km", sa.Numeric(6, 2), nullable=True),
        sa.Column("b_factor", sa.Numeric(5, 3), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("note", sa.String(500), nullable=True),
        sa.Column("created_by_staff_id", sa.Uuid(), sa.ForeignKey("staff_users.id"), nullable=True),
        sa.Column(
            "published_by_staff_id", sa.Uuid(), sa.ForeignKey("staff_users.id"), nullable=True
        ),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_fare_tables_kind_status", "fare_tables", ["kind", "status"])
    op.create_table(
        "pricing_editors",
        sa.Column("staff_id", sa.Uuid(), sa.ForeignKey("staff_users.id"), primary_key=True),
        sa.Column("added_by_staff_id", sa.Uuid(), sa.ForeignKey("staff_users.id"), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    with op.batch_alter_table("promotions") as b:
        for col in promo_cols():
            b.add_column(col)
    op.create_table(
        "voucher_transfers",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("promotion_id", sa.Uuid(), sa.ForeignKey("promotions.id"), nullable=False),
        sa.Column("from_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("to_user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_voucher_transfers_promotion_id", "voucher_transfers", ["promotion_id"])
    with op.batch_alter_table("trips") as b:
        b.add_column(
            sa.Column("fare_table_id", sa.Uuid(), sa.ForeignKey("fare_tables.id"), nullable=True)
        )
    op.execute(
        "DELETE FROM role_permissions WHERE role_id IN (SELECT id FROM roles WHERE code = 'marketing') "
        "AND permission_id IN (SELECT id FROM permissions WHERE code = 'pricing:rule:write')"
    )


def downgrade() -> None:
    with op.batch_alter_table("trips") as b:
        b.drop_column("fare_table_id")
    op.drop_index("ix_voucher_transfers_promotion_id", table_name="voucher_transfers")
    op.drop_table("voucher_transfers")
    with op.batch_alter_table("promotions") as b:
        for col in reversed(promo_cols()):
            b.drop_column(col.name)
    op.drop_table("pricing_editors")
    op.drop_index("ix_fare_tables_kind_status", table_name="fare_tables")
    op.drop_table("fare_tables")
    # Quyền sửa giá của Marketing không khôi phục tự động: chạy lại seed cũ nếu thật sự cần.
