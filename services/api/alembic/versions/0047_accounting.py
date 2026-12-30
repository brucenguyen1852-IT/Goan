"""Kế toán: quỹ, công nợ, khoá sổ, phương pháp thuế theo năm, sao kê, nghỉ phép, đề xuất nội bộ

Revision ID: 0047
Revises: 0046
"""

import uuid

import sqlalchemy as sa

from alembic import op

revision = "0047"
down_revision = "0046"
branch_labels = None
depends_on = None

NEW_KINDS = ("expense", "purchase", "advance", "leave")
OLD_KINDS = ("payout", "escrow_refund", "fare_adjustment", "fraud_penalty", "refund")
FUNDS = (
    ("Tiền mặt", "cash", True),
    ("Tài khoản công ty", "bank", True),
    ("Tài khoản giữ ký quỹ", "escrow", False),
    ("Tiền tạm ứng", "advance", False),
)
SYSTEM_ONLY = (
    "transfer_in",
    "transfer_out",
    "bank_in",
    "bank_refund",
    "debt_cash_in",
    "driver_payout",
    "escrow_refund",
    "partner_paid",
)
OLD_CATEGORY = {
    "loan": "capital",
    "capital_out": "loan_repay",
    "vat_tax": "tax",
    "cit_tax": "tax",
    "loan_interest": "other_expense",
}


OLD_MONEY = """
WITH moves AS (
  SELECT 'debt_cash_in' AS category, 'PT' AS way, w.amount, w.created_at AS at, 'cash' AS fund,
    u.full_name || ' nộp công nợ' AS text, NULL AS party,
    'wallet_transaction' AS source_kind, w.id AS source_id
  FROM wallet_transactions w JOIN users u ON u.id = w.driver_id
  WHERE w.type::text = 'debt_settlement' AND NOT EXISTS (
    SELECT 1 FROM bank_transfers b
    WHERE b.matched AND b.driver_id = w.driver_id AND b.amount = w.amount
      AND coalesce(b.handled_at, b.created_at)
        BETWEEN w.created_at AND w.created_at + interval '1 minute')
  UNION ALL
  SELECT 'partner_paid', 'PC', sum(c.amount), c.paid_at, 'bank',
    'Trả hoa hồng cho ' || p.name || ', ' || count(*) || ' chuyến', p.name, NULL, NULL
  FROM partner_commissions c JOIN partners p ON p.id = c.partner_id
  WHERE c.paid_at IS NOT NULL GROUP BY p.id, c.paid_at
), dated AS (
  SELECT *, (at AT TIME ZONE 'Asia/Ho_Chi_Minh')::date AS day FROM moves WHERE amount > 0
), named AS (SELECT *, way || to_char(day, 'YY') || '-' AS prefix FROM dated
), numbered AS (
  SELECT *, row_number() OVER (PARTITION BY prefix ORDER BY at) + coalesce((
    SELECT max(substr(voucher_no, 6)::int) FROM company_entries WHERE voucher_no LIKE prefix || '%'
  ), 0) AS n FROM named)
INSERT INTO company_entries (id, voucher_no, occurred_on, category, amount, description,
  counterparty, fund_id, source_kind, source_id)
SELECT gen_random_uuid(), prefix || lpad(n::text, greatest(4, length(n::text)), '0'), day, category,
  amount, left(text, 300), party, f.id, source_kind, source_id
FROM numbered m JOIN company_funds f ON f.kind = m.fund AND f.is_default
"""


def _stamps() -> list[sa.Column]:
    return [
        sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)
        for name in ("created_at", "updated_at")
    ]


def _staff(name: str) -> sa.Column:
    return sa.Column(name, sa.Uuid(), sa.ForeignKey("staff_users.id"), nullable=True, index=True)


def _when(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=True)


def upgrade() -> None:
    for kind in NEW_KINDS:
        op.execute(f"ALTER TYPE approval_kind ADD VALUE IF NOT EXISTS '{kind}'")
    funds = op.create_table(
        "company_funds",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("bank_bin", sa.String(6), nullable=True),
        sa.Column("account_no", sa.String(20), nullable=True),
        sa.Column("is_default", sa.Boolean(), nullable=False),
        _when("archived_at"),
        *_stamps(),
    )
    op.create_index(
        "uq_company_funds_default",
        "company_funds",
        ["kind"],
        unique=True,
        postgresql_where=sa.text("is_default"),
    )
    op.bulk_insert(
        funds,
        [
            {"id": uuid.uuid4(), "name": name, "kind": kind, "is_default": default}
            for name, kind, default in FUNDS
        ],
    )
    op.create_table(
        "company_bills",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("direction", sa.String(10), nullable=False),
        sa.Column("counterparty", sa.String(160), nullable=False),
        sa.Column("tax_code", sa.String(20), nullable=True),
        sa.Column("description", sa.String(300), nullable=False),
        sa.Column("category", sa.String(24), nullable=False),
        sa.Column("amount", sa.Numeric(12, 0), nullable=False),
        sa.Column("vat_rate", sa.Numeric(4, 2), nullable=True),
        sa.Column("vat_amount", sa.Numeric(12, 0), nullable=True),
        sa.Column("invoice_no", sa.String(60), nullable=True),
        sa.Column(
            "adjusts_id", sa.Uuid(), sa.ForeignKey("company_bills.id"), nullable=True, unique=True
        ),
        sa.Column("issued_on", sa.Date(), nullable=False, index=True),
        sa.Column("due_on", sa.Date(), nullable=True),
        _staff("created_by"),
        _when("voided_at"),
        _staff("voided_by"),
        sa.Column("void_reason", sa.String(300), nullable=True),
        *_stamps(),
    )
    for column in (
        sa.Column("fund_id", sa.Uuid(), nullable=True),
        sa.Column("vat_rate", sa.Numeric(4, 2), nullable=True),
        sa.Column("vat_amount", sa.Numeric(12, 0), nullable=True),
        sa.Column("bill_id", sa.Uuid(), nullable=True),
        sa.Column("request_id", sa.Uuid(), nullable=True),
        sa.Column("pair_id", sa.Uuid(), nullable=True),
        sa.Column("adjusts_id", sa.Uuid(), nullable=True),
        sa.Column("source_kind", sa.String(24), nullable=True),
        sa.Column("source_id", sa.Uuid(), nullable=True),
    ):
        op.add_column("company_entries", column)
    op.execute(
        "UPDATE company_entries SET fund_id = "
        "(SELECT id FROM company_funds WHERE kind = 'cash' AND is_default)"
    )
    op.alter_column("company_entries", "fund_id", nullable=False)
    for column, target in (
        ("fund_id", "company_funds"),
        ("bill_id", "company_bills"),
        ("request_id", "approval_requests"),
        ("adjusts_id", "company_entries"),
    ):
        op.create_foreign_key(
            f"company_entries_{column}_fkey", "company_entries", target, [column], ["id"]
        )
    for column in ("fund_id", "bill_id", "request_id", "pair_id"):
        op.create_index(f"ix_company_entries_{column}", "company_entries", [column])
    op.create_unique_constraint("company_entries_adjusts_id_key", "company_entries", ["adjusts_id"])
    op.create_unique_constraint(
        "uq_company_entry_source", "company_entries", ["source_kind", "source_id"]
    )
    op.create_table(
        "company_period_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("period", sa.String(7), nullable=False),
        sa.Column("action", sa.String(8), nullable=False),
        _staff("by"),
        sa.Column("reason", sa.String(300), nullable=True),
        sa.Column("snapshot", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_company_period_events_period", "company_period_events", ["period", "created_at"]
    )
    op.create_table(
        "company_tax_years",
        sa.Column("year", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("vat_method", sa.String(10), nullable=False),
        sa.Column("cit_method", sa.String(10), nullable=False),
        *(
            sa.Column(name, sa.Numeric(4, 2), nullable=False)
            for name in ("vat_percent", "cit_percent", "output_vat_rate", "cit_rate")
        ),
        sa.Column("revenue_basis", sa.String(10), nullable=False),
        _staff("confirmed_by"),
        _when("confirmed_at"),
        *_stamps(),
    )
    op.create_table(
        "company_bank_lines",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("fund_id", sa.Uuid(), sa.ForeignKey("company_funds.id"), nullable=False),
        sa.Column("ref", sa.String(100), nullable=False),
        sa.Column("occurred_on", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(12, 0), nullable=False),
        sa.Column("content", sa.String(500), nullable=False),
        sa.Column(
            "entry_id",
            sa.Uuid(),
            sa.ForeignKey("company_entries.id"),
            nullable=True,
            unique=True,
        ),
        sa.Column("ignored_reason", sa.String(300), nullable=True),
        *_stamps(),
        sa.UniqueConstraint("fund_id", "ref", name="uq_company_bank_line_ref"),
    )
    op.add_column("employees", sa.Column("staff_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "employees_staff_id_fkey", "employees", "staff_users", ["staff_id"], ["id"]
    )
    op.create_unique_constraint("employees_staff_id_key", "employees", ["staff_id"])
    op.create_table(
        "employee_leaves",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "employee_id", sa.Uuid(), sa.ForeignKey("employees.id"), nullable=False, index=True
        ),
        sa.Column("from_on", sa.Date(), nullable=False),
        sa.Column("to_on", sa.Date(), nullable=False),
        sa.Column("days", sa.Numeric(4, 1), nullable=False),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column(
            "request_id",
            sa.Uuid(),
            sa.ForeignKey("approval_requests.id"),
            nullable=False,
            unique=True,
        ),
        *_stamps(),
    )
    op.execute(OLD_MONEY)


def downgrade() -> None:
    op.drop_table("employee_leaves")
    op.drop_constraint("employees_staff_id_key", "employees")
    op.drop_constraint("employees_staff_id_fkey", "employees")
    op.drop_column("employees", "staff_id")
    op.drop_table("company_bank_lines")
    op.drop_table("company_tax_years")
    op.drop_table("company_period_events")
    op.drop_constraint("uq_company_entry_source", "company_entries")
    op.drop_constraint("company_entries_adjusts_id_key", "company_entries")
    for column in (
        "source_id",
        "source_kind",
        "adjusts_id",
        "pair_id",
        "request_id",
        "bill_id",
        "vat_amount",
        "vat_rate",
        "fund_id",
    ):
        op.drop_column("company_entries", column)
    op.drop_table("company_bills")
    op.drop_table("company_funds")
    entries = sa.table("company_entries", sa.column("category", sa.String))
    op.execute(entries.delete().where(entries.c.category.in_(SYSTEM_ONLY)))
    for new, old in OLD_CATEGORY.items():
        op.execute(entries.update().where(entries.c.category == new).values(category=old))
    op.execute("DELETE FROM company_files WHERE owner_kind = 'request'")
    kinds = ", ".join(f"'{kind}'" for kind in NEW_KINDS)
    op.execute(f"DELETE FROM approval_requests WHERE kind::text IN ({kinds})")
    op.execute("ALTER TYPE approval_kind RENAME TO approval_kind_new")
    op.execute(f"CREATE TYPE approval_kind AS ENUM ({', '.join(repr(k) for k in OLD_KINDS)})")
    op.execute(
        "ALTER TABLE approval_requests ALTER COLUMN kind TYPE approval_kind "
        "USING kind::text::approval_kind"
    )
    op.execute("DROP TYPE approval_kind_new")
