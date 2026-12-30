from datetime import timedelta

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.company import service
from app.domains.company.constants import CATEGORIES, EXPENSE, SALARY
from app.domains.company.marketing import base as marketing
from app.domains.company.marketing import posts
from app.domains.company.models import (
    CompanyDocument,
    CompanyEntry,
    CompanyFile,
    CompanyLead,
    CompanyTask,
    Employee,
    MarketingCampaign,
    MarketingPost,
    Payslip,
)
from app.domains.company.schemas import TodayItem
from app.domains.iam import service as iam_service
from app.domains.iam.models import StaffUser
from app.domains.partners.models import PartnerCommission
from app.domains.payments.models import BankTransfer
from app.domains.promotions.models import Promotion

SOON_DAYS = 30


async def waiting(db: AsyncSession, staff: StaffUser) -> list[TodayItem]:
    now = service.today()
    soon = now + timedelta(days=SOON_DAYS)
    month = now.replace(day=1)
    last_month = month - timedelta(days=1)
    out: list[TodayItem] = []

    def can(permission: str) -> bool:
        return iam_service.has_permission(staff, permission)

    async def add(code: str, label: str, to: str, model: type, *where: ColumnElement[bool]) -> None:
        n = await db.scalar(select(func.count()).select_from(model).where(*where))
        out.append(TodayItem(code=code, label=label, count=n or 0, to=to))

    departments = service.departments_of(staff)
    if departments:
        await add(
            "tasks",
            "Việc tới hạn hoặc quá hạn",
            "/tasks",
            CompanyTask,
            CompanyTask.department.in_(departments),
            CompanyTask.done_at.is_(None),
            CompanyTask.due_on <= now,
        )
    if can("company:lead:write"):
        await add(
            "leads",
            "Quán, gara tới hẹn gọi lại",
            "/leads",
            CompanyLead,
            CompanyLead.stage.not_in(("won", "lost")),
            CompanyLead.next_on <= now,
        )
    if can(marketing.WRITE):
        await add(
            "posts",
            "Bài đăng cần tự tay xử lý",
            "/marketing?tab=posts",
            MarketingPost,
            posts.needs_hand(),
        )
    if can(marketing.SEND):
        await add(
            "campaigns",
            "Tin gửi khách chờ duyệt",
            "/marketing?tab=campaigns",
            MarketingCampaign,
            MarketingCampaign.state == "pending",
        )
    if can("pricing:rule:write"):
        await add(
            "vouchers",
            "Voucher chờ duyệt",
            "/promotions",
            Promotion,
            Promotion.kind == "public",
            Promotion.approval_status == "pending",
        )
    if can("finance:wallet:read"):
        await add(
            "transfers",
            "Tiền về chưa khớp",
            "/finance",
            BankTransfer,
            BankTransfer.matched.is_(False),
            BankTransfer.handled_at.is_(None),
        )
        partners = await db.scalar(
            select(func.count(func.distinct(PartnerCommission.partner_id))).where(
                PartnerCommission.paid_at.is_(None)
            )
        )
        out.append(
            TodayItem(
                code="commissions",
                label="Quán chờ trả hoa hồng",
                count=partners or 0,
                to="/qr-points",
            )
        )
    if can("company:ledger:write"):
        await add(
            "vouchers_missing",
            "Khoản chi tháng này chưa có chứng từ",
            "/ledger",
            CompanyEntry,
            CompanyEntry.voided_at.is_(None),
            CompanyEntry.occurred_on >= month,
            CompanyEntry.category.in_(
                [c for c, (way, _) in CATEGORIES.items() if way == EXPENSE and c != SALARY]
            ),
            CompanyEntry.id.not_in(
                select(CompanyFile.owner_id).where(
                    CompanyFile.owner_kind == "entry", CompanyFile.removed_at.is_(None)
                )
            ),
        )
    if can("company:payroll:write"):
        await add(
            "payslips_missing",
            f"Chưa lập phiếu lương tháng {last_month:%m}",
            "/payroll",
            Employee,
            Employee.base_salary.is_not(None),
            Employee.start_on < month,
            or_(Employee.left_on.is_(None), Employee.left_on >= last_month.replace(day=1)),
            Employee.id.not_in(
                select(Payslip.employee_id).where(Payslip.period == f"{last_month:%Y-%m}")
            ),
        )
    if can(service.PAY):
        await add(
            "payslips_unpaid",
            "Phiếu lương chưa trả",
            "/payroll",
            Payslip,
            Payslip.entry_id.is_(None),
            Payslip.net > 0,
        )
    if can("company:document:read"):
        await add(
            "documents",
            f"Giấy tờ hết hạn trong {SOON_DAYS} ngày",
            "/documents",
            CompanyDocument,
            CompanyDocument.archived_at.is_(None),
            CompanyDocument.expires_on <= soon,
        )
    if can("company:staff:read"):
        await add(
            "contracts",
            f"Hợp đồng lao động hết hạn trong {SOON_DAYS} ngày",
            "/payroll",
            Employee,
            Employee.left_on.is_(None),
            Employee.contract_ends_on <= soon,
        )
    return out
