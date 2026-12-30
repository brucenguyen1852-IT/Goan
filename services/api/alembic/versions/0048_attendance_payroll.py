"""Chấm công từng ngày, lương máy tự tính theo mức bảo hiểm và thuế chính thức

Revision ID: 0048
Revises: 0047
"""

import sqlalchemy as sa

from alembic import op

revision = "0048"
down_revision = "0047"
branch_labels = None
depends_on = None

TYPED_BEFORE = (
    '["standard_days", "work_days", "insurance", "income_tax", "employer_insurance", "union_fee"]'
)
NEW_COLUMNS = {
    "employees": (
        ("insurance_salary", sa.Numeric(12, 0), None),
        ("dependants", sa.SmallInteger(), "0"),
        ("insurance_exempt", sa.String(12), None),
        ("tax_commitment", sa.Boolean(), "false"),
        ("work_week", sa.String(7), "1111110"),
        ("past_terms", sa.JSON(), "[]"),
    ),
    "payslips": (
        ("exempt_pay", sa.Numeric(12, 0), "0"),
        ("union_fee", sa.Numeric(12, 0), "0"),
        ("calc", sa.JSON(), None),
        ("manual", sa.JSON(), TYPED_BEFORE),
    ),
}


def upgrade() -> None:
    for table, columns in NEW_COLUMNS.items():
        for name, kind, old_rows in columns:
            op.add_column(
                table, sa.Column(name, kind, nullable=old_rows is None, server_default=old_rows)
            )
            op.alter_column(table, name, server_default=None)
    op.create_table(
        "attendance_days",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("employee_id", sa.Uuid(), sa.ForeignKey("employees.id"), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("worked", sa.Numeric(2, 1), nullable=False),
        sa.Column("leave", sa.String(8), nullable=True),
        sa.Column("note", sa.String(200), nullable=True),
        sa.Column(
            "recorded_by", sa.Uuid(), sa.ForeignKey("staff_users.id"), nullable=True, index=True
        ),
        sa.Column(
            "leave_id", sa.Uuid(), sa.ForeignKey("employee_leaves.id"), nullable=True, index=True
        ),
        *(
            sa.Column(
                name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
            )
            for name in ("created_at", "updated_at")
        ),
        sa.UniqueConstraint("employee_id", "day", name="uq_attendance_day"),
    )


def downgrade() -> None:
    op.drop_table("attendance_days")
    for table, columns in NEW_COLUMNS.items():
        for name, _, _ in columns:
            op.drop_column(table, name)
