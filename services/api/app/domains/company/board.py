from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.constants import SETTLED_TRIP_STATUSES
from app.core.timeutil import ensure_utc
from app.domains.approvals.constants import COMPANY_KINDS, ApprovalStatus
from app.domains.approvals.models import ApprovalRequest
from app.domains.company import attendance, bills, invoices, ledger, periods, requests, service
from app.domains.company.marketing import base as marketing
from app.domains.company.marketing import posts
from app.domains.company.models import (
    CompanyBill,
    CompanyDocument,
    CompanyEntry,
    CompanyInvoice,
    CompanyLead,
    CompanyTask,
    Employee,
    MarketingCampaign,
    MarketingPost,
    Payslip,
)
from app.domains.company.schemas import InboxItem, NightTotal, TodayItem
from app.domains.iam import service as iam_service
from app.domains.iam.models import StaffUser
from app.domains.loyalty import service as loyalty
from app.domains.partners.models import PartnerCommission
from app.domains.payments.models import BankTransfer
from app.domains.pricing.tables import is_editor
from app.domains.promotions.models import Promotion
from app.domains.promotions.service import seal
from app.domains.support.constants import OPEN_TICKET_STATUSES
from app.domains.support.models import SupportTicket, TicketEvent
from app.domains.trips.models import Trip
from app.domains.users.models import User

SOON_DAYS = 30
REQUEST_TITLES = {
    "expense": "Đề xuất chi",
    "purchase": "Đề xuất mua",
    "advance": "Đề xuất tạm ứng",
    "leave": "Đơn nghỉ phép",
}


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
            "/debts?xem=tai-xe",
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
    if can("company:request:approve"):
        await add(
            "requests",
            "Đề xuất chờ duyệt",
            "/requests",
            ApprovalRequest,
            ApprovalRequest.kind.in_(COMPANY_KINDS),
            ApprovalRequest.status == ApprovalStatus.PENDING,
            ApprovalRequest.expires_at > func.now(),
        )
    if can("company:ledger:write"):
        to_pay = await requests.list_requests(db, staff, "to_pay", False)
        found = await db.scalars(
            select(CompanyBill).where(CompanyBill.voided_at.is_(None), CompanyBill.due_on < now)
        )
        overdue = [b for b in await bills.bills_out(db, list(found)) if b.overdue]
        waiting_month = await periods.next_to_close(db)
        months_open = (
            (month.year - waiting_month.year) * 12 + month.month - waiting_month.month
            if waiting_month
            else 0
        )
        out += [
            TodayItem(
                code="requests_to_pay",
                label="Đề xuất đã duyệt, chờ chi tiền",
                count=len(to_pay),
                to="/requests",
            ),
            TodayItem(
                code="bills_overdue",
                label="Hoá đơn quá hạn",
                count=len(overdue),
                to="/debts?xem=hoa-don",
            ),
            TodayItem(
                code="month_open",
                label="Tháng chưa khoá sổ",
                count=months_open,
                to="/books",
            ),
        ]
        await add(
            "vouchers_missing",
            "Khoản chi tháng này chưa có chứng từ",
            "/ledger",
            CompanyEntry,
            CompanyEntry.occurred_on >= month,
            *periods.no_file(),
        )
        await add(
            "invoices",
            "Hoá đơn chưa rõ đã xuất hay chưa",
            "/invoices?xem=unsure",
            CompanyInvoice,
            invoices.unclear(),
        )
        if not out[-1].count:
            out.pop()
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
    if can(ledger.PAY):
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
            "/payroll?xem=ho-so",
            Employee,
            Employee.left_on.is_(None),
            Employee.contract_ends_on <= soon,
        )
    if can("company:staff:write") and (days := await attendance.gaps(db)):
        out.append(
            TodayItem(
                code="attendance",
                label=f"Ngày công tháng {days[0]:%m} chưa chấm",
                count=len(days),
                to=f"/payroll?xem=cong&tuan={days[0]}",
            )
        )
    return out


NIGHT_STARTS = timedelta(hours=6)


async def nights(db: AsyncSession, days: int) -> list[NightTotal]:
    tz = ZoneInfo(settings.LOCAL_TZ)
    last = (datetime.now(tz) - NIGHT_STARTS).date()
    totals = {
        last - timedelta(days=n): NightTotal(day=last - timedelta(days=n), trips=0, kept=Decimal(0))
        for n in range(days - 1, -1, -1)
    }
    since = datetime.combine(min(totals), time.min, tzinfo=tz) + NIGHT_STARTS
    rows = await db.execute(
        select(Trip.completed_at, Trip.platform_commission, loyalty.given_away()).where(
            Trip.status.in_(SETTLED_TRIP_STATUSES),
            Trip.completed_at >= since.astimezone(timezone.utc),
        )
    )
    for at, commission, discount in rows.tuples():
        night = totals.get((ensure_utc(at).astimezone(tz) - NIGHT_STARTS).date()) if at else None
        if night is not None:
            night.trips += 1
            night.kept += (commission or 0) - (discount or 0)
    return list(totals.values())


def _voucher_terms(v: Promotion) -> str:
    def dong(n: Decimal) -> str:
        return f"{n:,.0f}đ".replace(",", ".")

    if v.a_price is not None or v.b_price_per_km is not None:
        parts = [f"km đầu {dong(v.a_price)}"] if v.a_price is not None else []
        if v.b_price_per_km is not None:
            parts.append(f"km sau {dong(v.b_price_per_km)}")
        first = "Giá riêng: " + ", ".join(parts)
    elif v.percent_off:
        cap = f", tối đa {dong(v.max_discount)}" if v.max_discount else ""
        first = f"Giảm {v.percent_off}%{cap}"
    else:
        first = f"Giảm {dong(v.amount_off or Decimal(0))}"

    def day(at: datetime) -> str:
        return f"{ensure_utc(at).astimezone(ZoneInfo(settings.LOCAL_TZ)):%H:%M %d/%m/%Y}"

    limits = [
        f"{v.total_limit:,} lượt".replace(",", ".") if v.total_limit else "không giới hạn số lượt"
    ]
    limits.append(f"mỗi khách {v.per_user_limit} lần")
    if v.min_fare:
        limits.append(f"chuyến từ {dong(v.min_fare)}")
    if v.min_distance_km:
        limits.append(f"đi từ {v.min_distance_km.normalize():f} km".replace(".", ","))
    if v.first_trip_only:
        limits.append("chỉ chuyến đầu")
    if v.starts_at:
        limits.append(f"từ {day(v.starts_at)}")
    limits.append(f"tới {day(v.ends_at)}" if v.ends_at else "không có ngày hết hạn")
    note = v.conditions_note or v.description or ""
    return f"{first}. Điều kiện: {', '.join(limits)}. {note}".strip()


async def inbox(db: AsyncSession, staff: StaffUser) -> list[InboxItem]:
    out: list[InboxItem] = []

    def can(permission: str) -> bool:
        return iam_service.has_permission(staff, permission)

    if can(ledger.PAY):
        slips = await db.execute(
            select(Payslip, Employee.full_name)
            .join(Employee, Employee.id == Payslip.employee_id)
            .where(Payslip.entry_id.is_(None), Payslip.net > 0)
        )
        out += [
            InboxItem(
                kind="payslip",
                id=str(p.id),
                title=f"Lương tháng {p.period[5:]}/{p.period[:4]} của {name}",
                detail=f"{p.work_days.normalize():f} công trên {p.standard_days.normalize():f}".replace(
                    ".", ","
                ),
                amount=p.net,
                at=p.updated_at,
            )
            for p, name in slips.tuples()
        ]
    if can(marketing.SEND):
        for c in await db.scalars(
            select(MarketingCampaign).where(MarketingCampaign.state == "pending")
        ):
            out.append(
                InboxItem(
                    kind="campaign",
                    id=str(c.id),
                    title=c.title,
                    detail=c.body,
                    at=c.updated_at,
                )
            )
    if can("pricing:rule:write"):
        editor = await is_editor(db, staff)
        for v in await db.scalars(
            select(Promotion).where(
                Promotion.kind == "public", Promotion.approval_status == "pending"
            )
        ):
            out.append(
                InboxItem(
                    kind="voucher",
                    id=v.code,
                    title=f"Voucher {v.code}: {v.title}",
                    detail=_voucher_terms(v),
                    at=v.created_at,
                    seen=seal(v),
                    blocked="Bạn tạo mã này nên phải người khác duyệt"
                    if v.created_by_staff_id == staff.id
                    else None
                    if editor
                    else "Bạn chưa có tên trong danh sách người được sửa giá",
                )
            )
    if can("finance:payout:approve"):
        tickets = await db.execute(
            select(SupportTicket, User.full_name, TicketEvent.payload)
            .join(User, User.id == SupportTicket.subject_id)
            .join(TicketEvent, TicketEvent.ticket_id == SupportTicket.id)
            .where(
                SupportTicket.status.in_(OPEN_TICKET_STATUSES),
                TicketEvent.payload["by_system"].as_boolean().is_(True),
            )
        )
        out += [
            InboxItem(
                kind="payout",
                id=str(t.id),
                title=t.subject,
                detail=f"Tài xế {name}, ví đã trừ, chờ chuyển khoản",
                amount=(payload or {}).get("amount"),
                at=t.created_at,
            )
            for t, name, payload in tickets.tuples()
        ]
    if can("company:request:approve"):
        out += [
            InboxItem(
                kind="request",
                id=str(r.id),
                title=f"{REQUEST_TITLES[r.kind]} của {r.requested_by_name}",
                detail=r.reason,
                amount=r.amount,
                at=r.created_at,
                blocked="Bạn tạo đề xuất này nên phải người khác duyệt" if r.mine else None,
            )
            for r in await requests.list_requests(db, staff, "pending", False)
        ]
    return sorted(out, key=lambda x: ensure_utc(x.at))
