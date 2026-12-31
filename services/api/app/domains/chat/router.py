import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user
from app.domains.chat import delivery, service
from app.domains.chat.constants import ConversationKind, MessageKind
from app.domains.chat.models import Conversation
from app.domains.chat.schemas import (
    AttachmentOut,
    ConversationOut,
    MarkReadRequest,
    MessageOut,
    SendMessageRequest,
    UploadOut,
    UploadRequest,
)
from app.domains.support import service as support_service
from app.domains.users.models import User

router = APIRouter(prefix="/chat", tags=["chat"])

MAX_PAGE = 100


async def _out(db: AsyncSession, conversation: Conversation, user: User) -> ConversationOut:
    out = ConversationOut.model_validate(conversation)
    member = service.active_member(conversation, user=user)
    out.unread_count = await service.unread_count(db, conversation, member) if member else 0
    if conversation.kind is ConversationKind.TRIP:
        out.peer_name, out.peer_read_at = await service.peer_info(db, conversation, user)
    return out


@router.get("/conversations", response_model=list[ConversationOut])
async def list_conversations(
    db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> list[ConversationOut]:
    conversations = await service.list_conversations_for_user(db, user)
    ids = [c.id for c in conversations]
    unread = await service.unread_counts(db, ids, user)
    peers = await service.peers_of(
        db, [c.id for c in conversations if c.kind is ConversationKind.TRIP], user
    )
    rows = []
    for conversation in conversations:
        out = ConversationOut.model_validate(conversation)
        out.unread_count = unread.get(conversation.id, 0)
        out.peer_name, out.peer_read_at = peers.get(conversation.id, (None, None))
        rows.append(out)
    return rows


@router.get("/conversations/{conversation_id}", response_model=ConversationOut)
async def get_conversation_detail(
    conversation_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ConversationOut:
    conversation, _ = await service.get_member_conversation(db, conversation_id, user=user)
    return await _out(db, conversation, user)


@router.get("/conversations/{conversation_id}/messages", response_model=list[MessageOut])
async def list_messages(
    conversation_id: uuid.UUID,
    before: datetime | None = Query(default=None, description="Cuộn ngược xem tin cũ"),
    after: datetime | None = Query(
        default=None, description="Đồng bộ bù sau khi mất kết nối: mốc tin cuối app đang có"
    ),
    limit: int = Query(default=50, ge=1, le=MAX_PAGE),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[MessageOut]:
    conversation, _ = await service.get_member_conversation(db, conversation_id, user=user)
    rows = await service.list_messages(db, conversation, before=before, after=after, limit=limit)
    return [MessageOut.model_validate(m) for m in rows]


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=MessageOut,
    status_code=status.HTTP_201_CREATED,
)
async def send_message(
    conversation_id: uuid.UUID,
    body: SendMessageRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> MessageOut:
    conversation, _ = await service.get_member_conversation(db, conversation_id, user=user)
    attachment = None
    if body.attachment_id is not None:
        attachment = await service.claim_attachment(
            db,
            conversation,
            body.attachment_id,
            uploader_user=user,
            client_msg_id=body.client_msg_id,
        )
    message, created = await service.send_message(
        db,
        conversation,
        body=body.body,
        sender_user=user,
        client_msg_id=body.client_msg_id,
        kind=MessageKind.IMAGE if attachment is not None else MessageKind.TEXT,
        attachment=attachment,
    )
    if created:
        await delivery.deliver(db, message)
        if conversation.kind is ConversationKind.SUPPORT:
            await support_service.on_customer_message(db, conversation.id)
    return MessageOut.model_validate(message)


@router.post("/conversations/{conversation_id}/read", response_model=ConversationOut)
async def mark_read(
    conversation_id: uuid.UUID,
    body: MarkReadRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ConversationOut:
    conversation, member = await service.get_member_conversation(db, conversation_id, user=user)
    before = member.last_read_at
    member = await service.mark_read(db, conversation, member, body.message_id)
    if member.last_read_at != before:
        await delivery.announce_read(db, member)
    return await _out(db, conversation, user)


@router.post("/attachments", response_model=UploadOut, status_code=status.HTTP_201_CREATED)
async def create_attachment_upload(
    body: UploadRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> UploadOut:
    """Xin URL tải ảnh lên, có hạn 15 phút.

    Ảnh đi THẲNG lên kho, không qua backend: một ảnh 5MB đi qua tiến trình API là chiếm một
    worker suốt thời gian truyền, đúng lúc mạng của người gửi đang chậm nhất.
    """
    conversation, _ = await service.get_member_conversation(db, body.conversation_id, user=user)
    attachment, presigned = await service.create_upload(
        db,
        conversation,
        content_type=body.content_type,
        size_bytes=body.size_bytes,
        uploader_user=user,
    )
    return UploadOut(
        attachment_id=attachment.id,
        storage_key=presigned.storage_key,
        upload_url=presigned.upload_url,
        expires_at=presigned.expires_at,
        max_bytes=presigned.max_bytes,
    )


@router.get("/attachments/{attachment_id}", response_model=AttachmentOut)
async def get_attachment(
    attachment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> AttachmentOut:
    """URL đọc ký hạn ngắn, sinh mới mỗi lần xem chứ không lưu lại."""
    attachment = await service.get_attachment_for_member(db, attachment_id, user=user)
    out = AttachmentOut.model_validate(attachment)
    out.download_url = await service.attachment_download_url(db, attachment)
    return out
