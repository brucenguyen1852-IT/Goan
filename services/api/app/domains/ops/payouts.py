import logging
import uuid
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import alerts
from app.core.constants import EscrowTransactionType, WalletTransactionType
from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.domains.chat import delivery as chat_delivery
from app.domains.chat import service as chat_service
from app.domains.company import ledger
from app.domains.company.models import CompanyEntry
from app.domains.escrow.models import EscrowTransaction
from app.domains.iam.models import StaffUser
from app.domains.payments.models import WalletTransaction
from app.domains.support import service as support_service
from app.domains.support.constants import CLOSED_TICKET_STATUSES
from app.domains.support.models import SupportTicket, TicketEvent
from app.domains.users.models import User

logger = logging.getLogger("goan.finance")

LABELS = {"driver_payout": "Trả tiền ví cho", "escrow_refund": "Hoàn ký quỹ cho"}
OPENED_WITHIN = timedelta(hours=1)


async def _what(
    db: AsyncSession, ticket: SupportTicket, payload: dict, typed: Decimal | None
) -> tuple[str, Decimal]:
    if payload.get("payout") in LABELS:
        amount = Decimal(payload["amount"])
        if typed is not None and typed != amount:
            raise ConflictError(f"Phiếu này là {ledger.dong(amount)}, không phải số vừa nhập")
        return payload["payout"], amount
    if typed is None:
        raise AppError("Phiếu cũ không ghi sẵn số tiền. Nhập số tiền trên phiếu")
    since = ticket.created_at - OPENED_WITHIN
    tx, es = WalletTransaction, EscrowTransaction
    if await db.scalar(
        select(tx.id).where(
            tx.driver_id == ticket.subject_id,
            tx.type == WalletTransactionType.PAYOUT_WITHDRAWAL,
            tx.amount == typed,
            tx.created_at.between(since, ticket.created_at),
        )
    ):
        return "driver_payout", typed
    if await db.scalar(
        select(es.id).where(
            es.driver_id == ticket.subject_id,
            es.type == EscrowTransactionType.REFUND,
            es.amount == typed,
            es.processed_at.between(since, ticket.created_at),
        )
    ):
        return "escrow_refund", typed
    raise ConflictError("Không có lần rút tiền hay hoàn ký quỹ nào khớp số tiền này")


async def record(
    db: AsyncSession,
    staff: StaffUser,
    ticket_id: uuid.UUID,
    typed: Decimal | None,
    fund_id: uuid.UUID | None,
    paid_on: date | None,
) -> CompanyEntry:
    await ledger.lock_ledger(db)
    ticket = await db.scalar(
        select(SupportTicket).where(SupportTicket.id == ticket_id).with_for_update()
    )
    payload = await db.scalar(
        select(TicketEvent.payload).where(
            TicketEvent.ticket_id == ticket_id,
            TicketEvent.payload["by_system"].as_boolean().is_(True),
        )
    )
    if ticket is None or payload is None:
        raise NotFoundError("Không tìm thấy phiếu rút tiền này")
    if await db.scalar(
        select(CompanyEntry.id).where(
            CompanyEntry.source_kind == ledger.PAYOUT, CompanyEntry.source_id == ticket_id
        )
    ):
        raise ConflictError("Phiếu này đã ghi chuyển tiền rồi")
    category, amount = await _what(db, ticket, payload, typed)
    day = paid_on or ledger.today()
    if day < ledger.local_date(ticket.created_at):
        raise AppError("Ngày chuyển không được trước ngày mở phiếu")
    driver = await db.get_one(User, ticket.subject_id)
    entry = await ledger.post(
        db,
        staff,
        category=category,
        amount=amount,
        occurred_on=day,
        description=f"{LABELS[category]} {driver.full_name}, phiếu {ticket.code}",
        fund=await ledger.get_fund(db, fund_id),
        counterparty=driver.full_name,
        source_kind=ledger.PAYOUT,
        source_id=ticket.id,
    )
    await db.commit()
    return entry


async def answer(
    db: AsyncSession, staff: StaffUser, ticket_id: uuid.UUID, entry: CompanyEntry
) -> bool:
    text = f"GoAn đã chuyển {ledger.dong(entry.amount)} vào tài khoản của bạn ngày {entry.occurred_on:%d/%m/%Y}."
    try:
        ticket = await db.get_one(SupportTicket, ticket_id)
        if ticket.status in CLOSED_TICKET_STATUSES:
            return True
        if ticket.conversation_id is not None:
            conversation = await chat_service.get_conversation(db, ticket.conversation_id)
            await chat_service.agent_join(db, conversation, staff)
            message, _ = await chat_service.send_message(
                db, conversation, body=text, sender_staff=staff
            )
            await chat_delivery.deliver(db, message)
            await support_service.on_staff_reply(db, ticket, staff)
        await support_service.resolve(db, ticket, actor=staff, note=text)
        if ticket.conversation_id is not None:
            await chat_service.agent_leave(db, conversation, staff)
        return True
    except Exception as exc:
        await db.rollback()
        alerts.report(exc, "đã ghi chuyển tiền cho tài xế nhưng chưa trả lời được trong phiếu")
        logger.exception("payout_answer_failed ticket_id=%s", ticket_id)
        return False
