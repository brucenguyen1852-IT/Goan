import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    BigInteger,
    Connection,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
    event,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model_base import Money, TimestampMixin, uuid_pk
from app.database import Base
from app.domains.company.constants import FUND_SEEDS


def _staff_fk() -> Mapped[uuid.UUID | None]:
    return mapped_column(Uuid, ForeignKey("staff_users.id"), nullable=True, index=True)


class CompanyFund(Base, TimestampMixin):
    __tablename__ = "company_funds"
    __table_args__ = (
        Index(
            "uq_company_funds_default",
            "kind",
            unique=True,
            postgresql_where=text("is_default"),
            sqlite_where=text("is_default"),
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    kind: Mapped[str] = mapped_column(String(8), nullable=False)
    bank_bin: Mapped[str | None] = mapped_column(String(6), nullable=True)
    account_no: Mapped[str | None] = mapped_column(String(20), nullable=True)
    is_default: Mapped[bool] = mapped_column(default=False, nullable=False)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


@event.listens_for(CompanyFund.__table__, "after_create")
def _seed_funds(table: Table, connection: Connection, **_: object) -> None:
    connection.execute(
        table.insert(),
        [
            {"id": uuid.uuid4(), "name": name, "kind": kind, "is_default": default}
            for name, kind, default in FUND_SEEDS
        ],
    )


class CompanyBill(Base, TimestampMixin):
    __tablename__ = "company_bills"

    id: Mapped[uuid.UUID] = uuid_pk()
    direction: Mapped[str] = mapped_column(String(10), nullable=False)
    counterparty: Mapped[str] = mapped_column(String(160), nullable=False)
    tax_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    description: Mapped[str] = mapped_column(String(300), nullable=False)
    category: Mapped[str] = mapped_column(String(24), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    vat_rate: Mapped[Decimal | None] = mapped_column(Numeric(4, 2), nullable=True)
    vat_amount: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    invoice_no: Mapped[str | None] = mapped_column(String(60), nullable=True)
    adjusts_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("company_bills.id"), nullable=True, unique=True
    )
    issued_on: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    due_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_by: Mapped[uuid.UUID | None] = _staff_fk()
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    voided_by: Mapped[uuid.UUID | None] = _staff_fk()
    void_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)


class CompanyEntry(Base, TimestampMixin):
    __tablename__ = "company_entries"
    __table_args__ = (UniqueConstraint("source_kind", "source_id", name="uq_company_entry_source"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    voucher_no: Mapped[str] = mapped_column(String(16), nullable=False, unique=True)
    occurred_on: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(24), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    description: Mapped[str] = mapped_column(String(300), nullable=False)
    counterparty: Mapped[str | None] = mapped_column(String(160), nullable=True)
    channel: Mapped[str | None] = mapped_column(String(16), nullable=True)
    invoice_no: Mapped[str | None] = mapped_column(String(60), nullable=True)
    created_by: Mapped[uuid.UUID | None] = _staff_fk()
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    voided_by: Mapped[uuid.UUID | None] = _staff_fk()
    void_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    fund_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("company_funds.id"), nullable=False, index=True
    )
    vat_rate: Mapped[Decimal | None] = mapped_column(Numeric(4, 2), nullable=True)
    vat_amount: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    bill_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("company_bills.id"), nullable=True, index=True
    )
    request_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("approval_requests.id"), nullable=True, index=True
    )
    pair_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True, index=True)
    adjusts_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("company_entries.id"), nullable=True, unique=True
    )
    source_kind: Mapped[str | None] = mapped_column(String(24), nullable=True)
    source_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)


class CompanyPeriodEvent(Base):
    __tablename__ = "company_period_events"
    __table_args__ = (Index("ix_company_period_events_period", "period", "created_at"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    period: Mapped[str] = mapped_column(String(7), nullable=False)
    action: Mapped[str] = mapped_column(String(8), nullable=False)
    by: Mapped[uuid.UUID | None] = _staff_fk()
    reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CompanyTaxYear(Base, TimestampMixin):
    __tablename__ = "company_tax_years"

    year: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    vat_method: Mapped[str] = mapped_column(String(10), nullable=False)
    cit_method: Mapped[str] = mapped_column(String(10), nullable=False)
    vat_percent: Mapped[Decimal] = mapped_column(Numeric(4, 2), nullable=False)
    cit_percent: Mapped[Decimal] = mapped_column(Numeric(4, 2), nullable=False)
    output_vat_rate: Mapped[Decimal] = mapped_column(Numeric(4, 2), nullable=False)
    cit_rate: Mapped[Decimal] = mapped_column(Numeric(4, 2), nullable=False)
    revenue_basis: Mapped[str] = mapped_column(String(10), nullable=False)
    confirmed_by: Mapped[uuid.UUID | None] = _staff_fk()
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CompanyBankLine(Base, TimestampMixin):
    __tablename__ = "company_bank_lines"
    __table_args__ = (UniqueConstraint("fund_id", "ref", name="uq_company_bank_line_ref"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    fund_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("company_funds.id"), nullable=False)
    ref: Mapped[str] = mapped_column(String(100), nullable=False)
    occurred_on: Mapped[date] = mapped_column(Date, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    content: Mapped[str] = mapped_column(String(500), nullable=False)
    entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("company_entries.id"), nullable=True, unique=True
    )
    ignored_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)


class Employee(Base, TimestampMixin):
    __tablename__ = "employees"

    id: Mapped[uuid.UUID] = uuid_pk()
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    department: Mapped[str] = mapped_column(String(24), nullable=False)
    position: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    contract_type: Mapped[str] = mapped_column(String(16), nullable=False)
    start_on: Mapped[date] = mapped_column(Date, nullable=False)
    contract_ends_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    left_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    base_salary: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    staff_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("staff_users.id"), nullable=True, unique=True
    )


class EmployeeLeave(Base, TimestampMixin):
    __tablename__ = "employee_leaves"

    id: Mapped[uuid.UUID] = uuid_pk()
    employee_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("employees.id"), nullable=False, index=True
    )
    from_on: Mapped[date] = mapped_column(Date, nullable=False)
    to_on: Mapped[date] = mapped_column(Date, nullable=False)
    days: Mapped[Decimal] = mapped_column(Numeric(4, 1), nullable=False)
    kind: Mapped[str] = mapped_column(String(8), nullable=False)
    request_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("approval_requests.id"), nullable=False, unique=True
    )


class Payslip(Base, TimestampMixin):
    __tablename__ = "payslips"
    __table_args__ = (UniqueConstraint("employee_id", "period", name="uq_payslip_period"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    employee_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("employees.id"), nullable=False)
    period: Mapped[str] = mapped_column(String(7), nullable=False, index=True)
    base_salary: Mapped[Decimal] = mapped_column(Money, nullable=False)
    standard_days: Mapped[Decimal] = mapped_column(Numeric(4, 1), nullable=False)
    work_days: Mapped[Decimal] = mapped_column(Numeric(4, 1), nullable=False)
    allowance: Mapped[Decimal] = mapped_column(Money, nullable=False)
    insurance: Mapped[Decimal] = mapped_column(Money, nullable=False)
    income_tax: Mapped[Decimal] = mapped_column(Money, nullable=False)
    deduction: Mapped[Decimal] = mapped_column(Money, nullable=False)
    employer_insurance: Mapped[Decimal] = mapped_column(Money, nullable=False)
    gross: Mapped[Decimal] = mapped_column(Money, nullable=False)
    net: Mapped[Decimal] = mapped_column(Money, nullable=False)
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    entry_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("company_entries.id"), nullable=True, unique=True
    )


class CompanyDocument(Base, TimestampMixin):
    __tablename__ = "company_documents"

    id: Mapped[uuid.UUID] = uuid_pk()
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    number: Mapped[str | None] = mapped_column(String(80), nullable=True)
    party: Mapped[str | None] = mapped_column(String(160), nullable=True)
    signed_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    expires_on: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    kept_at: Mapped[str] = mapped_column(String(300), nullable=False)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CompanyLead(Base, TimestampMixin):
    __tablename__ = "company_leads"

    id: Mapped[uuid.UUID] = uuid_pk()
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    contact: Mapped[str | None] = mapped_column(String(120), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    address: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source: Mapped[str] = mapped_column(String(16), default="staff", nullable=False)
    stage: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    next_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    note: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    created_by: Mapped[uuid.UUID | None] = _staff_fk()


class CompanyTask(Base, TimestampMixin):
    __tablename__ = "company_tasks"

    id: Mapped[uuid.UUID] = uuid_pk()
    code: Mapped[str | None] = mapped_column(String(32), unique=True, nullable=True)
    department: Mapped[str] = mapped_column(String(24), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    detail: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    assignee: Mapped[str | None] = mapped_column(String(120), nullable=True)
    due_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    done_by: Mapped[uuid.UUID | None] = _staff_fk()


class CompanyFile(Base, TimestampMixin):
    __tablename__ = "company_files"
    __table_args__ = (
        Index("ix_company_files_owner", "owner_kind", "owner_id"),
        Index(
            "uq_company_files_live",
            "owner_kind",
            "owner_id",
            "sha256",
            unique=True,
            postgresql_where=text("removed_at IS NULL"),
            sqlite_where=text("removed_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    owner_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    owner_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    ext: Mapped[str] = mapped_column(String(4), nullable=False)
    size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[uuid.UUID | None] = _staff_fk()
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    removed_by: Mapped[uuid.UUID | None] = _staff_fk()


class MarketingLink(Base, TimestampMixin):
    __tablename__ = "marketing_links"

    id: Mapped[uuid.UUID] = uuid_pk()
    code: Mapped[str] = mapped_column(String(12), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    page: Mapped[str] = mapped_column(String(60), nullable=False)
    promo_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    visits: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_by: Mapped[uuid.UUID | None] = _staff_fk()
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CompanyNotice(Base, TimestampMixin):
    __tablename__ = "company_notices"

    id: Mapped[uuid.UUID] = uuid_pk()
    title: Mapped[str] = mapped_column(String(80), nullable=False)
    body: Mapped[str | None] = mapped_column(String(200), nullable=True)
    page: Mapped[str | None] = mapped_column(String(60), nullable=True)
    on_web: Mapped[bool] = mapped_column(nullable=False)
    on_app: Mapped[bool] = mapped_column(nullable=False)
    starts_on: Mapped[date] = mapped_column(Date, nullable=False)
    ends_on: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    stopped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[uuid.UUID | None] = _staff_fk()


class MarketingHit(Base):
    __tablename__ = "marketing_hits"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    code: Mapped[str] = mapped_column(String(12), primary_key=True)
    visits: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    downloads: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class MarketingChannel(Base, TimestampMixin):
    __tablename__ = "marketing_channels"

    key: Mapped[str] = mapped_column(String(16), primary_key=True)
    url: Mapped[str | None] = mapped_column(String(300), nullable=True)
    review_url: Mapped[str | None] = mapped_column(String(300), nullable=True)
    page_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    page_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    token_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    error: Mapped[str | None] = mapped_column(String(300), nullable=True)


class MarketingPost(Base, TimestampMixin):
    __tablename__ = "marketing_posts"
    __table_args__ = (Index("ix_marketing_posts_due", "state", "publish_at"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    note: Mapped[str | None] = mapped_column(String(600), nullable=True)
    photo: Mapped[str | None] = mapped_column(String(40), nullable=True)
    link_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("marketing_links.id"), nullable=False
    )
    publish_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    state: Mapped[str] = mapped_column(String(16), default="draft", nullable=False)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    external_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    external_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    views: Mapped[int | None] = mapped_column(Integer, nullable=True)
    likes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_by: Mapped[uuid.UUID | None] = _staff_fk()


class MarketingCampaign(Base, TimestampMixin):
    __tablename__ = "marketing_campaigns"
    __table_args__ = (
        Index(
            "uq_marketing_campaigns_auto",
            "audience",
            unique=True,
            postgresql_where=text("auto AND state = 'approved'"),
            sqlite_where=text("auto AND state = 'approved'"),
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    audience: Mapped[str] = mapped_column(String(16), nullable=False)
    auto: Mapped[bool] = mapped_column(nullable=False)
    title: Mapped[str] = mapped_column(String(60), nullable=False)
    body: Mapped[str] = mapped_column(String(300), nullable=False)
    promo_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    send_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    state: Mapped[str] = mapped_column(String(16), default="draft", nullable=False, index=True)
    review_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_by: Mapped[uuid.UUID | None] = _staff_fk()
    approved_by: Mapped[uuid.UUID | None] = _staff_fk()
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MarketingSend(Base):
    __tablename__ = "marketing_sends"
    __table_args__ = (
        UniqueConstraint("campaign_id", "user_id", name="uq_marketing_send_once"),
        Index("ix_marketing_sends_user", "user_id", "sent_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    campaign_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("marketing_campaigns.id"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), nullable=False)
    via: Mapped[str | None] = mapped_column(String(8), nullable=True)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MarketingConsent(Base):
    __tablename__ = "marketing_consents"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id"), nullable=False, index=True
    )
    via: Mapped[str] = mapped_column(String(8), nullable=False)
    granted: Mapped[bool] = mapped_column(nullable=False)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    wording: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
