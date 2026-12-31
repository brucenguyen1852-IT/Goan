from __future__ import annotations

import logging
import re
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import lazyload

from app.config import get_settings
from app.core.constants import UserRole
from app.core.exceptions import ConflictError, NotFoundError, PermissionDeniedError
from app.core.logging import log_event
from app.domains.chat.constants import (
    ConversationKind,
    ConversationStatus,
    MemberRole,
    MessageKind,
)
from app.domains.chat.models import (
    Conversation,
    ConversationMember,
    Message,
    MessageAttachment,
)
from app.domains.fraud import private_deals
from app.domains.iam.models import StaffUser
from app.domains.users.models import User
from app.integrations.storage import PresignedUpload, get_storage

logger = logging.getLogger("goan.chat")

OFF_APP_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Số tài khoản ngân hàng", re.compile(r"\b\d{9,16}\b")),
    (
        "Nhắc tên ngân hàng",
        re.compile(
            r"\b(vietcombank|vcb|techcombank|tcb|mbbank|mb bank|acb|bidv|vietinbank|momo|zalopay|viettel ?money)\b",
            re.I,
        ),
    ),
    (
        "Rủ chuyển khoản / trả ngoài",
        re.compile(
            r"(chuyển khoản|ck cho|trả ngoài|tiền mặt luôn|khỏi qua app|huỷ app|hủy app|hủy chuyến rồi)",
            re.I,
        ),
    ),
    ("Chia sẻ mã QR ví", re.compile(r"(qr|mã)\s*(momo|zalopay|vietqr)", re.I)),
]


def detect_off_app_payment(body: str) -> str | None:
    for label, pattern in OFF_APP_PATTERNS:
        if pattern.search(body):
            return label
    return None


async def get_conversation(db: AsyncSession, conversation_id: uuid.UUID) -> Conversation:
    conversation = await db.get(Conversation, conversation_id)
    if conversation is None:
        raise NotFoundError("Không tìm thấy hội thoại")
    return conversation


def active_member(
    conversation: Conversation,
    *,
    user: User | None = None,
    staff: StaffUser | None = None,
) -> ConversationMember | None:
    for member in conversation.members:
        if member.left_at is not None:
            continue
        if user is not None and member.user_id == user.id:
            return member
        if staff is not None and member.staff_user_id == staff.id:
            return member
    return None


def assert_member(
    conversation: Conversation,
    *,
    user: User | None = None,
    staff: StaffUser | None = None,
) -> ConversationMember:
    member = active_member(conversation, user=user, staff=staff)
    if member is None:
        raise PermissionDeniedError("Không tìm thấy hội thoại")
    return member


async def get_member_conversation(
    db: AsyncSession,
    conversation_id: uuid.UUID,
    *,
    user: User | None = None,
    staff: StaffUser | None = None,
) -> tuple[Conversation, ConversationMember]:
    conversation = await db.get(Conversation, conversation_id)
    if conversation is None:
        raise PermissionDeniedError("Không tìm thấy hội thoại")
    return conversation, assert_member(conversation, user=user, staff=staff)


async def leave_trip_conversation(
    db: AsyncSession, *, trip_id: uuid.UUID, user_id: uuid.UUID
) -> None:
    conv = (
        await db.execute(select(Conversation).where(Conversation.trip_id == trip_id))
    ).scalar_one_or_none()
    if conv is None:
        return
    for m in conv.members:
        if m.user_id == user_id and m.left_at is None:
            m.left_at = datetime.now(timezone.utc)


async def get_or_create_trip_conversation(
    db: AsyncSession, *, trip_id: uuid.UUID, rider_id: uuid.UUID, driver_id: uuid.UUID
) -> Conversation:
    existing = (
        await db.execute(select(Conversation).where(Conversation.trip_id == trip_id))
    ).scalar_one_or_none()
    if existing is not None:
        member = next((m for m in existing.members if m.user_id == driver_id), None)
        if member is None:
            db.add(
                ConversationMember(
                    conversation_id=existing.id, user_id=driver_id, role=MemberRole.DRIVER
                )
            )
        elif member.left_at is not None:
            member.left_at = None
        else:
            return existing
        await db.commit()
        await db.refresh(existing)
        return existing

    conversation = Conversation(kind=ConversationKind.TRIP, trip_id=trip_id)
    db.add(conversation)
    await db.flush()
    db.add_all(
        [
            ConversationMember(
                conversation_id=conversation.id, user_id=rider_id, role=MemberRole.RIDER
            ),
            ConversationMember(
                conversation_id=conversation.id, user_id=driver_id, role=MemberRole.DRIVER
            ),
        ]
    )
    await db.commit()
    await db.refresh(conversation)
    log_event(logger, "chat_trip_conversation_opened", trip_id=str(trip_id))
    return conversation


async def close_stale_trip_conversations(
    db: AsyncSession, *, older_than_hours: int = 24, now: datetime | None = None
) -> int:
    from app.core.constants import TERMINAL_TRIP_STATUSES
    from app.domains.trips.models import Trip

    moment = now or datetime.now(timezone.utc)
    cutoff = moment - timedelta(hours=older_than_hours)

    stmt = (
        select(Conversation)
        .join(Trip, Trip.id == Conversation.trip_id)
        .where(
            Conversation.status == ConversationStatus.OPEN,
            Conversation.kind == ConversationKind.TRIP,
            Trip.status.in_(TERMINAL_TRIP_STATUSES),
        )
    )
    closed = 0
    for conversation in (await db.execute(stmt)).scalars().all():
        moc = conversation.last_message_at or conversation.created_at
        if moc.tzinfo is None:
            moc = moc.replace(tzinfo=timezone.utc)
        if moc <= cutoff:
            conversation.status = ConversationStatus.CLOSED
            conversation.closed_at = moment
            closed += 1
    if closed:
        await db.commit()
        log_event(logger, "chat_conversations_closed", count=closed)
    return closed


async def send_message(
    db: AsyncSession,
    conversation: Conversation,
    *,
    body: str,
    sender_user: User | None = None,
    sender_staff: StaffUser | None = None,
    client_msg_id: str | None = None,
    kind: MessageKind = MessageKind.TEXT,
    attachment: MessageAttachment | None = None,
) -> tuple[Message, bool]:
    if conversation.status is ConversationStatus.CLOSED:
        raise ConflictError("Hội thoại đã đóng")

    if client_msg_id:
        existing = (
            await db.execute(
                select(Message).where(
                    Message.conversation_id == conversation.id,
                    Message.client_msg_id == client_msg_id,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            return existing, False

    reason = detect_off_app_payment(body) if kind is MessageKind.TEXT else None
    invite = kind is MessageKind.TEXT and private_deals.is_invite(body)
    if invite:
        reason = "Rủ đi riêng ngoài app"
    message = Message(
        conversation_id=conversation.id,
        kind=kind,
        body=body,
        client_msg_id=client_msg_id,
        sender_user_id=sender_user.id if sender_user else None,
        sender_staff_id=sender_staff.id if sender_staff else None,
        flagged_off_app=reason is not None,
        flag_reason=reason,
    )
    db.add(message)
    if attachment is not None:
        await db.flush()
        attachment.message_id = message.id
    conversation.last_message_at = datetime.now(timezone.utc)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        existing = (
            await db.execute(
                select(Message).where(
                    Message.conversation_id == conversation.id,
                    Message.client_msg_id == client_msg_id,
                )
            )
        ).scalar_one_or_none()
        if existing is None:
            raise
        return existing, False

    await db.refresh(message)
    if reason:
        log_event(
            logger,
            "chat_off_app_payment_flagged",
            conversation_id=str(conversation.id),
            message_id=str(message.id),
            reason=reason,
        )
    driver = sender_user if sender_user and sender_user.role is UserRole.DRIVER else None
    if invite and driver is not None and conversation.trip_id is not None:
        await private_deals.flag_message(
            db,
            driver_id=driver.id,
            trip_id=conversation.trip_id,
            message_id=message.id,
        )
        await db.commit()
        await db.refresh(message)
    return message, True


async def list_messages(
    db: AsyncSession,
    conversation: Conversation,
    *,
    before: datetime | None = None,
    after: datetime | None = None,
    limit: int = 50,
) -> list[Message]:
    stmt = select(Message).where(Message.conversation_id == conversation.id)
    if before:
        stmt = stmt.where(Message.created_at < before).order_by(
            Message.created_at.desc(), Message.id.desc()
        )
    elif after:
        stmt = stmt.where(Message.created_at > after).order_by(
            Message.created_at.asc(), Message.id.asc()
        )
    else:
        stmt = stmt.order_by(Message.created_at.desc(), Message.id.desc())

    rows = list((await db.execute(stmt.limit(limit))).scalars().all())
    return sorted(rows, key=lambda m: (m.created_at, str(m.id)))


async def mark_read(
    db: AsyncSession, conversation: Conversation, member: ConversationMember, message_id: uuid.UUID
) -> ConversationMember:
    message = await db.get(Message, message_id)
    if message is None or message.conversation_id != conversation.id:
        raise NotFoundError("Tin nhắn không thuộc hội thoại này")

    current = member.last_read_at
    if current is not None and current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    created = message.created_at
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)

    if current is None or created > current:
        member.last_read_at = created
        member.last_read_message_id = message.id
        await db.commit()
        await db.refresh(member)
    return member


async def unread_count(
    db: AsyncSession, conversation: Conversation, member: ConversationMember
) -> int:
    stmt = (
        select(func.count()).select_from(Message).where(Message.conversation_id == conversation.id)
    )
    if member.user_id:
        stmt = stmt.where(
            or_(Message.sender_user_id != member.user_id, Message.sender_user_id.is_(None))
        )
    elif member.staff_user_id:
        stmt = stmt.where(
            or_(Message.sender_staff_id != member.staff_user_id, Message.sender_staff_id.is_(None))
        )
    if member.last_read_at:
        stmt = stmt.where(Message.created_at > member.last_read_at)
    return int(await db.scalar(stmt) or 0)


async def unread_counts(
    db: AsyncSession, conversation_ids: list[uuid.UUID], user: User
) -> dict[uuid.UUID, int]:
    if not conversation_ids:
        return {}
    stmt = (
        select(Message.conversation_id, func.count())
        .join(ConversationMember, ConversationMember.conversation_id == Message.conversation_id)
        .where(
            Message.conversation_id.in_(conversation_ids),
            ConversationMember.user_id == user.id,
            ConversationMember.left_at.is_(None),
            or_(Message.sender_user_id != user.id, Message.sender_user_id.is_(None)),
            or_(
                ConversationMember.last_read_at.is_(None),
                Message.created_at > ConversationMember.last_read_at,
            ),
        )
        .group_by(Message.conversation_id)
    )
    return {row[0]: row[1] for row in await db.execute(stmt)}


async def list_conversations_for_user(
    db: AsyncSession, user: User, *, limit: int = 50
) -> list[Conversation]:
    stmt = (
        select(Conversation)
        .join(ConversationMember, ConversationMember.conversation_id == Conversation.id)
        .options(lazyload(Conversation.members))
        .where(ConversationMember.user_id == user.id, ConversationMember.left_at.is_(None))
        .order_by(Conversation.last_message_at.desc().nullslast())
        .limit(limit)
    )
    return list((await db.execute(stmt)).scalars().all())


async def peers_of(
    db: AsyncSession, conversation_ids: list[uuid.UUID], user: User
) -> dict[uuid.UUID, tuple[str | None, datetime | None]]:
    if not conversation_ids:
        return {}
    rows = await db.execute(
        select(ConversationMember.conversation_id, User.full_name, ConversationMember.last_read_at)
        .join(User, User.id == ConversationMember.user_id)
        .where(
            ConversationMember.conversation_id.in_(conversation_ids),
            ConversationMember.user_id != user.id,
            ConversationMember.left_at.is_(None),
        )
    )
    return {row[0]: (row[1], row[2]) for row in rows}


async def peer_info(
    db: AsyncSession, conversation: Conversation, user: User
) -> tuple[str | None, datetime | None]:
    return (await peers_of(db, [conversation.id], user)).get(conversation.id, (None, None))


async def agent_join(
    db: AsyncSession, conversation: Conversation, staff: StaffUser
) -> ConversationMember:
    existing = (
        await db.execute(
            select(ConversationMember).where(
                ConversationMember.conversation_id == conversation.id,
                ConversationMember.staff_user_id == staff.id,
                ConversationMember.left_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    member = ConversationMember(
        conversation_id=conversation.id, staff_user_id=staff.id, role=MemberRole.AGENT
    )
    db.add(member)
    await db.flush()
    await send_message(
        db,
        conversation,
        body=f"{staff.full_name} (CSKH GoAn) đã tham gia hội thoại",
        sender_staff=staff,
        kind=MessageKind.SYSTEM,
    )
    await db.refresh(member)
    await db.refresh(conversation, ["members"])
    log_event(
        logger,
        "chat_agent_joined",
        conversation_id=str(conversation.id),
        staff_id=str(staff.id),
    )
    return member


async def agent_leave(db: AsyncSession, conversation: Conversation, staff: StaffUser) -> None:
    member = (
        await db.execute(
            select(ConversationMember).where(
                ConversationMember.conversation_id == conversation.id,
                ConversationMember.staff_user_id == staff.id,
                ConversationMember.left_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if member is None:
        return
    member.left_at = datetime.now(timezone.utc)
    await db.flush()
    await send_message(
        db,
        conversation,
        body=f"{staff.full_name} (CSKH GoAn) đã rời hội thoại",
        sender_staff=staff,
        kind=MessageKind.SYSTEM,
    )
    await db.refresh(conversation, ["members"])
    log_event(
        logger, "chat_agent_left", conversation_id=str(conversation.id), staff_id=str(staff.id)
    )


def _check_upload(content_type: str, size_bytes: int) -> None:
    settings = get_settings()
    if content_type not in settings.ATTACHMENT_ALLOWED_TYPES:
        raise ConflictError(
            "Chỉ nhận ảnh JPEG, PNG hoặc WebP",
            details={"content_type": content_type},
        )
    if size_bytes <= 0 or size_bytes > settings.ATTACHMENT_MAX_BYTES:
        raise ConflictError(
            f"Ảnh vượt quá {settings.ATTACHMENT_MAX_BYTES // (1024 * 1024)}MB",
            details={"size_bytes": size_bytes, "max_bytes": settings.ATTACHMENT_MAX_BYTES},
        )


async def create_upload(
    db: AsyncSession,
    conversation: Conversation,
    *,
    content_type: str,
    size_bytes: int,
    uploader_user: User | None = None,
    uploader_staff: StaffUser | None = None,
) -> tuple[MessageAttachment, PresignedUpload]:
    if conversation.status is ConversationStatus.CLOSED:
        raise ConflictError("Hội thoại đã đóng")
    _check_upload(content_type, size_bytes)

    storage = get_storage()
    key = storage.build_key(conversation_id=conversation.id, content_type=content_type)
    presigned = storage.presigned_put(
        key, content_type=content_type, max_bytes=get_settings().ATTACHMENT_MAX_BYTES
    )
    attachment = MessageAttachment(
        conversation_id=conversation.id,
        storage_key=key,
        content_type=content_type,
        size_bytes=size_bytes,
        uploader_user_id=uploader_user.id if uploader_user else None,
        uploader_staff_id=uploader_staff.id if uploader_staff else None,
    )
    db.add(attachment)
    await db.commit()
    await db.refresh(attachment)
    log_event(
        logger,
        "chat_attachment_presigned",
        conversation_id=str(conversation.id),
        attachment_id=str(attachment.id),
    )
    return attachment, presigned


async def claim_attachment(
    db: AsyncSession,
    conversation: Conversation,
    attachment_id: uuid.UUID,
    *,
    uploader_user: User | None = None,
    uploader_staff: StaffUser | None = None,
    client_msg_id: str | None = None,
) -> MessageAttachment:
    attachment = await db.get(MessageAttachment, attachment_id)
    if attachment is None or attachment.conversation_id != conversation.id:
        raise NotFoundError("Không tìm thấy tệp đính kèm")
    if uploader_user is not None and attachment.uploader_user_id != uploader_user.id:
        raise PermissionDeniedError("Không tìm thấy tệp đính kèm")
    if uploader_staff is not None and attachment.uploader_staff_id != uploader_staff.id:
        raise PermissionDeniedError("Không tìm thấy tệp đính kèm")
    if attachment.message_id is not None:
        if client_msg_id:
            da_gui = await db.get(Message, attachment.message_id)
            if da_gui is not None and da_gui.client_msg_id == client_msg_id:
                return attachment
        raise ConflictError("Tệp đính kèm đã được gửi rồi")
    if not get_storage().exists(attachment.storage_key):
        raise ConflictError("Ảnh chưa tải lên xong, thử gửi lại")
    return attachment


async def attachment_download_url(db: AsyncSession, attachment: MessageAttachment) -> str:
    return get_storage().presigned_get(attachment.storage_key)


async def get_attachment_for_member(
    db: AsyncSession,
    attachment_id: uuid.UUID,
    *,
    user: User | None = None,
    staff: StaffUser | None = None,
) -> MessageAttachment:
    attachment = await db.get(MessageAttachment, attachment_id)
    if attachment is None:
        raise PermissionDeniedError("Không tìm thấy tệp đính kèm")
    conversation, _ = await get_member_conversation(
        db, attachment.conversation_id, user=user, staff=staff
    )
    assert conversation is not None
    return attachment


async def purge_orphan_attachments(
    db: AsyncSession, *, older_than_hours: int = 24, now: datetime | None = None
) -> int:
    moment = now or datetime.now(timezone.utc)
    cutoff = moment - timedelta(hours=older_than_hours)
    rows = (
        (await db.execute(select(MessageAttachment).where(MessageAttachment.message_id.is_(None))))
        .scalars()
        .all()
    )
    dem = 0
    for attachment in rows:
        moc = attachment.created_at
        if moc.tzinfo is None:
            moc = moc.replace(tzinfo=timezone.utc)
        if moc <= cutoff:
            get_storage().delete(attachment.storage_key)
            await db.delete(attachment)
            dem += 1
    if dem:
        await db.commit()
        log_event(logger, "chat_orphan_attachments_purged", count=dem)
    return dem


async def deliver_offline_push(db: AsyncSession, message_id: uuid.UUID, user_id: uuid.UUID) -> int:
    from app.domains.notifications import service as notifications

    message = await db.get(Message, message_id)
    if message is None:
        return 0
    member = (
        await db.execute(
            select(ConversationMember).where(
                ConversationMember.conversation_id == message.conversation_id,
                ConversationMember.user_id == user_id,
                ConversationMember.left_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if member is None:
        return 0

    moc = message.created_at
    if moc.tzinfo is None:
        moc = moc.replace(tzinfo=timezone.utc)
    da_doc = member.last_read_at
    if da_doc is not None and da_doc.tzinfo is None:
        da_doc = da_doc.replace(tzinfo=timezone.utc)
    if da_doc is not None and da_doc >= moc:
        return 0

    return await notifications.send_push(
        db,
        user_id,
        title="GoAn",
        body="Bạn có tin nhắn mới",
        data={"conversation_id": str(message.conversation_id), "message_id": str(message.id)},
    )


ANONYMIZED_BODY = "[nội dung đã ẩn danh hoá theo hạn lưu trữ]"


async def anonymize_expired_conversations(
    db: AsyncSession, *, now: datetime | None = None, batch: int = 500
) -> int:
    settings = get_settings()
    moment = now or datetime.now(timezone.utc)
    han = {
        ConversationKind.TRIP: settings.CHAT_RETENTION_MONTHS_TRIP,
        ConversationKind.SUPPORT: settings.CHAT_RETENTION_MONTHS_SUPPORT,
        ConversationKind.INTERNAL: settings.CHAT_RETENTION_MONTHS_SUPPORT,
    }

    dem = 0
    for kind, thang in han.items():
        cutoff = moment - timedelta(days=30 * thang)
        stmt = (
            select(Message)
            .join(Conversation, Conversation.id == Message.conversation_id)
            .where(
                Conversation.kind == kind,
                Message.created_at <= cutoff,
                Message.body != ANONYMIZED_BODY,
            )
            .limit(batch)
        )
        for message in (await db.execute(stmt)).scalars().all():
            for attachment in message.attachments:
                get_storage().delete(attachment.storage_key)
            message.body = ANONYMIZED_BODY
            message.flag_reason = None
            dem += 1

    if dem:
        await db.commit()
        log_event(logger, "chat_messages_anonymized", count=dem)
    return dem
