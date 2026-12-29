"""Sổ thu chi, nhân viên và lương, giấy tờ, chào mời, việc theo phòng ban, tệp, marketing

Revision ID: 0041
Revises: 0040
"""

import sqlalchemy as sa

from alembic import op

revision = "0041"
down_revision = "0040"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "company_documents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("number", sa.String(length=80), nullable=True),
        sa.Column("party", sa.String(length=160), nullable=True),
        sa.Column("signed_on", sa.Date(), nullable=True),
        sa.Column("expires_on", sa.Date(), nullable=True),
        sa.Column("kept_at", sa.String(length=300), nullable=False),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_company_documents_expires_on"), "company_documents", ["expires_on"], unique=False
    )
    op.create_table(
        "employees",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("department", sa.String(length=24), nullable=False),
        sa.Column("position", sa.String(length=120), nullable=False),
        sa.Column("phone", sa.String(length=20), nullable=True),
        sa.Column("contract_type", sa.String(length=16), nullable=False),
        sa.Column("start_on", sa.Date(), nullable=False),
        sa.Column("contract_ends_on", sa.Date(), nullable=True),
        sa.Column("left_on", sa.Date(), nullable=True),
        sa.Column("base_salary", sa.Numeric(precision=12, scale=0), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "company_entries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("voucher_no", sa.String(length=16), nullable=False),
        sa.Column("occurred_on", sa.Date(), nullable=False),
        sa.Column("category", sa.String(length=24), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=0), nullable=False),
        sa.Column("description", sa.String(length=300), nullable=False),
        sa.Column("counterparty", sa.String(length=160), nullable=True),
        sa.Column("invoice_no", sa.String(length=60), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("voided_by", sa.Uuid(), nullable=True),
        sa.Column("void_reason", sa.String(length=300), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["staff_users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["voided_by"],
            ["staff_users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("voucher_no"),
    )
    op.create_index(
        op.f("ix_company_entries_created_by"), "company_entries", ["created_by"], unique=False
    )
    op.create_index(
        op.f("ix_company_entries_occurred_on"), "company_entries", ["occurred_on"], unique=False
    )
    op.create_index(
        op.f("ix_company_entries_voided_by"), "company_entries", ["voided_by"], unique=False
    )
    op.create_table(
        "company_leads",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("contact", sa.String(length=120), nullable=True),
        sa.Column("phone", sa.String(length=20), nullable=True),
        sa.Column("address", sa.String(length=255), nullable=True),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("stage", sa.String(length=16), nullable=False),
        sa.Column("next_on", sa.Date(), nullable=True),
        sa.Column("note", sa.String(length=1000), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["staff_users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_company_leads_created_by"), "company_leads", ["created_by"], unique=False
    )
    op.create_index(op.f("ix_company_leads_stage"), "company_leads", ["stage"], unique=False)
    op.create_table(
        "company_tasks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=True),
        sa.Column("department", sa.String(length=24), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("detail", sa.String(length=1000), nullable=True),
        sa.Column("assignee", sa.String(length=120), nullable=True),
        sa.Column("due_on", sa.Date(), nullable=True),
        sa.Column("done_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("done_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["done_by"],
            ["staff_users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_index(op.f("ix_company_tasks_done_by"), "company_tasks", ["done_by"], unique=False)
    op.create_table(
        "payslips",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("employee_id", sa.Uuid(), nullable=False),
        sa.Column("period", sa.String(length=7), nullable=False),
        sa.Column("base_salary", sa.Numeric(precision=12, scale=0), nullable=False),
        sa.Column("standard_days", sa.Numeric(precision=4, scale=1), nullable=False),
        sa.Column("work_days", sa.Numeric(precision=4, scale=1), nullable=False),
        sa.Column("allowance", sa.Numeric(precision=12, scale=0), nullable=False),
        sa.Column("insurance", sa.Numeric(precision=12, scale=0), nullable=False),
        sa.Column("income_tax", sa.Numeric(precision=12, scale=0), nullable=False),
        sa.Column("deduction", sa.Numeric(precision=12, scale=0), nullable=False),
        sa.Column("employer_insurance", sa.Numeric(precision=12, scale=0), nullable=False),
        sa.Column("gross", sa.Numeric(precision=12, scale=0), nullable=False),
        sa.Column("net", sa.Numeric(precision=12, scale=0), nullable=False),
        sa.Column("note", sa.String(length=300), nullable=True),
        sa.Column("entry_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["employee_id"],
            ["employees.id"],
        ),
        sa.ForeignKeyConstraint(
            ["entry_id"],
            ["company_entries.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("employee_id", "period", name="uq_payslip_period"),
        sa.UniqueConstraint("entry_id"),
    )
    op.create_index(op.f("ix_payslips_period"), "payslips", ["period"], unique=False)
    op.create_table(
        "company_files",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_kind", sa.String(length=16), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("ext", sa.String(length=4), nullable=False),
        sa.Column("size", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("removed_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["created_by"], ["staff_users.id"]),
        sa.ForeignKeyConstraint(["removed_by"], ["staff_users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_company_files_created_by"), "company_files", ["created_by"], unique=False
    )
    op.create_index(
        op.f("ix_company_files_removed_by"), "company_files", ["removed_by"], unique=False
    )
    op.create_index(
        "ix_company_files_owner", "company_files", ["owner_kind", "owner_id"], unique=False
    )
    op.create_index(
        "uq_company_files_live",
        "company_files",
        ["owner_kind", "owner_id", "sha256"],
        unique=True,
        postgresql_where=sa.text("removed_at IS NULL"),
        sqlite_where=sa.text("removed_at IS NULL"),
    )
    op.create_table(
        "marketing_links",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=12), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("channel", sa.String(length=16), nullable=False),
        sa.Column("page", sa.String(length=60), nullable=False),
        sa.Column("promo_code", sa.String(length=32), nullable=True),
        sa.Column("visits", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["created_by"], ["staff_users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_index(
        op.f("ix_marketing_links_created_by"), "marketing_links", ["created_by"], unique=False
    )
    op.create_table(
        "company_notices",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=80), nullable=False),
        sa.Column("body", sa.String(length=200), nullable=True),
        sa.Column("page", sa.String(length=60), nullable=True),
        sa.Column("on_web", sa.Boolean(), nullable=False),
        sa.Column("on_app", sa.Boolean(), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        sa.Column("stopped_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["created_by"], ["staff_users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_company_notices_created_by"), "company_notices", ["created_by"], unique=False
    )
    op.create_index(
        op.f("ix_company_notices_ends_on"), "company_notices", ["ends_on"], unique=False
    )


def downgrade() -> None:
    op.drop_table("company_notices")
    op.drop_table("marketing_links")
    op.drop_table("company_files")
    op.drop_index(op.f("ix_payslips_period"), table_name="payslips")
    op.drop_table("payslips")
    op.drop_index(op.f("ix_company_tasks_done_by"), table_name="company_tasks")
    op.drop_table("company_tasks")
    op.drop_index(op.f("ix_company_leads_stage"), table_name="company_leads")
    op.drop_index(op.f("ix_company_leads_created_by"), table_name="company_leads")
    op.drop_table("company_leads")
    op.drop_index(op.f("ix_company_entries_voided_by"), table_name="company_entries")
    op.drop_index(op.f("ix_company_entries_occurred_on"), table_name="company_entries")
    op.drop_index(op.f("ix_company_entries_created_by"), table_name="company_entries")
    op.drop_table("company_entries")
    op.drop_table("employees")
    op.drop_index(op.f("ix_company_documents_expires_on"), table_name="company_documents")
    op.drop_table("company_documents")
