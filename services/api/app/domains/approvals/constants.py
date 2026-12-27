from enum import Enum


class ApprovalKind(str, Enum):
    PAYOUT = "payout"
    ESCROW_REFUND = "escrow_refund"
    FARE_ADJUSTMENT = "fare_adjustment"
    FRAUD_PENALTY = "fraud_penalty"
    REFUND = "refund"


class ApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


PERMISSION_PAIRS: dict[ApprovalKind, tuple[str, str]] = {
    ApprovalKind.PAYOUT: ("finance:payout:create", "finance:payout:approve"),
    ApprovalKind.ESCROW_REFUND: ("finance:payout:create", "finance:escrow_refund:approve"),
    ApprovalKind.FARE_ADJUSTMENT: ("finance:payout:create", "finance:payout:approve"),
    ApprovalKind.FRAUD_PENALTY: ("risk:penalty:propose", "risk:penalty:approve"),
    ApprovalKind.REFUND: ("support:ticket:write", "support:refund:approve"),
}
