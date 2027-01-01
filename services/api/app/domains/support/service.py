from __future__ import annotations

import contextlib
import logging
import uuid
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import ColumnElement, and_, case, func, or_, select, true
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError, PermissionDeniedError
from app.core.logging import log_event
from app.domains.chat import service as chat_service
from app.domains.chat.constants import ConversationKind, MemberRole, MessageKind
from app.domains.chat.models import Conversation, ConversationMember, Message
from app.domains.iam import service as iam_service
from app.domains.iam.models import StaffUser
from app.domains.support.constants import (
    CLOSED_TICKET_STATUSES,
    DEFAULT_TEAM,
    MIN_PRIORITY,
    NEEDS_REPLY,
    OPEN_TICKET_STATUSES,
    PRIORITY_ORDER,
    AgentStatus,
    SubjectType,
    TicketCategory,
    TicketEventType,
    TicketPriority,
    TicketStatus,
    TicketTeam,
)
from app.domains.support.models import AgentPresence, CannedResponse, SupportTicket, TicketEvent
from app.domains.users.models import User
from app.domains.users.search import like_text, user_matches

logger = logging.getLogger("goan.support")

READ_ALL = "support:conversation:read_all"
TEAM_ACCESS = {"driver:profile:approve": TicketTeam.DRIVER_OPS}


def _visible_teams(staff: StaffUser) -> tuple[TicketTeam, ...] | None:
    if iam_service.has_permission(staff, READ_ALL):
        return None
    return tuple(t for perm, t in TEAM_ACCESS.items() if iam_service.has_permission(staff, perm))


def _on_team(staff: StaffUser, team: TicketTeam) -> bool:
    teams = _visible_teams(staff)
    return iam_service.has_permission(staff, "support:ticket:write") and (
        teams is None or team in teams
    )


def visible(staff: StaffUser) -> ColumnElement[bool]:
    teams = _visible_teams(staff)
    if teams is None:
        return true()
    return or_(SupportTicket.assigned_agent_id == staff.id, SupportTicket.team.in_(teams))


async def _next_code(db: AsyncSession, moment: datetime) -> str:
    ngay = moment.astimezone(timezone.utc).strftime("%y%m%d")
    tien_to = f"GA-{ngay}-"
    dem = (
        await db.execute(
            select(func.count())
            .select_from(SupportTicket)
            .where(SupportTicket.code.like(f"{tien_to}%"))
        )
    ).scalar_one()
    return f"{tien_to}{dem + 1:04d}"


def sla_due_at(priority: TicketPriority, *, now: datetime | None = None) -> datetime:
    phut = get_settings().SLA_FIRST_RESPONSE_MINUTES.get(priority.value, 60)
    return (now or datetime.now(timezone.utc)) + timedelta(minutes=phut)


def effective_priority(category: TicketCategory, requested: TicketPriority) -> TicketPriority:
    san = MIN_PRIORITY.get(category)
    if san is None:
        return requested
    return max(requested, san, key=PRIORITY_ORDER.index)


def record_event(
    db: AsyncSession,
    ticket: SupportTicket,
    event_type: TicketEventType,
    *,
    actor: StaffUser | None = None,
    **payload: object,
) -> TicketEvent:
    su_kien = TicketEvent(
        ticket_id=ticket.id,
        actor_staff_id=actor.id if actor else None,
        event_type=event_type,
        payload=dict(payload) or None,
    )
    db.add(su_kien)
    return su_kien


async def pick_agent(
    db: AsyncSession, *, team: TicketTeam, subject_id: uuid.UUID
) -> StaffUser | None:
    ung_vien = list(
        (
            await db.execute(
                select(AgentPresence).where(
                    AgentPresence.team == team,
                    AgentPresence.status == AgentStatus.AVAILABLE,
                    AgentPresence.active_chats < AgentPresence.max_chats,
                )
            )
        )
        .scalars()
        .all()
    )
    if not ung_vien:
        return None

    quen_viec = set(
        (
            await db.execute(
                select(SupportTicket.assigned_agent_id).where(
                    SupportTicket.subject_id == subject_id,
                    SupportTicket.assigned_agent_id.is_not(None),
                )
            )
        )
        .scalars()
        .all()
    )
    ung_vien.sort(key=lambda p: (p.agent_id not in quen_viec, p.active_chats))
    for p in ung_vien:
        agent = await db.get(StaffUser, p.agent_id)
        if agent is not None and agent.is_active and _on_team(agent, team):
            return agent
    return None


async def _presence_of(db: AsyncSession, agent_id: uuid.UUID) -> AgentPresence | None:
    return (
        await db.execute(
            select(AgentPresence)
            .where(AgentPresence.agent_id == agent_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()


async def set_presence(
    db: AsyncSession,
    staff: StaffUser,
    *,
    status: AgentStatus,
    team: TicketTeam = TicketTeam.CS,
    max_chats: int | None = None,
) -> AgentPresence:
    if not _on_team(staff, team):
        raise PermissionDeniedError("Bạn không trực được bộ phận này")
    presence = await _presence_of(db, staff.id)
    if presence is None:
        presence = AgentPresence(
            agent_id=staff.id,
            team=team,
            max_chats=max_chats or get_settings().AGENT_DEFAULT_MAX_CHATS,
        )
        try:
            async with db.begin_nested():
                db.add(presence)
        except IntegrityError:
            presence = await db.scalar(
                select(AgentPresence).where(AgentPresence.agent_id == staff.id)
            )
            if presence is None:
                raise
    presence.status = status
    presence.team = team
    if max_chats is not None:
        presence.max_chats = max_chats
    presence.last_seen_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(presence)
    return presence


async def _assign(
    db: AsyncSession, ticket: SupportTicket, agent: StaffUser, *, actor: StaffUser | None = None
) -> None:
    truoc = ticket.assigned_agent_id
    for agent_id in sorted({truoc or agent.id, agent.id}):
        await _presence_of(db, agent_id)
    if truoc and truoc != agent.id:
        cu = await _presence_of(db, truoc)
        if cu is not None and cu.active_chats > 0:
            cu.active_chats -= 1
    ticket.assigned_agent_id = agent.id
    ticket.status = TicketStatus.ASSIGNED
    moi = await _presence_of(db, agent.id)
    if moi is not None and truoc != agent.id:
        moi.active_chats += 1
    record_event(
        db,
        ticket,
        TicketEventType.ASSIGNED,
        actor=actor,
        agent_id=str(agent.id),
        previous_agent_id=str(truoc) if truoc else None,
    )


async def create_ticket(
    db: AsyncSession,
    *,
    user: User,
    subject: str,
    category: TicketCategory,
    priority: TicketPriority = TicketPriority.NORMAL,
    trip_id: uuid.UUID | None = None,
    body: str | None = None,
    auto_assign: bool = True,
    by_system: bool = False,
    follow_up: bool = False,
    payout: dict[str, Any] | None = None,
) -> SupportTicket:
    from app.core.constants import UserRole
    from app.domains.loyalty.service import has_priority_support

    now = datetime.now(timezone.utc)
    user_id = user.id
    muc = effective_priority(category, priority)
    if muc in (TicketPriority.LOW, TicketPriority.NORMAL) and await has_priority_support(db, user):
        muc = TicketPriority.HIGH
    doi = DEFAULT_TEAM[category]

    ticket = SupportTicket(
        subject_type=SubjectType.DRIVER if user.role is UserRole.DRIVER else SubjectType.RIDER,
        subject_id=user_id,
        trip_id=trip_id,
        category=category,
        priority=muc,
        team=doi,
        subject=subject,
        sla_due_at=sla_due_at(muc, now=now),
    )
    for attempt in range(20):
        ticket.code = await _next_code(db, now)
        try:
            async with db.begin_nested():
                db.add(ticket)
            break
        except IntegrityError:
            if attempt == 19:
                raise

    conversation = Conversation(kind=ConversationKind.SUPPORT, subject=subject)
    db.add(conversation)
    await db.flush()
    db.add(
        ConversationMember(
            conversation_id=conversation.id,
            user_id=user.id,
            role=MemberRole.DRIVER if user.role is UserRole.DRIVER else MemberRole.RIDER,
        )
    )
    ticket.conversation_id = conversation.id

    record_event(
        db,
        ticket,
        TicketEventType.CREATED,
        category=category.value,
        priority=muc.value,
        by_system=by_system,
        follow_up=follow_up,
        **(payout or {}),
    )
    agent = await pick_agent(db, team=doi, subject_id=user.id) if auto_assign else None
    if agent is not None:
        await _assign(db, ticket, agent)

    await db.commit()
    await db.refresh(ticket)

    if body:
        await db.refresh(conversation)
        await chat_service.send_message(
            db,
            conversation,
            body=body,
            sender_user=None if follow_up else user,
            kind=MessageKind.SYSTEM if follow_up else MessageKind.TEXT,
        )

    log_event(
        logger,
        "support_ticket_created",
        ticket_id=str(ticket.id),
        code=ticket.code,
        priority=muc.value,
        team=doi.value,
        assigned=bool(agent),
    )
    return ticket


async def get_ticket(db: AsyncSession, ticket_id: uuid.UUID) -> SupportTicket:
    ticket = await db.get(SupportTicket, ticket_id)
    if ticket is None:
        raise NotFoundError("Không tìm thấy phiếu")
    return ticket


VIEWS: dict[str, Callable[[StaffUser], ColumnElement[bool]]] = {
    "todo": lambda _: SupportTicket.status.in_(NEEDS_REPLY),
    "mine": lambda s: and_(
        SupportTicket.status.in_(OPEN_TICKET_STATUSES), SupportTicket.assigned_agent_id == s.id
    ),
    "waiting": lambda _: SupportTicket.status == TicketStatus.WAITING_CUSTOMER,
    "done": lambda _: SupportTicket.status.in_(CLOSED_TICKET_STATUSES),
}


def _of_team(staff: StaffUser, team: TicketTeam | None) -> ColumnElement[bool]:
    if team is None:
        return true()
    return or_(SupportTicket.team == team, SupportTicket.assigned_agent_id == staff.id)


async def queue(
    db: AsyncSession,
    staff: StaffUser,
    *,
    view: str = "todo",
    team: TicketTeam | None = None,
    q: str | None = None,
    limit: int = 100,
) -> list[SupportTicket]:
    stmt = select(SupportTicket).where(visible(staff))
    if q and q.strip():
        like = like_text(q)
        stmt = stmt.where(
            or_(
                SupportTicket.code.ilike(like),
                SupportTicket.subject.ilike(like),
                SupportTicket.subject_id.in_(select(User.id).where(user_matches(q))),
            )
        ).order_by(SupportTicket.created_at.desc())
    else:
        stmt = stmt.where(VIEWS[view](staff), _of_team(staff, team))
        if view == "done":
            stmt = stmt.order_by(SupportTicket.resolved_at.desc().nulls_last())
        else:
            stmt = stmt.order_by(
                case((SupportTicket.priority == TicketPriority.URGENT, 0), else_=1),
                case((SupportTicket.first_response_at.is_(None), 0), else_=1),
                SupportTicket.sla_due_at.asc(),
            )
    return list((await db.execute(stmt.limit(limit))).scalars().all())


async def counts(
    db: AsyncSession, staff: StaffUser, team: TicketTeam | None = None
) -> dict[str, int]:
    async def n(*where: ColumnElement[bool]) -> int:
        return int(
            await db.scalar(
                select(func.count())
                .select_from(SupportTicket)
                .where(visible(staff), _of_team(staff, team), *where)
            )
            or 0
        )

    now = datetime.now(timezone.utc)
    return {
        "todo": await n(VIEWS["todo"](staff)),
        "mine": await n(VIEWS["mine"](staff)),
        "waiting": await n(VIEWS["waiting"](staff)),
        "overdue": await n(
            VIEWS["todo"](staff),
            SupportTicket.first_response_at.is_(None),
            SupportTicket.sla_due_at <= now,
        ),
    }


async def last_messages(db: AsyncSession, ids: Iterable[uuid.UUID | None]) -> dict:
    wanted = {i for i in ids if i is not None}
    if not wanted:
        return {}
    newest = (
        select(Message.conversation_id, func.max(Message.created_at).label("at"))
        .where(Message.conversation_id.in_(wanted), Message.kind != MessageKind.SYSTEM)
        .group_by(Message.conversation_id)
        .subquery()
    )
    rows = await db.scalars(
        select(Message).join(
            newest,
            and_(
                Message.conversation_id == newest.c.conversation_id,
                Message.created_at == newest.c.at,
            ),
        )
    )
    return {m.conversation_id: m for m in rows}


async def open_for_caller(
    db: AsyncSession,
    staff: StaffUser,
    *,
    user: User,
    subject: str,
    category: TicketCategory,
    trip_id: uuid.UUID | None,
    note: str,
) -> SupportTicket:
    ticket = await create_ticket(
        db, user=user, subject=subject, category=category, trip_id=trip_id, auto_assign=False
    )
    await _assign(db, ticket, staff, actor=staff)
    ticket.first_response_at = datetime.now(timezone.utc)
    record_event(db, ticket, TicketEventType.FIRST_RESPONSE, actor=staff)
    record_event(db, ticket, TicketEventType.NOTE, actor=staff, note=note.strip())
    await db.commit()
    await db.refresh(ticket)
    return ticket


async def claim(db: AsyncSession, ticket: SupportTicket, staff: StaffUser) -> SupportTicket:
    await db.refresh(ticket, with_for_update=True)
    if ticket.status in CLOSED_TICKET_STATUSES:
        raise ConflictError("Phiếu đã đóng, không nhận lại được")
    if ticket.assigned_agent_id == staff.id:
        return ticket
    if ticket.assigned_agent_id is not None:
        raise ConflictError("Phiếu đã có người nhận")
    await _assign(db, ticket, staff, actor=staff)
    await db.commit()
    await db.refresh(ticket)
    return ticket


async def transfer(
    db: AsyncSession,
    ticket: SupportTicket,
    *,
    actor: StaffUser,
    to_agent: StaffUser | None = None,
    to_team: TicketTeam | None = None,
    reason: str,
) -> SupportTicket:
    await db.refresh(ticket, with_for_update=True)
    if ticket.status in CLOSED_TICKET_STATUSES:
        raise ConflictError("Phiếu đã đóng, không chuyển được")
    if to_agent is None and to_team is None:
        raise ConflictError("Chọn người hoặc bộ phận nhận phiếu")

    doi_cu = ticket.team
    if to_team is not None and to_team != ticket.team:
        ticket.team = to_team
        if to_agent is None and ticket.assigned_agent_id is not None:
            cu = await _presence_of(db, ticket.assigned_agent_id)
            if cu is not None and cu.active_chats > 0:
                cu.active_chats -= 1
            ticket.assigned_agent_id = None
            ticket.status = TicketStatus.NEW

    if to_agent is not None:
        await _assign(db, ticket, to_agent, actor=actor)

    record_event(
        db,
        ticket,
        TicketEventType.TRANSFERRED,
        actor=actor,
        reason=reason,
        from_team=doi_cu.value,
        to_team=ticket.team.value,
        to_agent_id=str(to_agent.id) if to_agent else None,
    )
    await db.commit()
    await db.refresh(ticket)
    log_event(
        logger, "support_ticket_transferred", ticket_id=str(ticket.id), to_team=ticket.team.value
    )
    return ticket


async def resolve(
    db: AsyncSession, ticket: SupportTicket, *, actor: StaffUser, note: str
) -> SupportTicket:
    await db.refresh(ticket, with_for_update=True)
    if ticket.status in CLOSED_TICKET_STATUSES:
        raise ConflictError("Phiếu đã đóng")
    ticket.status = TicketStatus.RESOLVED
    ticket.resolved_at = datetime.now(timezone.utc)
    ticket.resolution_note = note
    if ticket.assigned_agent_id is not None:
        presence = await _presence_of(db, ticket.assigned_agent_id)
        if presence is not None and presence.active_chats > 0:
            presence.active_chats -= 1
    record_event(db, ticket, TicketEventType.RESOLVED, actor=actor, note=note)
    await db.commit()
    await db.refresh(ticket)
    log_event(logger, "support_ticket_resolved", ticket_id=str(ticket.id))
    return ticket


async def reopen(
    db: AsyncSession, ticket: SupportTicket, *, reason: str, actor: StaffUser | None = None
) -> SupportTicket:
    await db.refresh(ticket, with_for_update=True)
    if ticket.status not in CLOSED_TICKET_STATUSES:
        raise ConflictError("Phiếu đang mở")
    ticket.status = TicketStatus.ASSIGNED if ticket.assigned_agent_id else TicketStatus.NEW
    ticket.resolved_at = None
    ticket.reopened_count += 1
    ticket.first_response_at = None
    ticket.sla_due_at = sla_due_at(ticket.priority)
    if ticket.assigned_agent_id is not None:
        presence = await _presence_of(db, ticket.assigned_agent_id)
        if presence is not None:
            presence.active_chats += 1
    record_event(db, ticket, TicketEventType.REOPENED, actor=actor, reason=reason)
    await db.commit()
    await db.refresh(ticket)
    return ticket


async def on_customer_message(db: AsyncSession, conversation_id: uuid.UUID) -> None:
    ticket = await db.scalar(
        select(SupportTicket).where(SupportTicket.conversation_id == conversation_id)
    )
    if ticket is None:
        return
    if ticket.status in CLOSED_TICKET_STATUSES:
        with contextlib.suppress(ConflictError):
            await reopen(db, ticket, reason="Khách nhắn tiếp sau khi kết luận")
    elif ticket.status is TicketStatus.WAITING_CUSTOMER:
        ticket.status = TicketStatus.ASSIGNED if ticket.assigned_agent_id else TicketStatus.NEW
        await db.commit()


async def on_staff_reply(db: AsyncSession, ticket: SupportTicket, staff: StaffUser) -> None:
    if ticket.first_response_at is None:
        ticket.first_response_at = datetime.now(timezone.utc)
        record_event(db, ticket, TicketEventType.FIRST_RESPONSE, actor=staff)
    ticket.status = TicketStatus.WAITING_CUSTOMER
    await db.commit()
    await db.refresh(ticket)


async def add_note(db: AsyncSession, ticket: SupportTicket, staff: StaffUser, body: str) -> None:
    record_event(db, ticket, TicketEventType.NOTE, actor=staff, note=body.strip())
    await db.commit()


async def escalate_overdue(db: AsyncSession, *, now: datetime | None = None) -> int:
    moment = now or datetime.now(timezone.utc)
    stmt = select(SupportTicket).where(
        SupportTicket.status.in_((TicketStatus.NEW, TicketStatus.ASSIGNED)),
        SupportTicket.first_response_at.is_(None),
        SupportTicket.sla_due_at <= moment,
    )
    dem = 0
    for ticket in (await db.execute(stmt)).scalars().all():
        ticket.status = TicketStatus.ESCALATED
        record_event(
            db,
            ticket,
            TicketEventType.ESCALATED,
            reason="sla_first_response_overdue",
            sla_due_at=ticket.sla_due_at.isoformat(),
        )
        dem += 1
    if dem:
        await db.commit()
        log_event(logger, "support_tickets_escalated", count=dem)
    return dem


async def release_offline_agents(db: AsyncSession, *, now: datetime | None = None) -> int:
    settings = get_settings()
    moment = now or datetime.now(timezone.utc)
    cutoff = moment - timedelta(minutes=settings.AGENT_OFFLINE_RELEASE_MINUTES)

    stmt = select(AgentPresence).where(
        or_(
            AgentPresence.status == AgentStatus.OFFLINE,
            AgentPresence.last_seen_at.is_(None),
            AgentPresence.last_seen_at <= cutoff,
        )
    )
    dem = 0
    for presence in (await db.execute(stmt)).scalars().all():
        moc = presence.last_seen_at
        if moc is not None and moc.tzinfo is None:
            moc = moc.replace(tzinfo=timezone.utc)
        if presence.status is not AgentStatus.OFFLINE and (moc is None or moc > cutoff):
            continue
        tickets = (
            (
                await db.execute(
                    select(SupportTicket).where(
                        SupportTicket.assigned_agent_id == presence.agent_id,
                        SupportTicket.status.in_(OPEN_TICKET_STATUSES),
                    )
                )
            )
            .scalars()
            .all()
        )
        for ticket in tickets:
            ticket.assigned_agent_id = None
            if ticket.status is not TicketStatus.WAITING_CUSTOMER:
                ticket.status = TicketStatus.NEW
            record_event(
                db,
                ticket,
                TicketEventType.RELEASED,
                reason="agent_offline",
                agent_id=str(presence.agent_id),
            )
            dem += 1
        presence.active_chats = 0
    if dem:
        await db.commit()
        log_event(logger, "support_tickets_released", count=dem)
    return dem


async def list_canned(
    db: AsyncSession, *, team: TicketTeam | None = None, active_only: bool = True
) -> list[CannedResponse]:
    stmt = select(CannedResponse)
    if team is not None:
        stmt = stmt.where(CannedResponse.team == team)
    if active_only:
        stmt = stmt.where(CannedResponse.is_active.is_(True))
    return list((await db.execute(stmt.order_by(CannedResponse.shortcut))).scalars().all())


async def upsert_canned(
    db: AsyncSession,
    *,
    team: TicketTeam,
    title: str,
    body: str,
    shortcut: str,
    is_active: bool = True,
) -> CannedResponse:
    khoa = shortcut.lstrip("/").strip().lower()
    mau = (
        await db.execute(
            select(CannedResponse).where(
                CannedResponse.team == team, CannedResponse.shortcut == khoa
            )
        )
    ).scalar_one_or_none()
    if mau is None:
        mau = CannedResponse(team=team, shortcut=khoa, title=title, body=body)
        db.add(mau)
    mau.title = title
    mau.body = body
    mau.is_active = is_active
    await db.commit()
    await db.refresh(mau)
    return mau


def assert_can_read(ticket: SupportTicket, staff: StaffUser) -> None:
    teams = _visible_teams(staff)
    if teams is None or ticket.assigned_agent_id == staff.id or ticket.team in teams:
        return
    raise PermissionDeniedError("Phiếu này do bộ phận khác xử lý")


async def assert_can_read_conversation(
    db: AsyncSession, conversation_id: uuid.UUID, staff: StaffUser
) -> None:
    if _visible_teams(staff) is None:
        return
    ticket = await db.scalar(
        select(SupportTicket).where(SupportTicket.conversation_id == conversation_id)
    )
    if ticket is None:
        raise PermissionDeniedError("Bạn không được xem hội thoại này")
    assert_can_read(ticket, staff)


async def performance(
    db: AsyncSession, *, since: datetime | None = None, now: datetime | None = None
) -> dict:
    moment = now or datetime.now(timezone.utc)
    tu = since or (moment - timedelta(days=30))

    rows = list(
        (await db.execute(select(SupportTicket).where(SupportTicket.created_at >= tu)))
        .scalars()
        .all()
    )

    def _aware(moc: datetime | None) -> datetime | None:
        if moc is None:
            return None
        return moc if moc.tzinfo is not None else moc.replace(tzinfo=timezone.utc)

    theo_agent: dict[str, dict] = {}
    tong = {
        "tickets": len(rows),
        "dang_mo": 0,
        "qua_han_chua_phan_hoi": 0,
        "dat_sla": 0,
        "co_moc_phan_hoi": 0,
        "reopen": 0,
    }
    tong_phan_hoi: list[float] = []
    tong_xu_ly: list[float] = []

    for ticket in rows:
        tao = _aware(ticket.created_at)
        han = _aware(ticket.sla_due_at)
        dau = _aware(ticket.first_response_at)
        xong = _aware(ticket.resolved_at)

        if ticket.status in OPEN_TICKET_STATUSES:
            tong["dang_mo"] += 1
            if dau is None and han is not None and han <= moment:
                tong["qua_han_chua_phan_hoi"] += 1
        if ticket.reopened_count:
            tong["reopen"] += 1
        if dau is not None:
            tong["co_moc_phan_hoi"] += 1
            if han is not None and dau <= han:
                tong["dat_sla"] += 1
            if tao is not None:
                tong_phan_hoi.append((dau - tao).total_seconds() / 60)
        if xong is not None and tao is not None:
            tong_xu_ly.append((xong - tao).total_seconds() / 60)

        khoa = str(ticket.assigned_agent_id) if ticket.assigned_agent_id else "chua_phan_cong"
        muc = theo_agent.setdefault(
            khoa,
            {
                "agent_id": khoa,
                "tickets": 0,
                "dang_mo": 0,
                "da_ket_luan": 0,
                "reopen": 0,
                "dat_sla": 0,
                "co_moc_phan_hoi": 0,
                "_phan_hoi": [],
                "_xu_ly": [],
            },
        )
        muc["tickets"] += 1
        if ticket.status in OPEN_TICKET_STATUSES:
            muc["dang_mo"] += 1
        if ticket.status in CLOSED_TICKET_STATUSES:
            muc["da_ket_luan"] += 1
        if ticket.reopened_count:
            muc["reopen"] += 1
        if dau is not None:
            muc["co_moc_phan_hoi"] += 1
            if han is not None and dau <= han:
                muc["dat_sla"] += 1
            if tao is not None:
                muc["_phan_hoi"].append((dau - tao).total_seconds() / 60)
        if xong is not None and tao is not None:
            muc["_xu_ly"].append((xong - tao).total_seconds() / 60)

    def _tb(xs: list[float]) -> float | None:
        return round(sum(xs) / len(xs), 1) if xs else None

    agents = []
    for muc in theo_agent.values():
        agents.append(
            {
                "agent_id": muc["agent_id"],
                "tickets": muc["tickets"],
                "dang_mo": muc["dang_mo"],
                "da_ket_luan": muc["da_ket_luan"],
                "phan_hoi_dau_phut": _tb(muc["_phan_hoi"]),
                "xu_ly_phut": _tb(muc["_xu_ly"]),
                "ty_le_reopen": (
                    round(muc["reopen"] / muc["tickets"], 3) if muc["tickets"] else 0.0
                ),
                "ty_le_dat_sla": (
                    round(muc["dat_sla"] / muc["co_moc_phan_hoi"], 3)
                    if muc["co_moc_phan_hoi"]
                    else None
                ),
            }
        )
    names = await iam_service.names(
        db, [uuid.UUID(a["agent_id"]) for a in agents if a["agent_id"] != "chua_phan_cong"]
    )
    for a in agents:
        if a["agent_id"] != "chua_phan_cong":
            a["agent_name"] = names.get(uuid.UUID(a["agent_id"]))
    agents.sort(key=lambda a: (-a["tickets"], a["agent_id"]))

    return {
        "tu_ngay": tu,
        "tong_ticket": tong["tickets"],
        "dang_mo": tong["dang_mo"],
        "qua_han_chua_phan_hoi": tong["qua_han_chua_phan_hoi"],
        "phan_hoi_dau_phut": _tb(tong_phan_hoi),
        "xu_ly_phut": _tb(tong_xu_ly),
        "ty_le_reopen": (round(tong["reopen"] / tong["tickets"], 3) if tong["tickets"] else 0.0),
        "ty_le_dat_sla": (
            round(tong["dat_sla"] / tong["co_moc_phan_hoi"], 3) if tong["co_moc_phan_hoi"] else None
        ),
        "agents": agents,
    }
