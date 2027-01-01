import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import UserRole
from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.core.pii import mask_phone
from app.core.timeutil import ensure_utc
from app.database import get_db
from app.deps import require_permission
from app.domains.chat import delivery as chat_delivery
from app.domains.chat import service as chat_service
from app.domains.chat.constants import MessageKind
from app.domains.chat.models import Conversation, ConversationMember, Message, MessageAttachment
from app.domains.chat.schemas import AttachmentOut, ConversationOut, MessageOut
from app.domains.iam import service as iam_service
from app.domains.iam.models import StaffUser
from app.domains.support import service
from app.domains.support.constants import (
    CLOSED_TICKET_STATUSES,
    NEEDS_REPLY,
    OPEN_TICKET_STATUSES,
    AgentStatus,
    SubjectType,
    TicketEventType,
    TicketTeam,
)
from app.domains.support.models import AgentPresence, SupportTicket, TicketEvent
from app.domains.support.schemas import (
    CannedResponseOut,
    CannedResponseRequest,
    ColleagueOut,
    NoteRequest,
    OpsCreateTicketRequest,
    OpsMessageOut,
    PastTicketOut,
    PresenceOut,
    PresenceRequest,
    ReopenRequest,
    ReplyRequest,
    ResolveRequest,
    SupportStatsOut,
    TicketCounts,
    TicketDetailOut,
    TicketEventOut,
    TicketPage,
    TicketRowOut,
    TicketTripOut,
    TransferRequest,
)
from app.domains.support.triage import TriageInput, triage
from app.domains.trips.models import Trip
from app.domains.users.models import User
from app.domains.users.search import user_matches

router = APIRouter(prefix="/ops/support", tags=["ops-support"])
chat_router = APIRouter(prefix="/ops/chat", tags=["ops-support"])


async def _rows(db: AsyncSession, tickets: list[SupportTicket]) -> list[TicketRowOut]:
    people = {
        u.id: u
        for u in await db.scalars(select(User).where(User.id.in_({t.subject_id for t in tickets})))
    }
    agents = await iam_service.names(db, (t.assigned_agent_id for t in tickets))
    last = await service.last_messages(db, (t.conversation_id for t in tickets))
    now = datetime.now(timezone.utc)
    out = []
    for t in tickets:
        row = TicketRowOut.model_validate(t)
        if (user := people.get(t.subject_id)) is not None:
            row.person_name = user.full_name
            row.person_phone_masked = mask_phone(user.phone)
        if t.assigned_agent_id is not None:
            row.agent_name = agents.get(t.assigned_agent_id)
        if t.conversation_id is not None and (m := last.get(t.conversation_id)) is not None:
            row.last_message = "Đã gửi ảnh" if m.kind is MessageKind.IMAGE else m.body[:160]
            row.last_message_at = m.created_at
            row.last_from_staff = m.sender_staff_id is not None
        row.overdue = (
            t.first_response_at is None
            and t.status in OPEN_TICKET_STATUSES
            and ensure_utc(t.sla_due_at) <= now
        )
        out.append(row)
    return out


async def _trip_of(db: AsyncSession, trip_id: uuid.UUID | None) -> TicketTripOut | None:
    trip = await db.get(Trip, trip_id) if trip_id else None
    if trip is None:
        return None
    rider = await db.get(User, trip.rider_id)
    driver = await db.get(User, trip.driver_id) if trip.driver_id else None
    return TicketTripOut(
        id=trip.id,
        status=trip.status.value,
        pickup_address=trip.pickup_address,
        dropoff_address=trip.stop_address or trip.dropoff_address,
        hire_minutes=trip.hire_minutes,
        requested_at=trip.requested_at,
        fare=trip.final_fare or trip.estimated_fare,
        rider_name=rider.full_name if rider else None,
        driver_name=driver.full_name if driver else None,
    )


def _uuid(value: object) -> uuid.UUID | None:
    return uuid.UUID(str(value)) if value else None


async def _detail(db: AsyncSession, ticket: SupportTicket, staff: StaffUser) -> TicketDetailOut:
    row = (await _rows(db, [ticket]))[0]
    events = list(
        await db.scalars(
            select(TicketEvent)
            .where(TicketEvent.ticket_id == ticket.id)
            .order_by(TicketEvent.created_at.asc(), TicketEvent.id.asc())
        )
    )
    opened = next((e.payload or {} for e in events if e.event_type is TicketEventType.CREATED), {})
    given = {
        e.id: _uuid(p.get("to_agent_id") or p.get("agent_id")) for e in events if (p := e.payload)
    }
    names = await iam_service.names(db, [*(e.actor_staff_id for e in events), *given.values()])
    past = await db.scalars(
        select(SupportTicket)
        .where(
            SupportTicket.subject_id == ticket.subject_id,
            SupportTicket.id != ticket.id,
            service.visible(staff),
        )
        .order_by(SupportTicket.created_at.desc())
        .limit(5)
    )
    suggested = None
    wrote = row.last_message is not None or not opened.get("follow_up")
    if ticket.status in NEEDS_REPLY and not row.last_from_staff and wrote:
        suggested = triage(
            TriageInput(
                ref=ticket.code,
                sender_type=ticket.subject_type.value,
                body=row.last_message or ticket.subject,
                received_at=row.last_message_at or ticket.created_at,
                category=ticket.category.value,
                priority=ticket.priority.value,
                customer_name=row.person_name,
            )
        ).draft_reply
    return TicketDetailOut(
        **row.model_dump(),
        by_system=opened.get("by_system"),
        follow_up=bool(opened.get("follow_up")),
        trip=await _trip_of(db, ticket.trip_id),
        events=[
            TicketEventOut(
                id=e.id,
                event_type=e.event_type,
                actor_name=names.get(e.actor_staff_id) if e.actor_staff_id else None,
                note=(e.payload or {}).get("note")
                or (
                    (e.payload or {}).get("reason")
                    if e.event_type in (TicketEventType.TRANSFERRED, TicketEventType.REOPENED)
                    else None
                ),
                to_name=names.get(to) if (to := given.get(e.id)) else None,
                to_team=(e.payload or {}).get("to_team"),
                created_at=e.created_at,
            )
            for e in events
        ],
        past=[PastTicketOut.model_validate(t) for t in past],
        suggested_reply=suggested,
    )


async def _open(db: AsyncSession, ticket_id: uuid.UUID, staff: StaffUser) -> SupportTicket:
    ticket = await service.get_ticket(db, ticket_id)
    service.assert_can_read(ticket, staff)
    return ticket


@router.get("/queue", response_model=TicketPage)
async def support_queue(
    view: Literal["todo", "mine", "waiting", "done"] = Query(default="todo"),
    team: TicketTeam | None = Query(default=None),
    q: str | None = Query(
        default=None, max_length=60, description="Mã phiếu, tên, số điện thoại hoặc nội dung"
    ),
    limit: int = Query(default=100, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission("support:ticket:write")),
) -> TicketPage:
    """Hàng đợi hỗ trợ, việc khẩn và sắp quá hạn lên đầu.

    Nhân sự không có quyền xem mọi hội thoại thì chỉ thấy phiếu của bộ phận mình và phiếu được
    giao cho mình. Lọc theo bộ phận thì phiếu giao cho mình vẫn hiện. Có `q` thì tìm trong mọi
    trạng thái và mọi bộ phận.
    """
    rows = await service.queue(db, staff, view=view, team=team, q=q, limit=limit)
    return TicketPage(
        counts=TicketCounts(**await service.counts(db, staff, team)), items=await _rows(db, rows)
    )


@router.post("/tickets", response_model=TicketDetailOut, status_code=201)
async def open_ticket_for_caller(
    body: OpsCreateTicketRequest,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission("support:ticket:write")),
) -> TicketDetailOut:
    """Mở phiếu thay người vừa gọi tới tổng đài. Người mở nhận phiếu luôn."""
    digits = "".join(c for c in body.phone if c.isdigit())
    if len(digits) < 9:
        raise AppError("Số điện thoại chưa đủ")
    user = await db.scalar(
        select(User).where(user_matches(digits), User.role == UserRole(body.role.value))
    )
    if user is None:
        raise NotFoundError(
            "Số này chưa có tài khoản ở app tài xế"
            if body.role is SubjectType.DRIVER
            else "Số này chưa có tài khoản ở app khách"
        )
    if body.trip_id is not None:
        trip = await db.get(Trip, body.trip_id)
        if trip is None or user.id not in (trip.rider_id, trip.driver_id):
            raise NotFoundError("Người này không có chuyến đó")
    ticket = await service.open_for_caller(
        db,
        staff,
        user=user,
        subject=body.subject,
        category=body.category,
        trip_id=body.trip_id,
        note=body.note,
    )
    return await _detail(db, ticket, staff)


@router.get("/colleagues", response_model=list[ColleagueOut])
async def colleagues(
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission("support:ticket:write")),
) -> list[ColleagueOut]:
    """Những người có thể nhận phiếu, để chuyển đúng người."""
    duty = {
        p.agent_id
        for p in await db.scalars(
            select(AgentPresence).where(AgentPresence.status == AgentStatus.AVAILABLE)
        )
    }
    people = await db.scalars(
        select(StaffUser).where(StaffUser.is_active.is_(True)).order_by(StaffUser.full_name)
    )
    return [
        ColleagueOut(
            id=p.id, full_name=p.full_name, roles=[r.code for r in p.roles], on_duty=p.id in duty
        )
        for p in people
        if iam_service.has_permission(p, "support:ticket:write")
    ]


@router.get("/tickets/{ticket_id}", response_model=TicketDetailOut)
async def get_ticket(
    ticket_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission("support:ticket:write")),
) -> TicketDetailOut:
    """Phiếu kèm người gửi, chuyến liên quan, dấu vết xử lý và các phiếu trước đó."""
    return await _detail(db, await _open(db, ticket_id, staff), staff)


@router.post("/tickets/{ticket_id}/note", response_model=TicketDetailOut)
async def note_ticket(
    ticket_id: uuid.UUID,
    body: NoteRequest,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission("support:ticket:write")),
) -> TicketDetailOut:
    """Ghi chú nội bộ. Khách và tài xế không thấy."""
    ticket = await _open(db, ticket_id, staff)
    await service.add_note(db, ticket, staff, body.note)
    return await _detail(db, ticket, staff)


@router.post("/tickets/{ticket_id}/claim", response_model=TicketDetailOut)
async def claim_ticket(
    ticket_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission("support:ticket:write")),
) -> TicketDetailOut:
    ticket = await _open(db, ticket_id, staff)
    return await _detail(db, await service.claim(db, ticket, staff), staff)


@router.post("/tickets/{ticket_id}/transfer", response_model=TicketDetailOut)
async def transfer_ticket(
    ticket_id: uuid.UUID,
    body: TransferRequest,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission("support:ticket:write")),
) -> TicketDetailOut:
    ticket = await _open(db, ticket_id, staff)
    to_agent = None
    if body.to_agent_id is not None:
        to_agent = await db.get(StaffUser, body.to_agent_id)
        if (
            to_agent is None
            or not to_agent.is_active
            or not iam_service.has_permission(to_agent, "support:ticket:write")
        ):
            raise NotFoundError("Không tìm thấy nhân sự nhận việc")
    ticket = await service.transfer(
        db, ticket, actor=staff, to_agent=to_agent, to_team=body.to_team, reason=body.reason
    )
    return await _detail(db, ticket, staff)


@router.post("/tickets/{ticket_id}/reply", response_model=MessageOut)
async def reply_ticket(
    ticket_id: uuid.UUID,
    body: ReplyRequest,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission("support:ticket:write")),
) -> MessageOut:
    """Trả lời khách ngay trong màn hình ticket, và ĐÓNG ĐỒNG HỒ SLA bằng chính lần đó.

    Tách hai việc này ra hai thao tác là mời người ta quên thao tác thứ hai — rồi báo cáo SLA
    hiển thị "chưa phản hồi" cho những ticket đã được trả lời từ lâu.
    """
    ticket = await _open(db, ticket_id, staff)
    if ticket.conversation_id is None:
        raise NotFoundError("Phiếu này không có hội thoại đi kèm")
    if ticket.status in CLOSED_TICKET_STATUSES:
        raise ConflictError("Phiếu đã đóng. Mở lại trước khi trả lời")

    conversation = await chat_service.get_conversation(db, ticket.conversation_id)
    await chat_service.agent_join(db, conversation, staff)
    message, created = await chat_service.send_message(
        db, conversation, body=body.body, sender_staff=staff, client_msg_id=body.client_msg_id
    )
    if created:
        await chat_delivery.deliver(db, message)
    if ticket.assigned_agent_id is None:
        await service.claim(db, ticket, staff)
    await service.on_staff_reply(db, ticket, staff)
    return MessageOut.model_validate(message)


@router.post("/tickets/{ticket_id}/resolve", response_model=TicketDetailOut)
async def resolve_ticket(
    ticket_id: uuid.UUID,
    body: ResolveRequest,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission("support:ticket:write")),
) -> TicketDetailOut:
    ticket = await _open(db, ticket_id, staff)
    ticket = await service.resolve(db, ticket, actor=staff, note=body.note)
    if ticket.conversation_id is not None:
        conversation = await chat_service.get_conversation(db, ticket.conversation_id)
        if chat_service.active_member(conversation, staff=staff) is not None:
            await chat_service.agent_leave(db, conversation, staff)
            await chat_delivery.announce_latest(db, conversation)
    return await _detail(db, ticket, staff)


@router.post("/tickets/{ticket_id}/reopen", response_model=TicketDetailOut)
async def reopen_ticket(
    ticket_id: uuid.UUID,
    body: ReopenRequest,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission("support:ticket:write")),
) -> TicketDetailOut:
    ticket = await _open(db, ticket_id, staff)
    return await _detail(
        db, await service.reopen(db, ticket, actor=staff, reason=body.reason), staff
    )


@router.get("/presence", response_model=PresenceOut | None)
async def my_presence(
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission("support:ticket:write")),
) -> PresenceOut | None:
    presence = await db.scalar(select(AgentPresence).where(AgentPresence.agent_id == staff.id))
    return PresenceOut.model_validate(presence) if presence else None


@router.post("/presence", response_model=PresenceOut)
async def set_presence(
    body: PresenceRequest,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission("support:ticket:write")),
) -> PresenceOut:
    """Agent bật/tắt trực. Cũng là nhịp "tôi còn sống" cho job bàn giao ca."""
    presence = await service.set_presence(
        db, staff, status=body.status, team=body.team, max_chats=body.max_chats
    )
    return PresenceOut.model_validate(presence)


@router.get("/stats", response_model=SupportStatsOut)
async def support_stats(
    days: int = Query(default=30, ge=1, le=180),
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission("analytics:report:read")),
) -> SupportStatsOut:
    """Chất lượng hỗ trợ theo từng người: phản hồi đầu, thời gian xử lý, tỷ lệ mở lại, đúng hạn."""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    return SupportStatsOut.model_validate(await service.performance(db, since=since))


@router.get("/canned-responses", response_model=list[CannedResponseOut])
async def list_canned(
    team: TicketTeam | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission("support:ticket:write")),
) -> list[CannedResponseOut]:
    rows = await service.list_canned(db, team=team)
    return [CannedResponseOut.model_validate(c) for c in rows]


@router.put("/canned-responses", response_model=CannedResponseOut)
async def upsert_canned(
    body: CannedResponseRequest,
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(service.READ_ALL)),
) -> CannedResponseOut:
    """Sửa mẫu là việc của trưởng nhóm: một câu trả lời sai gửi cho hàng nghìn khách."""
    mau = await service.upsert_canned(
        db,
        team=body.team,
        title=body.title,
        body=body.body,
        shortcut=body.shortcut,
        is_active=body.is_active,
    )
    return CannedResponseOut.model_validate(mau)


@chat_router.get("/search", response_model=list[ConversationOut])
async def search_conversations(
    user_id: uuid.UUID | None = Query(default=None),
    trip_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _: StaffUser = Depends(require_permission(service.READ_ALL)),
) -> list[ConversationOut]:
    """Tra lịch sử chat phục vụ khiếu nại (P2-18).

    Đòi `read_all` chứ không phải `read_own`: đây là đọc hội thoại của người khác, và mỗi lần
    gọi đều nằm trong audit log qua middleware.
    """
    stmt = select(Conversation)
    if trip_id is not None:
        stmt = stmt.where(Conversation.trip_id == trip_id)
    if user_id is not None:
        stmt = stmt.where(
            Conversation.id.in_(
                select(ConversationMember.conversation_id).where(
                    ConversationMember.user_id == user_id
                )
            )
        )
    stmt = stmt.order_by(Conversation.last_message_at.desc().nullslast()).limit(limit)
    rows = (await db.execute(stmt)).scalars().all()
    return [ConversationOut.model_validate(c) for c in rows]


@chat_router.get("/conversations/{conversation_id}/messages", response_model=list[OpsMessageOut])
async def read_conversation(
    conversation_id: uuid.UUID,
    limit: int = Query(default=100, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission("support:ticket:write")),
) -> list[OpsMessageOut]:
    """Đọc nội dung một hội thoại từ Console, cùng ranh giới quyền với phiếu chứa hội thoại đó."""
    conversation = await chat_service.get_conversation(db, conversation_id)
    await service.assert_can_read_conversation(db, conversation.id, staff)
    rows = (
        (
            await db.execute(
                select(Message)
                .where(Message.conversation_id == conversation.id)
                .order_by(Message.created_at.desc(), Message.id.desc())
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    staff_by_id = await iam_service.names(db, (m.sender_staff_id for m in rows))
    user_ids = {m.sender_user_id for m in rows if m.sender_user_id}
    users = {u.id: u.full_name for u in await db.scalars(select(User).where(User.id.in_(user_ids)))}
    out = []
    for m in reversed(rows):
        item = OpsMessageOut.model_validate(m)
        if m.sender_staff_id:
            item.sender_name = staff_by_id.get(m.sender_staff_id)
        elif m.sender_user_id:
            item.sender_name = users.get(m.sender_user_id)
        out.append(item)
    return out


@chat_router.get("/attachments/{attachment_id}", response_model=AttachmentOut)
async def read_attachment(
    attachment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    staff: StaffUser = Depends(require_permission("support:ticket:write")),
) -> AttachmentOut:
    """Xem ảnh khách gửi: cùng ranh giới quyền với đọc tin, URL có hạn 15 phút."""
    attachment = await db.get(MessageAttachment, attachment_id)
    if attachment is None:
        raise NotFoundError("Không tìm thấy tệp đính kèm")
    await service.assert_can_read_conversation(db, attachment.conversation_id, staff)
    out = AttachmentOut.model_validate(attachment)
    out.download_url = await chat_service.attachment_download_url(db, attachment)
    return out
