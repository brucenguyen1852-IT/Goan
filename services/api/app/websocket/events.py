from enum import Enum
from typing import Any


class ClientEvent(str, Enum):
    LOCATION_UPDATE = "location_update"
    TRIP_OFFER_RESPONSE = "trip_offer_response"
    PING = "ping"
    CHAT_TYPING = "chat.typing"


class ServerEvent(str, Enum):
    TRIP_OFFER = "trip_offer"
    TRIP_MATCHED = "trip_matched"
    TRIP_STATUS_CHANGED = "trip_status_changed"
    TRIP_COMPLETED = "trip_completed"
    DRIVER_LOCATION = "driver_location"
    SELFIE_CHECK_REQUIRED = "selfie_check_required"
    SYSTEM_NOTICE = "system_notice"
    OPS_FLEET_UPDATE = "ops.fleet_update"
    OPS_DRIVER_MOVED = "ops.driver_moved"
    CHAT_MESSAGE = "chat.message"
    CHAT_TYPING = "chat.typing"
    CHAT_READ = "chat.read"
    CALL_INCOMING = "call.incoming"
    CALL_UPDATE = "call.update"
    AUTH_EXPIRED = "auth.expired"
    ERROR = "error"
    PONG = "pong"


def server_message(event: ServerEvent, **payload: Any) -> dict[str, Any]:
    return {"type": event.value, **payload}
