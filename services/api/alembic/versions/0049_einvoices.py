"""Hoá đơn điện tử

Revision ID: 0049
Revises: 0048
"""

import sqlalchemy as sa

from alembic import op

revision = "0049"
down_revision = "0048"
branch_labels = None
depends_on = None


def _text(name: str, size: int) -> sa.Column:
    return sa.Column(name, sa.String(size), nullable=True)


def _link(name: str, target: str) -> sa.Column:
    return sa.Column(name, sa.Uuid(), sa.ForeignKey(f"{target}.id"), nullable=True, index=True)


def upgrade() -> None:
    op.create_table(
        "company_invoices",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("status", sa.String(8), nullable=False),
        sa.Column("kind", sa.String(8), nullable=False),
        _link("original_id", "company_invoices"),
        sa.Column("increase", sa.Boolean(), nullable=True),
        _text("buyer_name", 200),
        _text("buyer_company", 300),
        _text("buyer_tax_code", 14),
        _text("buyer_address", 300),
        _text("buyer_email", 160),
        _text("buyer_phone", 20),
        _link("buyer_user_id", "users"),
        sa.Column("lines", sa.JSON(), nullable=False),
        *(
            sa.Column(name, sa.Numeric(12, 0), nullable=False)
            for name in ("amount", "vat_amount", "total")
        ),
        sa.Column("paid", sa.Boolean(), nullable=False),
        _text("note", 300),
        _link("bill_id", "company_bills"),
        sa.Column("source_key", sa.String(80), nullable=True, unique=True),
        _text("agreement_name", 200),
        sa.Column("agreement_on", sa.Date(), nullable=True),
        sa.Column("transaction_uuid", sa.Uuid(), nullable=False, unique=True),
        _text("template_code", 20),
        _text("series", 25),
        _text("invoice_no", 60),
        _text("reservation_code", 100),
        _text("tax_code_given", 100),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("maybe_sent", sa.Boolean(), nullable=False),
        sa.Column("accepted", sa.Boolean(), nullable=False),
        _text("error", 300),
        _link("created_by", "staff_users"),
        _link("sent_by", "staff_users"),
        _link("settled_by", "staff_users"),
        sa.Column("settled_at", sa.DateTime(timezone=True), nullable=True),
        _text("settled_reason", 300),
        *(
            sa.Column(
                name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
            )
            for name in ("created_at", "updated_at")
        ),
    )


def downgrade() -> None:
    op.drop_table("company_invoices")
