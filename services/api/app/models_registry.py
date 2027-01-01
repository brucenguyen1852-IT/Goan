from app.database import Base
from app.domains.approvals.models import ApprovalRequest
from app.domains.audit.models import AuditLog
from app.domains.chat.models import (
    Conversation,
    ConversationMember,
    Message,
    MessageAttachment,
)
from app.domains.company.models import (
    AttendanceDay,
    CompanyBankLine,
    CompanyBill,
    CompanyDocument,
    CompanyEntry,
    CompanyFund,
    CompanyInvoice,
    CompanyLead,
    CompanyPeriodEvent,
    CompanyTask,
    CompanyTaxYear,
    Employee,
    EmployeeLeave,
    MarketingCampaign,
    MarketingChannel,
    MarketingConsent,
    MarketingHit,
    MarketingPost,
    MarketingSend,
    Payslip,
)
from app.domains.contracts.models import DriverContractSignature
from app.domains.escrow.models import EscrowTransaction
from app.domains.fraud.models import DriverOnlineSession, FraudIncident, FraudReviewQueue
from app.domains.iam.models import (
    Permission,
    Role,
    RolePermission,
    StaffRole,
    StaffUser,
    TrustedDevice,
)
from app.domains.incentives.models import IncentiveAward
from app.domains.loyalty.models import RiderOrder
from app.domains.notifications.models import PushToken
from app.domains.onboarding.models import DriverActivationCode, DriverApplication
from app.domains.parties.models import Party
from app.domains.partners.models import (
    MarketingSubsidy,
    Partner,
    PartnerCommission,
    SatelliteZone,
)
from app.domains.payments.models import (
    BankTransfer,
    DriverWallet,
    Payment,
    ReconciliationReport,
    WalletTransaction,
)
from app.domains.places.models import SavedPlace, VenueBanner
from app.domains.pricing.models import FareTable, PeakPeriod, PricingEditor, PricingRule
from app.domains.promotions.models import (
    Promotion,
    PromotionRedemption,
    ReferralReward,
    VoucherTransfer,
)
from app.domains.safety.models import SafetyAlert, TripHandover
from app.domains.support.models import (
    AgentPresence,
    CannedResponse,
    SupportTicket,
    TicketEvent,
)
from app.domains.trips.models import Trip, TripEvent, TripGpsLog, TripRating
from app.domains.users.models import DriverProfile, User
from app.domains.wallets.models import WalletLink
from app.integrations.zalo import ZaloCredential

__all__ = [
    "Base",
    "AuditLog",
    "Conversation",
    "ConversationMember",
    "Message",
    "MessageAttachment",
    "ApprovalRequest",
    "StaffUser",
    "Role",
    "Permission",
    "RolePermission",
    "StaffRole",
    "TrustedDevice",
    "User",
    "DriverProfile",
    "Trip",
    "TripGpsLog",
    "TripEvent",
    "TripRating",
    "PricingRule",
    "FareTable",
    "PricingEditor",
    "PeakPeriod",
    "EscrowTransaction",
    "FraudIncident",
    "FraudReviewQueue",
    "DriverOnlineSession",
    "Partner",
    "PartnerCommission",
    "SatelliteZone",
    "MarketingSubsidy",
    "Payment",
    "DriverWallet",
    "WalletTransaction",
    "ReconciliationReport",
    "SupportTicket",
    "TicketEvent",
    "CannedResponse",
    "AgentPresence",
    "PushToken",
    "DriverContractSignature",
    "IncentiveAward",
    "Promotion",
    "PromotionRedemption",
    "VoucherTransfer",
    "ReferralReward",
    "SafetyAlert",
    "SavedPlace",
    "VenueBanner",
    "DriverApplication",
    "DriverActivationCode",
    "RiderOrder",
    "Party",
    "WalletLink",
    "ZaloCredential",
    "BankTransfer",
    "TripHandover",
    "CompanyBankLine",
    "CompanyBill",
    "CompanyDocument",
    "CompanyEntry",
    "CompanyFund",
    "CompanyInvoice",
    "CompanyLead",
    "CompanyPeriodEvent",
    "CompanyTask",
    "CompanyTaxYear",
    "AttendanceDay",
    "Employee",
    "EmployeeLeave",
    "MarketingCampaign",
    "MarketingChannel",
    "MarketingConsent",
    "MarketingHit",
    "MarketingPost",
    "MarketingSend",
    "Payslip",
]
