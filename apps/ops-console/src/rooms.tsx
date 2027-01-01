import type { ReactElement } from "react";
import { AuditPage } from "@/pages/AuditPage";
import { BooksPage } from "@/pages/BooksPage";
import { CustomersPage } from "@/pages/CustomersPage";
import { DebtsPage } from "@/pages/DebtsPage";
import { DocumentsPage } from "@/pages/DocumentsPage";
import { DriversPage } from "@/pages/DriversPage";
import { FilesPage } from "@/pages/FilesPage";
import { FundsPage } from "@/pages/FundsPage";
import { FleetPage } from "@/pages/FleetPage";
import { InvoicesPage } from "@/pages/InvoicesPage";
import { LeadsPage } from "@/pages/LeadsPage";
import { LedgerPage } from "@/pages/LedgerPage";
import { MarketingPage } from "@/pages/MarketingPage";
import { PartiesPage } from "@/pages/PartiesPage";
import { PayrollPage } from "@/pages/PayrollPage";
import { PilotOtpPage } from "@/pages/PilotOtpPage";
import { PricingPage } from "@/pages/PricingPage";
import { PromotionsPage } from "@/pages/PromotionsPage";
import { QrPointsPage } from "@/pages/QrPointsPage";
import { RegistrationsPage } from "@/pages/RegistrationsPage";
import { RequestsPage } from "@/pages/RequestsPage";
import { RiskPage } from "@/pages/RiskPage";
import { SafetyPage } from "@/pages/SafetyPage";
import { StaffPage } from "@/pages/StaffPage";
import { SupportPage } from "@/pages/SupportPage";
import { SystemPage } from "@/pages/SystemPage";
import { TasksPage } from "@/pages/TasksPage";
import { TripsPage } from "@/pages/TripsPage";
import { VenueBannersPage } from "@/pages/VenueBannersPage";
import { AccountingHome } from "@/pages/home/AccountingHome";
import { BossHome } from "@/pages/home/BossHome";
import { PeopleHome } from "@/pages/home/PeopleHome";
import { SalesHome } from "@/pages/home/SalesHome";

type Can = (permission: string) => boolean;

export const PAGES: Record<string, { permission?: string | string[]; element: ReactElement; full?: boolean }> = {
  "/overview": { permission: "iam:staff:write", element: <BossHome /> },
  "/accounting": { permission: "company:ledger:write", element: <AccountingHome /> },
  "/people": { permission: "driver:profile:approve", element: <PeopleHome /> },
  "/sales": { permission: "company:lead:write", element: <SalesHome /> },
  "/support": { permission: "support:ticket:write", element: <SupportPage /> },
  "/safety": { permission: "safety:alert:handle", element: <SafetyPage /> },
  "/trips": { permission: "trip:trip:read_all", element: <TripsPage /> },
  "/fleet": { permission: "ops:fleet:read", element: <FleetPage />, full: true },
  "/pilot-otp": { permission: "auth:otp:read", element: <PilotOtpPage /> },
  "/customers": { permission: "user:account:lock", element: <CustomersPage /> },
  "/registrations": { permission: "driver:profile:read", element: <RegistrationsPage /> },
  "/drivers": { permission: "driver:profile:read", element: <DriversPage /> },
  "/funds": { permission: "company:ledger:read", element: <FundsPage /> },
  "/debts": { permission: "company:ledger:read", element: <DebtsPage /> },
  "/invoices": { permission: "company:ledger:read", element: <InvoicesPage /> },
  "/books": { permission: "company:ledger:read", element: <BooksPage /> },
  "/requests": { permission: "company:ledger:read", element: <RequestsPage /> },
  "/risk": { permission: "risk:queue:read", element: <RiskPage /> },
  "/marketing": { permission: "company:marketing:write", element: <MarketingPage /> },
  "/pricing": { permission: "pricing:rule:write", element: <PricingPage /> },
  "/promotions": { permission: ["pricing:promo:write", "pricing:rule:write"], element: <PromotionsPage /> },
  "/venue-banners": { permission: "pricing:promo:write", element: <VenueBannersPage /> },
  "/qr-points": { permission: "partner:partner:read", element: <QrPointsPage /> },
  "/parties": { permission: "partner:partner:read", element: <PartiesPage /> },
  "/leads": { permission: "company:lead:write", element: <LeadsPage /> },
  "/tasks": { permission: ["iam:staff:write", "company:ledger:write", "driver:profile:approve", "company:document:write", "company:lead:write", "support:conversation:read_all"], element: <TasksPage /> },
  "/ledger": { permission: "company:ledger:read", element: <LedgerPage /> },
  "/payroll": { permission: "company:staff:read", element: <PayrollPage /> },
  "/documents": { permission: "company:document:read", element: <DocumentsPage /> },
  "/files": { permission: ["company:document:read", "company:ledger:read", "company:payroll:read", "driver:profile:approve", "company:lead:write"], element: <FilesPage /> },
  "/staff": { permission: "iam:staff:read", element: <StaffPage /> },
  "/audit": { permission: "audit:log:read", element: <AuditPage /> },
  "/system": { permission: "iam:staff:read", element: <SystemPage /> },
};

export type RoomId = "dieuhanh" | "tongdai" | "ketoan" | "nhansu" | "kinhdoanh" | "marketing";
export interface Tab { to: string; label: string; icon: string; group: string }
export interface Room { id: RoomId; name: string; note: string; key: string; tabs: Tab[] }

const room = (id: RoomId, name: string, note: string, key: string, groups: Record<string, [string, string, string][]>): Room => ({
  id, name, note, key, tabs: Object.entries(groups).flatMap(([group, tabs]) => tabs.map(([to, label, icon]) => ({ to, label, icon, group }))),
});

const ROOMS: Room[] = [
  room("dieuhanh", "Điều hành", "Duyệt việc, nhìn cả công ty", "iam:staff:write", {
    "": [["/overview", "Tổng quan", "overview"], ["/requests", "Đề xuất", "approvals"]],
    "Công ty": [["/ledger", "Lãi lỗ", "chart"], ["/tasks", "Việc các phòng", "tasks"], ["/staff", "Nhân viên và quyền", "roles"]],
    "Kiểm soát": [["/risk", "Nghi gian lận", "risk"], ["/audit", "Nhật ký", "audit"], ["/system", "Hệ thống", "server"]],
  }),
  room("tongdai", "Tổng đài", "Bản đồ trực tiếp, SOS, hỗ trợ", "support:conversation:read_all", {
    "": [["/fleet", "Trực ca", "fleet"]],
    "Xử lý": [["/safety", "SOS", "sos"], ["/support", "Hỗ trợ", "support"], ["/tasks", "Việc của phòng", "tasks"]],
    "Tra cứu": [["/trips", "Chuyến đi", "trips"], ["/customers", "Khách hàng", "customers"], ["/pilot-otp", "Mã đăng nhập", "key"]],
  }),
  room("ketoan", "Kế toán", "Thu chi, công nợ, lương, chứng từ", "company:ledger:write", {
    "": [["/accounting", "Tổng quan", "overview"]],
    "Tiền": [["/ledger", "Thu chi", "ledger"], ["/funds", "Quỹ", "wallet"], ["/debts", "Công nợ", "debts"]],
    "Chứng từ": [["/invoices", "Hoá đơn", "invoice"], ["/requests", "Đề xuất", "approvals"], ["/qr-points", "Hoa hồng quán", "percent"], ["/parties", "Gói tiệc", "calendar"]],
    "Lương và sổ": [["/payroll", "Lương", "payroll"], ["/books", "Sổ sách", "books"]],
    "Hành chính": [["/documents", "Giấy tờ", "documents"], ["/files", "Kho tệp", "files"], ["/tasks", "Việc của phòng", "tasks"]],
  }),
  room("nhansu", "Nhân sự", "Tuyển tài xế, nhân viên, giấy tờ", "driver:profile:approve", {
    "": [["/people", "Tổng quan", "overview"]],
    "Tài xế": [["/registrations", "Duyệt tài xế", "idcard"], ["/drivers", "Tài xế", "drivers"], ["/support", "Hỗ trợ tài xế", "support"]],
    "Nhân viên": [["/payroll", "Chấm công, hồ sơ", "calendar"]],
    "Hành chính": [["/documents", "Giấy tờ", "documents"], ["/files", "Kho tệp", "files"], ["/tasks", "Việc của phòng", "tasks"]],
  }),
  room("kinhdoanh", "Kinh doanh", "Quán, gara, bảng giá, voucher", "company:lead:write", {
    "": [["/sales", "Tổng quan", "overview"]],
    "Điểm bán": [["/leads", "Đang chào mời", "leads"], ["/qr-points", "Quán và gara", "qr"], ["/venue-banners", "Banner quán", "photo"]],
    "Giá và ưu đãi": [["/pricing", "Bảng giá", "tag"], ["/promotions", "Voucher", "promo"], ["/parties", "Gói tiệc", "calendar"]],
    "Hành chính": [["/files", "Kho tệp", "files"], ["/tasks", "Việc của phòng", "tasks"]],
  }),
  room("marketing", "Marketing", "Lịch đăng, gửi khách, hiệu quả", "company:marketing:write", {
    "Nội dung": [["/marketing?tab=posts", "Lịch đăng", "calendar"], ["/marketing?tab=campaigns", "Gửi khách", "send"], ["/marketing?tab=banners", "Banner app", "photo"], ["/marketing?tab=links", "Link, QR và tin", "link"]],
    "Đo lường": [["/marketing?tab=report", "Hiệu quả", "chart"], ["/marketing?tab=channels", "Kênh", "share"]],
  }),
];

const pathOf = (to: string) => to.split("?")[0]!;

export function roomsFor(can: Can, manualOtp: boolean): Room[] {
  const allowed = ({ to }: Tab) => {
    const p = PAGES[pathOf(to)]?.permission;
    return (!p || (Array.isArray(p) ? p.some(can) : can(p))) && (to !== "/pilot-otp" || manualOtp);
  };
  return ROOMS.filter((r) => can(r.key)).map((r) => ({ ...r, tabs: r.tabs.filter(allowed) })).filter((r) => r.tabs.length);
}

export function tabAt(r: Room, pathname: string, search: string): Tab | undefined {
  const same = r.tabs.filter((t) => { const p = pathOf(t.to); return pathname === p || pathname.startsWith(`${p}/`); });
  const tab = new URLSearchParams(search).get("tab");
  return same.find((t) => tab && t.to.endsWith(`?tab=${tab}`)) ?? same[0];
}

export const pathsOf = (rooms: Room[]) => [...new Set(rooms.flatMap((r) => r.tabs.map((t) => pathOf(t.to))))];

const idOf = (host: string) => { const first = host.split(".")[0]; return first === "console" ? "dieuhanh" : first; };

const ROOM_KEY = "goan.ops.room";
export const roomById = (id: string | null | undefined) => ROOMS.find((r) => r.id === id);
export const logo = (id: RoomId) => (id === "tongdai" ? "/logo-wide-dark.svg" : "/logo-wide.svg");
const entryRoom = () => roomById((history.state as { room?: string } | null)?.room)?.id;
export const hereRoom = () => entryRoom() ?? roomById(idOf(location.hostname))?.id ?? roomById(sessionStorage.getItem(ROOM_KEY))?.id ?? null;
export function keepRoom(id: RoomId) {
  sessionStorage.setItem(ROOM_KEY, id);
  history.replaceState({ ...(history.state as object | null), room: id }, "");
}
export const hostsByRoom = (hosts: string[]) => Object.fromEntries(hosts.map((h) => [idOf(h), location.port ? `${h}:${location.port}` : h])) as Partial<Record<RoomId, string>>;
