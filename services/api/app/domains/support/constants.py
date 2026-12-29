from enum import Enum


class TicketCategory(str, Enum):
    PAYMENT = "payment"
    FRAUD = "fraud"
    SAFETY = "safety"
    APP_ISSUE = "app_issue"
    DRIVER_CONDUCT = "driver_conduct"
    RIDER_CONDUCT = "rider_conduct"
    OTHER = "other"


class TicketPriority(str, Enum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


class TicketStatus(str, Enum):
    NEW = "new"
    ASSIGNED = "assigned"
    WAITING_CUSTOMER = "waiting_customer"
    ESCALATED = "escalated"
    RESOLVED = "resolved"
    CLOSED = "closed"


class TicketTeam(str, Enum):
    CS = "cs"
    RISK = "risk"
    FINANCE = "finance"
    DRIVER_OPS = "driver_ops"


class SubjectType(str, Enum):
    RIDER = "rider"
    DRIVER = "driver"


class AgentStatus(str, Enum):
    AVAILABLE = "available"
    BUSY = "busy"
    AWAY = "away"
    OFFLINE = "offline"


class TicketEventType(str, Enum):
    CREATED = "created"
    ASSIGNED = "assigned"
    FIRST_RESPONSE = "first_response"
    TRANSFERRED = "transferred"
    ESCALATED = "escalated"
    RESOLVED = "resolved"
    REOPENED = "reopened"
    RELEASED = "released"
    NOTE = "note"


OPEN_TICKET_STATUSES = (
    TicketStatus.NEW,
    TicketStatus.ASSIGNED,
    TicketStatus.WAITING_CUSTOMER,
    TicketStatus.ESCALATED,
)

NEEDS_REPLY = (TicketStatus.NEW, TicketStatus.ASSIGNED, TicketStatus.ESCALATED)

CLOSED_TICKET_STATUSES = (TicketStatus.RESOLVED, TicketStatus.CLOSED)

DEFAULT_TEAM: dict[TicketCategory, TicketTeam] = {
    TicketCategory.PAYMENT: TicketTeam.FINANCE,
    TicketCategory.FRAUD: TicketTeam.RISK,
    TicketCategory.SAFETY: TicketTeam.CS,
    TicketCategory.APP_ISSUE: TicketTeam.CS,
    TicketCategory.DRIVER_CONDUCT: TicketTeam.DRIVER_OPS,
    TicketCategory.RIDER_CONDUCT: TicketTeam.CS,
    TicketCategory.OTHER: TicketTeam.CS,
}

MIN_PRIORITY: dict[TicketCategory, TicketPriority] = {
    TicketCategory.SAFETY: TicketPriority.URGENT,
    TicketCategory.FRAUD: TicketPriority.HIGH,
    TicketCategory.PAYMENT: TicketPriority.HIGH,
}

PRIORITY_ORDER: tuple[TicketPriority, ...] = (
    TicketPriority.LOW,
    TicketPriority.NORMAL,
    TicketPriority.HIGH,
    TicketPriority.URGENT,
)
