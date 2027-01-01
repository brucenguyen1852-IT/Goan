import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.domains.chat.schemas import MessageOut
from app.domains.support.constants import (
    AgentStatus,
    SubjectType,
    TicketCategory,
    TicketEventType,
    TicketPriority,
    TicketStatus,
    TicketTeam,
)


class CreateTicketRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    subject: str = Field(min_length=3, max_length=200)
    category: TicketCategory = TicketCategory.OTHER
    priority: TicketPriority = TicketPriority.NORMAL
    trip_id: uuid.UUID | None = None
    body: str | None = Field(default=None, max_length=4000)


class TicketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    subject: str
    subject_type: SubjectType
    subject_id: uuid.UUID
    trip_id: uuid.UUID | None = None
    conversation_id: uuid.UUID | None = None
    category: TicketCategory
    priority: TicketPriority
    status: TicketStatus
    team: TicketTeam
    assigned_agent_id: uuid.UUID | None = None
    first_response_at: datetime | None = None
    resolved_at: datetime | None = None
    sla_due_at: datetime
    reopened_count: int
    created_at: datetime


class TicketRowOut(TicketOut):
    resolution_note: str | None = None
    person_name: str | None = None
    person_phone_masked: str | None = None
    agent_name: str | None = None
    last_message: str | None = None
    last_message_at: datetime | None = None
    last_from_staff: bool = False
    overdue: bool = False


class TicketCounts(BaseModel):
    todo: int
    mine: int
    waiting: int
    overdue: int


class TicketPage(BaseModel):
    counts: TicketCounts
    items: list[TicketRowOut]


class TicketEventOut(BaseModel):
    id: uuid.UUID
    event_type: TicketEventType
    actor_name: str | None = None
    note: str | None = None
    to_name: str | None = None
    to_team: TicketTeam | None = None
    created_at: datetime


class TicketTripOut(BaseModel):
    id: uuid.UUID
    status: str
    pickup_address: str | None = None
    dropoff_address: str | None = None
    hire_minutes: int | None = None
    requested_at: datetime | None = None
    fare: Decimal | None = None
    rider_name: str | None = None
    driver_name: str | None = None


class PastTicketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    subject: str
    status: TicketStatus
    created_at: datetime


class TicketDetailOut(TicketRowOut):
    by_system: bool | None = Field(
        default=None,
        description="Phiếu do hệ thống mở hay người gửi tự viết; null là phiếu cũ, chưa ghi",
    )
    follow_up: bool = Field(
        default=False, description="Hệ thống mở phiếu để người xem lại, ví không bị trừ đồng nào"
    )
    trip: TicketTripOut | None = None
    events: list[TicketEventOut] = []
    past: list[PastTicketOut] = []
    suggested_reply: str | None = None


class OpsCreateTicketRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    phone: str = Field(min_length=9, max_length=20)
    role: SubjectType
    subject: str = Field(min_length=3, max_length=200)
    category: TicketCategory = TicketCategory.OTHER
    trip_id: uuid.UUID | None = None
    note: str = Field(min_length=3, max_length=2000, description="Người gọi nói gì")


class NoteRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    note: str = Field(min_length=3, max_length=2000)


class ColleagueOut(BaseModel):
    id: uuid.UUID
    full_name: str
    roles: list[str]
    on_duty: bool


class OpsMessageOut(MessageOut):
    sender_name: str | None = None


class TransferRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    to_agent_id: uuid.UUID | None = None
    to_team: TicketTeam | None = None
    reason: str = Field(min_length=3, max_length=500)


class ResolveRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    note: str = Field(min_length=3, max_length=2000)


class ReopenRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    reason: str = Field(min_length=3, max_length=500)


class ReplyRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    body: str = Field(min_length=1, max_length=4000)
    client_msg_id: str | None = Field(default=None, max_length=64)


class PresenceRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    status: AgentStatus
    team: TicketTeam = TicketTeam.CS
    max_chats: int | None = Field(default=None, ge=1, le=50)


class PresenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    agent_id: uuid.UUID
    team: TicketTeam
    status: AgentStatus
    active_chats: int
    max_chats: int
    last_seen_at: datetime | None = None


class CannedResponseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    team: TicketTeam
    title: str
    body: str
    shortcut: str
    is_active: bool


class CannedResponseRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    team: TicketTeam = TicketTeam.CS
    title: str = Field(min_length=1, max_length=120)
    body: str = Field(min_length=1, max_length=4000)
    shortcut: str = Field(min_length=1, max_length=32)
    is_active: bool = True


class AgentPerformanceOut(BaseModel):
    agent_id: str
    agent_name: str | None = None
    tickets: int
    dang_mo: int
    da_ket_luan: int
    phan_hoi_dau_phut: float | None = None
    xu_ly_phut: float | None = None
    ty_le_reopen: float
    ty_le_dat_sla: float | None = None


class SupportStatsOut(BaseModel):
    tu_ngay: datetime
    tong_ticket: int
    dang_mo: int
    qua_han_chua_phan_hoi: int
    phan_hoi_dau_phut: float | None = None
    xu_ly_phut: float | None = None
    ty_le_reopen: float
    ty_le_dat_sla: float | None = None
    agents: list[AgentPerformanceOut]
