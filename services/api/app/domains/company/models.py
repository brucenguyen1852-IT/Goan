import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model_base import Money, TimestampMixin, uuid_pk
from app.database import Base


def _staff_fk() -> Mapped[uuid.UUID | None]:
    return mapped_column(Uuid, ForeignKey("staff_users.id"), nullable=True, index=True)


class CompanyEntry(Base, TimestampMixin):
    __tablename__ = "company_entries"

    id: Mapped[uuid.UUID] = uuid_pk()
    voucher_no: Mapped[str] = mapped_column(String(16), nullable=False, unique=True)
    occurred_on: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(24), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    description: Mapped[str] = mapped_column(String(300), nullable=False)
    counterparty: Mapped[str | None] = mapped_column(String(160), nullable=True)
    invoice_no: Mapped[str | None] = mapped_column(String(60), nullable=True)
    created_by: Mapped[uuid.UUID | None] = _staff_fk()
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    voided_by: Mapped[uuid.UUID | None] = _staff_fk()
    void_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)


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
