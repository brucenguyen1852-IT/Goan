import { useEffect, useState, type ReactElement } from "react";
import { Link, NavLink, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Icon } from "@/components/Icon";
import { ApprovalsPage } from "@/pages/ApprovalsPage";
import { AuditPage } from "@/pages/AuditPage";
import { ChatHistoryPage } from "@/pages/ChatHistoryPage";
import { DriversPage } from "@/pages/DriversPage";
import { FinancePage } from "@/pages/FinancePage";
import { FleetPage } from "@/pages/FleetPage";
import { LoginPage } from "@/pages/LoginPage";
import { OverviewPage } from "@/pages/OverviewPage";
import { PilotOtpPage } from "@/pages/PilotOtpPage";
import { PricingPage } from "@/pages/PricingPage";
import { PromotionsPage } from "@/pages/PromotionsPage";
import { QrPointsPage } from "@/pages/QrPointsPage";
import { RiskPage } from "@/pages/RiskPage";
import { RolesPage } from "@/pages/RolesPage";
import { SafetyPage } from "@/pages/SafetyPage";
import { RegistrationsPage } from "@/pages/RegistrationsPage";
import { StaffPage } from "@/pages/StaffPage";
import { SupportPage } from "@/pages/SupportPage";
import { SupportStatsPage } from "@/pages/SupportStatsPage";
import { SystemPage } from "@/pages/SystemPage";
import { TripsPage } from "@/pages/TripsPage";
import { TriagePage } from "@/pages/TriagePage";

interface Item {
  to: string;
  label: string;
  title?: string;
  icon: string;
  /** Một quyền, hoặc danh sách (có một trong số đó là đủ), hoặc null = ai cũng thấy. */
  permission: string | string[] | null;
  element: ReactElement;
}

/** Menu dựng theo quyền, chia theo công việc: mỗi mục chỉ hiện khi người đăng nhập có quyền. */
const GROUPS: { name: string; items: Item[] }[] = [
  {
    name: "Vận hành",
    items: [
      { to: "/overview", label: "Tổng quan", title: "Tổng quan hôm nay", icon: "overview", permission: "ops:fleet:read", element: <OverviewPage /> },
      { to: "/fleet", label: "Bản đồ đội xe", icon: "fleet", permission: "ops:fleet:read", element: <FleetPage /> },
      { to: "/trips", label: "Chuyến đi", icon: "trips", permission: "trip:trip:read_all", element: <TripsPage /> },
      { to: "/registrations", label: "Hồ sơ đăng ký", title: "Hồ sơ đăng ký tài xế", icon: "drivers", permission: "driver:profile:read", element: <RegistrationsPage /> },
      { to: "/drivers", label: "Tài xế", title: "Hồ sơ tài xế", icon: "drivers", permission: "driver:profile:read", element: <DriversPage /> },
    ],
  },
  {
    name: "Kiểm soát",
    items: [
      { to: "/safety", label: "Cảnh báo SOS", title: "Cảnh báo SOS", icon: "sos", permission: "ops:fleet:read", element: <SafetyPage /> },
      { to: "/risk", label: "Gian lận", title: "Kiểm soát gian lận", icon: "risk", permission: "risk:queue:read", element: <RiskPage /> },
      { to: "/approvals", label: "Chờ duyệt", title: "Đề xuất chờ duyệt", icon: "approvals", permission: null, element: <ApprovalsPage /> },
    ],
  },
  {
    name: "Chăm sóc khách hàng",
    items: [
      { to: "/pilot-otp", label: "Mã đăng nhập", title: "Mã đăng nhập (chạy thử, chưa có SMS)", icon: "key", permission: "pii:full:read", element: <PilotOtpPage /> },
      { to: "/triage", label: "Hộp thư điều phối", icon: "triage", permission: "support:ticket:write", element: <TriagePage /> },
      { to: "/support", label: "Phiếu hỗ trợ", icon: "support", permission: "support:ticket:write", element: <SupportPage /> },
      { to: "/chat-history", label: "Lịch sử chat", icon: "chat", permission: "support:conversation:read_all", element: <ChatHistoryPage /> },
      { to: "/support-stats", label: "Chất lượng phản hồi", icon: "sla", permission: "support:conversation:read_all", element: <SupportStatsPage /> },
    ],
  },
  {
    name: "Tài chính",
    items: [
      { to: "/finance", label: "Công nợ tài xế", title: "Công nợ tài xế (khách trả tiền mặt)", icon: "wallet", permission: "finance:wallet:read", element: <FinancePage /> },
    ],
  },
  {
    name: "Kinh doanh",
    items: [
      { to: "/pricing", label: "Bảng giá", title: "Bảng giá (Giá 1 / Giá 2)", icon: "tag", permission: "pricing:rule:write", element: <PricingPage /> },
      { to: "/promotions", label: "Voucher", title: "Voucher và khuyến mãi", icon: "promo", permission: ["pricing:promo:write", "pricing:rule:write"], element: <PromotionsPage /> },
      { to: "/qr-points", label: "Mã QR quán, gara", title: "Mã QR ở quán và gara", icon: "qr", permission: "partner:partner:read", element: <QrPointsPage /> },
    ],
  },
  {
    name: "Quản trị",
    items: [
      { to: "/staff", label: "Nhân sự", title: "Nhân sự nội bộ", icon: "staff", permission: "iam:staff:read", element: <StaffPage /> },
      { to: "/roles", label: "Vai trò & quyền", icon: "roles", permission: "iam:role:read", element: <RolesPage /> },
      { to: "/system", label: "Hệ thống", title: "Hệ thống & tải app", icon: "server", permission: "ops:fleet:read", element: <SystemPage /> },
      { to: "/audit", label: "Nhật ký thao tác", icon: "audit", permission: "audit:log:read", element: <AuditPage /> },
    ],
  },
];

const ROLE_LABEL: Record<string, string> = {
  super_admin: "Quản trị hệ thống",
  ops_manager: "Trưởng vận hành",
  dispatcher: "Điều phối",
  cs_agent: "Nhân viên CSKH",
  cs_lead: "Trưởng nhóm CSKH",
  driver_ops: "Vận hành tài xế",
  risk_analyst: "Kiểm soát rủi ro",
  finance_accountant: "Kế toán",
  finance_manager: "Trưởng phòng tài chính",
};

const IS_PROD = !["localhost", "127.0.0.1"].includes(window.location.hostname) && !/^192\.168\.|^10\./.test(window.location.hostname);

function useRiskCount(enabled: boolean) {
  const [n, setN] = useState(0);
  useEffect(() => {
    if (!enabled) return;
    let alive = true;
    const load = () =>
      api.get<unknown[]>("/ops/risk/queue?limit=300").then((r) => alive && setN(r.length)).catch(() => undefined);
    void load();
    const t = setInterval(load, 60_000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, [enabled]);
  return n;
}

/** Số cảnh báo SOS chưa có người nhận. Hỏi mỗi 10 giây; có cảnh báo mới thì kêu một tiếng ngắn. */
function useSosCount(enabled: boolean) {
  const [n, setN] = useState(0);
  useEffect(() => {
    if (!enabled) return;
    let alive = true;
    let last = 0;
    const load = () =>
      api.get<{ open: number }>("/ops/safety/summary").then((r) => {
        if (!alive) return;
        if (r.open > last) beep();
        last = r.open;
        setN(r.open);
      }).catch(() => undefined);
    void load();
    const t = setInterval(load, 10_000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, [enabled]);
  return n;
}

function beep() {
  try {
    const ctx = new AudioContext();
    const o = ctx.createOscillator();
    const g = ctx.createGain();
    o.frequency.value = 880;
    g.gain.setValueAtTime(0.15, ctx.currentTime);
    g.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.6);
    o.connect(g).connect(ctx.destination);
    o.start();
    o.stop(ctx.currentTime + 0.6);
  } catch {
    // Trình duyệt chặn âm thanh khi chưa có thao tác nào: bỏ qua, banner vẫn hiện.
  }
}

function useClock() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 30_000);
    return () => clearInterval(t);
  }, []);
  return now.toLocaleString("vi-VN", { weekday: "long", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit", timeZone: "Asia/Ho_Chi_Minh" });
}

export function App() {
  const { me, loading, logout, can } = useAuth();
  const location = useLocation();
  const riskCount = useRiskCount(Boolean(me) && can("risk:queue:read"));
  const sosCount = useSosCount(Boolean(me) && can("ops:fleet:read"));
  const clock = useClock();

  if (loading) return <div className="loading">Đang tải…</div>;
  if (!me) return <LoginPage />;

  const groups = GROUPS.map((g) => ({ ...g, items: g.items.filter((i) => i.permission === null || (Array.isArray(i.permission) ? i.permission.some(can) : can(i.permission))) })).filter((g) => g.items.length);
  const visible = groups.flatMap((g) => g.items);
  const home = visible[0]?.to ?? "/approvals";
  const current = visible.find((i) => location.pathname.startsWith(i.to));
  const currentGroup = groups.find((g) => g.items.includes(current as Item));

  return (
    <div className="shell">
      <aside>
        <div className="brand">
          <img src="/wordmark-white.png" alt="GoAn" />
          <span>Console</span>
        </div>
        <nav aria-label="Điều hướng chính">
          {groups.map((g) => (
            <div key={g.name}>
              <div className="nav-group">{g.name}</div>
              {g.items.map((item) => (
                <NavLink key={item.to} to={item.to} className={({ isActive }) => (isActive ? "on" : "")}>
                  <Icon name={item.icon} />
                  {item.label}
                  {item.to === "/risk" && riskCount > 0 ? <span className="count">{riskCount}</span> : null}
                  {item.to === "/safety" && sosCount > 0 ? <span className="count count-sos">{sosCount}</span> : null}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
        <div className="who">
          <span className="name">{me.full_name}</span>
          <span className="role">{me.roles.map((r) => ROLE_LABEL[r] ?? r).join(", ") || "Chưa gán vai trò"}</span>
          <button className="btn" onClick={() => void logout()}>Đăng xuất</button>
        </div>
      </aside>

      <div className="main-col">
        <header className="topbar">
          <div>
            <div className="crumb">{currentGroup?.name ?? "GoAn"}</div>
            <h1>{current?.title ?? current?.label ?? "Console"}</h1>
          </div>
          <div className="spacer" />
          <span className="clock">{clock}</span>
          <span className={`env ${IS_PROD ? "env-prod" : "env-dev"}`}>{IS_PROD ? "Đang chạy thật" : "Máy thử nghiệm"}</span>
        </header>
        {sosCount > 0 && !location.pathname.startsWith("/safety") ? (
          <Link to="/safety" className="sos-banner" role="alert">
            <strong>{sosCount} cảnh báo SOS chưa có người nhận.</strong> Mở để xử lý ngay.
          </Link>
        ) : null}
        <main>
          <Routes>
            {visible.map((item) => (
              <Route key={item.to} path={item.to} element={item.element} />
            ))}
            {/* Vào thẳng đường dẫn không có quyền thì đưa về trang đầu tiên được phép. Backend vẫn là nơi chặn thật. */}
            <Route path="*" element={<Navigate to={home} replace />} />
          </Routes>
        </main>
      </div>
    </div>
  );
}
