import uuid
from collections.abc import Iterable
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import EscrowTransactionType, WalletTransactionType
from app.core.exceptions import ConflictError, NotFoundError
from app.core.money import vnd
from app.domains.approvals.models import ApprovalRequest
from app.domains.company.constants import CATEGORIES, EXPENSE
from app.domains.company.ledger import (
    PAYOUT,
    assert_open,
    assert_past,
    closed_after,
    get_fund,
    live,
    lock_ledger,
    post,
    signed,
    today,
)
from app.domains.company.models import CompanyBill, CompanyEntry, CompanyFund
from app.domains.company.schemas import BillIn, BillOut, BillPay, DebtBoard, DebtItem
from app.domains.escrow.models import EscrowTransaction
from app.domains.iam.models import StaffUser
from app.domains.partners.models import Partner, PartnerCommission
from app.domains.payments.models import BankTransfer, DriverWallet, WalletTransaction
from app.domains.support.models import SupportTicket, TicketEvent
from app.domains.users.models import DriverProfile, User


async def paid_amounts(
    db: AsyncSession, ids: Iterable[uuid.UUID] | None = None, before: date | None = None
) -> dict[uuid.UUID, Decimal]:
    stmt = select(CompanyEntry.bill_id, func.sum(CompanyEntry.amount)).where(
        live, CompanyEntry.bill_id.is_not(None)
    )
    if ids is not None:
        stmt = stmt.where(CompanyEntry.bill_id.in_(ids))
    if before is not None:
        stmt = stmt.where(CompanyEntry.occurred_on < before)
    rows = await db.execute(stmt.group_by(CompanyEntry.bill_id))
    return {bill: vnd(total) for bill, total in rows if bill is not None}


async def _adjusted(db: AsyncSession, ids: list[uuid.UUID]) -> set[uuid.UUID | None]:
    return set(
        await db.scalars(select(CompanyBill.adjusts_id).where(CompanyBill.adjusts_id.in_(ids)))
    )


async def bills_out(db: AsyncSession, rows: list[CompanyBill]) -> list[BillOut]:
    from app.domains.company.invoices import of_bills

    ids = [r.id for r in rows]
    paid, fixed = await paid_amounts(db, ids), await _adjusted(db, ids)
    invoiced = await of_bills(db, ids)
    out = []
    for r in rows:
        item = BillOut.model_validate(r)
        item.label = CATEGORIES[r.category][1]
        item.paid = paid.get(r.id, Decimal(0))
        item.invoice = invoiced.get(r.id)
        gone = r.voided_at or r.adjusts_id or r.id in fixed
        item.left = Decimal(0) if gone else r.amount - item.paid
        item.overdue = item.left > 0 and r.due_on is not None and r.due_on < today()
        out.append(item)
    return out


async def add_bill(db: AsyncSession, staff: StaffUser, body: BillIn) -> CompanyBill:
    assert_past(body.issued_on)
    await assert_open(db, body.issued_on)
    row = CompanyBill(**body.model_dump(), created_by=staff.id)
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


async def _locked_bill(db: AsyncSession, bill_id: uuid.UUID) -> CompanyBill:
    await lock_ledger(db)
    row = await db.get(CompanyBill, bill_id, populate_existing=True)
    if row is None:
        raise NotFoundError("Không tìm thấy hoá đơn này")
    if row.voided_at is not None:
        raise ConflictError("Hoá đơn này đã huỷ")
    if row.adjusts_id is not None or await _adjusted(db, [row.id]):
        raise ConflictError("Hoá đơn này đã điều chỉnh giảm hết, không trả hay huỷ nữa")
    return row


async def pay_bill(
    db: AsyncSession, staff: StaffUser, bill_id: uuid.UUID, body: BillPay
) -> CompanyBill:
    row = await _locked_bill(db, bill_id)
    left = row.amount - (await paid_amounts(db, [row.id])).get(row.id, Decimal(0))
    if body.amount > left:
        raise ConflictError("Số này lớn hơn phần còn lại của hoá đơn")
    verb = "Trả" if CATEGORIES[row.category][0] == EXPENSE else "Thu"
    await post(
        db,
        staff,
        category=row.category,
        amount=body.amount,
        occurred_on=body.paid_on,
        description=f"{verb} theo hoá đơn {row.invoice_no or ''}: {row.description}".replace(
            " :", ":"
        ),
        fund=await get_fund(db, body.fund_id),
        counterparty=row.counterparty,
        invoice_no=row.invoice_no,
        bill_id=row.id,
    )
    await db.commit()
    return row


async def void_bill(
    db: AsyncSession, staff: StaffUser, bill_id: uuid.UUID, reason: str
) -> CompanyBill:
    row = await _locked_bill(db, bill_id)
    if (await paid_amounts(db, [row.id])).get(row.id):
        raise ConflictError("Hoá đơn đã có tiền thu, trả. Huỷ các phiếu đó trước")
    boundary = await closed_after(db)
    paid_before = select(CompanyEntry.id).where(
        live, CompanyEntry.bill_id == row.id, CompanyEntry.occurred_on < boundary
    )
    if row.issued_on < boundary or await db.scalar(paid_before.limit(1)):
        db.add(
            CompanyBill(
                direction=row.direction,
                counterparty=row.counterparty,
                tax_code=row.tax_code,
                description=f"Điều chỉnh giảm hoá đơn {row.invoice_no or row.description}: {reason}"[
                    :300
                ],
                category=row.category,
                amount=-row.amount,
                vat_rate=row.vat_rate,
                vat_amount=-row.vat_amount if row.vat_amount is not None else None,
                invoice_no=row.invoice_no,
                issued_on=today(),
                created_by=staff.id,
                adjusts_id=row.id,
            )
        )
    else:
        row.voided_at, row.voided_by = datetime.now(timezone.utc), staff.id
        row.void_reason = reason
    await db.commit()
    return row


async def _pending(db: AsyncSession, taken: Decimal, category: str, label: str) -> list[DebtItem]:
    paid = await db.scalar(
        select(func.coalesce(func.sum(CompanyEntry.amount), 0)).where(
            live, CompanyEntry.category == category
        )
    )
    tickets = await db.execute(
        select(TicketEvent.ticket_id, User.full_name, TicketEvent.payload)
        .join(SupportTicket, SupportTicket.id == TicketEvent.ticket_id)
        .join(User, User.id == SupportTicket.subject_id)
        .where(
            TicketEvent.payload["payout"].as_string() == category,
            TicketEvent.ticket_id.not_in(
                select(CompanyEntry.source_id).where(CompanyEntry.source_kind == PAYOUT)
            ),
        )
    )
    out = [
        DebtItem(kind="payout", id=i, name=name, detail=label, amount=Decimal(p["amount"]))
        for i, name, p in tickets.tuples()
        if p
    ]
    rest = vnd(taken - (paid or 0)) - sum((x.amount for x in out), Decimal(0))
    detail = f"{label}, phiếu cũ không ghi số tiền"
    return [*out, DebtItem(kind="payout", name="Chưa rõ phiếu", detail=detail, amount=rest)]


async def debts(db: AsyncSession) -> DebtBoard:
    ours: list[DebtItem] = []
    theirs: list[DebtItem] = []
    found = await db.scalars(select(CompanyBill).where(CompanyBill.voided_at.is_(None)))
    for b in await bills_out(db, list(found)):
        item = DebtItem(
            kind="bill",
            id=b.id,
            name=b.counterparty,
            detail=f"{b.description}{f', hoá đơn {b.invoice_no}' if b.invoice_no else ''}",
            amount=b.left,
            due_on=b.due_on,
            overdue=b.overdue,
        )
        (ours if b.direction == "receivable" else theirs).append(item)

    balance = DriverWallet.available_balance + DriverWallet.pending_balance
    wallets = await db.execute(
        select(User.id, User.full_name, balance)
        .join(User, User.id == DriverWallet.driver_id)
        .where(balance != 0)
    )
    for driver, name, left in wallets.tuples():
        if left < 0:
            detail = "Hoa hồng tài xế còn nợ"
            ours.append(
                DebtItem(kind="driver_debt", id=driver, name=name, detail=detail, amount=-left)
            )
        else:
            theirs.append(
                DebtItem(
                    kind="driver_wallet", id=driver, name=name, detail="Tiền trong ví", amount=left
                )
            )
    advances = await db.execute(
        select(ApprovalRequest, StaffUser.full_name, func.sum(signed))
        .select_from(CompanyEntry)
        .join(CompanyFund, CompanyFund.id == CompanyEntry.fund_id)
        .join(ApprovalRequest, ApprovalRequest.id == CompanyEntry.request_id)
        .join(StaffUser, StaffUser.id == ApprovalRequest.requested_by)
        .where(live, CompanyFund.kind == "advance")
        .group_by(ApprovalRequest.id, StaffUser.full_name)
    )
    for request, name, left in advances.tuples():
        ours.append(
            DebtItem(
                kind="advance", id=request.id, name=name, detail=request.reason, amount=vnd(left)
            )
        )

    escrow, drivers = (
        await db.execute(
            select(func.coalesce(func.sum(DriverProfile.escrow_balance), 0), func.count()).where(
                DriverProfile.escrow_balance != 0
            )
        )
    ).one()
    theirs.append(
        DebtItem(
            kind="escrow", name="Ký quỹ giữ hộ", detail=f"{drivers} tài xế", amount=vnd(escrow)
        )
    )
    withdrawn = await db.scalar(
        select(func.coalesce(func.sum(WalletTransaction.amount), 0)).where(
            WalletTransaction.type == WalletTransactionType.PAYOUT_WITHDRAWAL
        )
    )
    refunded = await db.scalar(
        select(func.coalesce(func.sum(EscrowTransaction.amount), 0)).where(
            EscrowTransaction.type == EscrowTransactionType.REFUND,
            EscrowTransaction.processed_at.is_not(None),
        )
    )
    theirs += await _pending(db, withdrawn or Decimal(0), "driver_payout", "Tài xế rút tiền ví")
    theirs += await _pending(db, refunded or Decimal(0), "escrow_refund", "Hoàn ký quỹ")
    partners = await db.execute(
        select(Partner.id, Partner.name, func.sum(PartnerCommission.amount), func.count())
        .join(PartnerCommission, PartnerCommission.partner_id == Partner.id)
        .where(PartnerCommission.paid_at.is_(None))
        .group_by(Partner.id)
    )
    for partner, name, left, n in partners.tuples():
        theirs.append(
            DebtItem(
                kind="partner",
                id=partner,
                name=name,
                detail=f"Hoa hồng {n} chuyến",
                amount=vnd(left),
            )
        )
    loose = await db.execute(
        select(BankTransfer.id, BankTransfer.content, BankTransfer.amount).where(
            BankTransfer.matched.is_(False), BankTransfer.handled_at.is_(None)
        )
    )
    for transfer, content, left in loose.tuples():
        theirs.append(
            DebtItem(
                kind="loose", id=transfer, name="Tiền về chưa khớp", detail=content, amount=left
            )
        )

    def sort(items: list[DebtItem]) -> list[DebtItem]:
        return sorted(
            (x for x in items if x.amount != 0),
            key=lambda x: (not x.overdue, x.due_on or date.max, -x.amount),
        )

    ours, theirs = sort(ours), sort(theirs)
    return DebtBoard(
        owed_to_us=ours,
        we_owe=theirs,
        total_owed_to_us=sum((x.amount for x in ours), Decimal(0)),
        total_we_owe=sum((x.amount for x in theirs), Decimal(0)),
    )
