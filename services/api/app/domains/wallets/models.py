import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class WalletLink(Base):
    """Ví điện tử khách đã liên kết. Mỗi khách một dòng, liên kết lại thì ghi đè.

    `pay_token` cho phép trừ tiền ví của khách nên lưu dạng mã hoá, không trả ra API và không ghi log.
    """

    __tablename__ = "wallet_links"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    provider: Mapped[str] = mapped_column(String(16), default="zalopay", nullable=False)
    app_trans_id: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(12), default="pending", nullable=False)
    binding_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    pay_token_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    masked_phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
