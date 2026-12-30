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

export const TITLED = new Set(["/overview", "/accounting", "/people", "/sales", "/funds", "/books", "/payroll", "/marketing?tab=posts"]);

export type RoomId = "dieuhanh" | "tongdai" | "ketoan" | "nhansu" | "kinhdoanh" | "marketing";
export interface Tab { to: string; label: string }
export interface Room { id: RoomId; name: string; note: string; key: string; tabs: Tab[] }

const room = (id: RoomId, name: string, note: string, key: string, tabs: [string, string][]): Room => ({ id, name, note, key, tabs: tabs.map(([to, label]) => ({ to, label })) });

const ROOMS: Room[] = [
  room("dieuhanh", "Điều hành", "Duyệt việc, nhìn cả công ty", "iam:staff:write", [
    ["/overview", "Hôm nay"], ["/ledger", "Lãi lỗ"], ["/requests", "Đề xuất"], ["/risk", "Nghi gian lận"], ["/staff", "Nhân viên và quyền"], ["/tasks", "Việc các phòng"], ["/audit", "Nhật ký"], ["/system", "Hệ thống"],
  ]),
  room("tongdai", "Tổng đài", "Bản đồ trực tiếp, SOS, hỗ trợ", "support:conversation:read_all", [
    ["/fleet", "Trực ca"], ["/trips", "Chuyến đi"], ["/support", "Hỗ trợ"], ["/safety", "SOS"], ["/customers", "Khách hàng"], ["/pilot-otp", "Mã đăng nhập"], ["/tasks", "Việc của phòng"],
  ]),
  room("ketoan", "Kế toán", "Thu chi, công nợ, lương, chứng từ", "company:ledger:write", [
    ["/accounting", "Hôm nay"], ["/ledger", "Thu chi"], ["/funds", "Quỹ"], ["/debts", "Công nợ"], ["/invoices", "Hoá đơn"], ["/payroll", "Lương"], ["/books", "Sổ sách"], ["/requests", "Đề xuất"], ["/qr-points", "Hoa hồng quán"], ["/documents", "Giấy tờ"], ["/files", "Kho tệp"], ["/tasks", "Việc của phòng"],
  ]),
  room("nhansu", "Nhân sự", "Tuyển tài xế, nhân viên, giấy tờ", "driver:profile:approve", [
    ["/people", "Hôm nay"], ["/registrations", "Duyệt tài xế"], ["/drivers", "Tài xế"], ["/payroll", "Nhân viên"], ["/documents", "Giấy tờ"], ["/files", "Kho tệp"], ["/support", "Hỗ trợ tài xế"], ["/tasks", "Việc của phòng"],
  ]),
  room("kinhdoanh", "Kinh doanh", "Quán, gara, bảng giá, voucher", "company:lead:write", [
    ["/sales", "Hôm nay"], ["/leads", "Đang chào mời"], ["/qr-points", "Quán và gara"], ["/pricing", "Bảng giá"], ["/promotions", "Voucher"], ["/venue-banners", "Banner quán"], ["/files", "Kho tệp"], ["/tasks", "Việc của phòng"],
  ]),
  room("marketing", "Marketing", "Lịch đăng, gửi khách, hiệu quả", "company:marketing:write", [
    ["/marketing?tab=posts", "Lịch đăng"], ["/marketing?tab=campaigns", "Gửi khách"], ["/marketing?tab=report", "Hiệu quả"], ["/marketing?tab=links", "Link, QR và tin"], ["/marketing?tab=channels", "Kênh"],
  ]),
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
const entryRoom = () => roomById((history.state as { room?: string } | null)?.room)?.id;
export const hereRoom = () => entryRoom() ?? roomById(idOf(location.hostname))?.id ?? roomById(sessionStorage.getItem(ROOM_KEY))?.id ?? null;
export function keepRoom(id: RoomId) {
  sessionStorage.setItem(ROOM_KEY, id);
  history.replaceState({ ...(history.state as object | null), room: id }, "");
}
export const hostsByRoom = (hosts: string[]) => Object.fromEntries(hosts.map((h) => [idOf(h), location.port ? `${h}:${location.port}` : h])) as Partial<Record<RoomId, string>>;
