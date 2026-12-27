from enum import Enum


class ConversationKind(str, Enum):
    TRIP = "trip"
    SUPPORT = "support"
    INTERNAL = "internal"


class ConversationStatus(str, Enum):
    OPEN = "open"
    CLOSED = "closed"


class MemberRole(str, Enum):
    RIDER = "rider"
    DRIVER = "driver"
    AGENT = "agent"


class MessageKind(str, Enum):
    TEXT = "text"
    IMAGE = "image"
    SYSTEM = "system"
