"""Đưa tin tới người còn lại trong hội thoại: WebSocket ngay, push sau vài giây nếu chưa đọc.

Dùng chung cho tin của khách/tài xế và tin CSKH gửi từ Console. Trước đây Console chỉ ghi DB, nên câu
trả lời của CSKH nằm im tới khi người hỏi tự mở lại màn hình chat.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.domains.chat.models import Conversation, ConversationMember, Message
from app.domains.notifications import service as notifications
from app.websocket.events import ServerEvent
from app.workers.queue import enqueue


async def _others(
    db: AsyncSession, conversation_id: uuid.UUID, exclude: uuid.UUID | None
) -> list[uuid.UUID]:
    rows = await db.scalars(
        select(ConversationMember.user_id).where(
            ConversationMember.conversation_id == conversation_id,
            ConversationMember.left_at.is_(None),
            ConversationMember.user_id.is_not(None),
        )
    )
    return [u for u in rows if u is not None and u != exclude]


async def deliver(db: AsyncSession, message: Message, *, push: bool = True) -> None:
    settings = get_settings()
    for user_id in await _others(db, message.conversation_id, message.sender_user_id):
        await notifications.notify_user(
            user_id,
            ServerEvent.CHAT_MESSAGE,
            conversation_id=str(message.conversation_id),
            message_id=str(message.id),
            body=message.body,
        )
        # Push đi sau vài giây và chỉ khi tới lúc đó họ vẫn chưa đọc (P2-13). Bắn ngay lập tức
        # là gửi thông báo cho tin người ta vừa đọc xong trên màn hình.
        if push and settings.PUSH_ON_MESSAGE_ENABLED:
            enqueue(
                "app.workers.tasks.deliver_chat_push",
                str(message.id),
                str(user_id),
                countdown=settings.PUSH_ON_MESSAGE_DELAY_SECONDS,
            )


async def announce_latest(db: AsyncSession, conversation: Conversation) -> None:
    """Báo realtime dòng hệ thống vừa ghi (CSKH vào/rời). Không push: không đáng rung máy."""
    message = await db.scalar(
        select(Message)
        .where(Message.conversation_id == conversation.id)
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(1)
    )
    if message is not None:
        await deliver(db, message, push=False)


async def announce_read(db: AsyncSession, member: ConversationMember) -> None:
    for user_id in await _others(db, member.conversation_id, member.user_id):
        await notifications.notify_user(
            user_id, ServerEvent.CHAT_READ, conversation_id=str(member.conversation_id)
        )
