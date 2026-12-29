import { useEffect, useRef, useState, type FormEvent, type ReactElement } from "react";
import { Link, NavLink, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Icon } from "@/components/Icon";
import { Modal } from "@/components/Ask";
import { ROLE_LABEL, message } from "@/lib";
import { AuditPage } from "@/pages/AuditPage";
import { DriversPage } from "@/pages/DriversPage";
import { FinancePage } from "@/pages/FinancePage";
import { FleetPage } from "@/pages/FleetPage";
import { LoginPage } from "@/pages/LoginPage";
import { OverviewPage } from "@/pages/OverviewPage";
import { PilotOtpPage } from "@/pages/PilotOtpPage";
import { PricingPage } from "@/pages/PricingPage";
import { PromotionsPage } from "@/pages/PromotionsPage";
import { QrPointsPage } from "@/pages/QrPointsPage";
import { RegistrationsPage } from "@/pages/RegistrationsPage";
import { RiskPage } from "@/pages/RiskPage";
import { SafetyPage } from "@/pages/SafetyPage";
import { StaffPage } from "@/pages/StaffPage";
import { SupportPage } from "@/pages/SupportPage";
import { SystemPage } from "@/pages/SystemPage";
import { TripsPage } from "@/pages/TripsPage";
import { VenueBannersPage } from "@/pages/VenueBannersPage";

interface Item {
  to: string;
  label: string;
  icon: string;
  permission: string | string[];
  element: ReactElement;
}

const GROUPS: { name: string; items: Item[] }[] = [
  {
    name: "Trực ca",
    items: [
      { to: "/overview", label: "Hôm nay", icon: "overview", permission: "analytics:report:read", element: <OverviewPage /> },
      { to: "/support", label: "Hỗ trợ", icon: "support", permission: "support:ticket:write", element: <SupportPage /> },
      { to: "/safety", label: "Cảnh báo SOS", icon: "sos", permission: "safety:alert:handle", element: <SafetyPage /> },
      { to: "/trips", label: "Chuyến đi", icon: "trips", permission: "trip:trip:read_all", element: <TripsPage /> },
      { to: "/fleet", label: "Bản đồ tài xế", icon: "fleet", permission: "ops:fleet:read", element: <FleetPage /> },
      { to: "/pilot-otp", label: "Mã đăng nhập", icon: "key", permission: "auth:otp:read", element: <PilotOtpPage /> },
    ],
  },
  {
    name: "Tài xế",
    items: [
      { to: "/registrations", label: "Duyệt tài xế", icon: "approvals", permission: "driver:profile:read", element: <RegistrationsPage /> },
      { to: "/drivers", label: "Danh sách tài xế", icon: "drivers", permission: "driver:profile:read", element: <DriversPage /> },
      { to: "/finance", label: "Công nợ tài xế", icon: "wallet", permission: "finance:wallet:read", element: <FinancePage /> },
      { to: "/risk", label: "Nghi gian lận", icon: "risk", permission: "risk:queue:read", element: <RiskPage /> },
    ],
  },
  {
    name: "Kinh doanh",
    items: [
      { to: "/pricing", label: "Bảng giá", icon: "tag", permission: "pricing:rule:write", element: <PricingPage /> },
      { to: "/promotions", label: "Voucher", icon: "promo", permission: ["pricing:promo:write", "pricing:rule:write"], element: <PromotionsPage /> },
      { to: "/venue-banners", label: "Banner quán", icon: "photo", permission: "pricing:promo:write", element: <VenueBannersPage /> },
      { to: "/qr-points", label: "Mã QR quán, gara", icon: "qr", permission: "partner:partner:read", element: <QrPointsPage /> },
    ],
  },
  {
    name: "Quản trị",
    items: [
      { to: "/staff", label: "Nhân viên và quyền", icon: "staff", permission: "iam:staff:read", element: <StaffPage /> },
      { to: "/audit", label: "Nhật ký thao tác", icon: "audit", permission: "audit:log:read", element: <AuditPage /> },
      { to: "/system", label: "Hệ thống", icon: "server", permission: "iam:staff:read", element: <SystemPage /> },
    ],
  },
];

const IS_PROD = !["localhost", "127.0.0.1"].includes(window.location.hostname) && !/^192\.168\.|^10\./.test(window.location.hostname);

function useCount(path: string | null, read: (r: never) => number, every: number, onRise?: () => void) {
  const [n, setN] = useState(0);
  const cb = useRef({ read, onRise });
  cb.current = { read, onRise };
  useEffect(() => {
    if (!path) return;
    let alive = true;
    let last = 0;
    const load = () =>
      api.get<never>(path).then((r) => {
        if (!alive) return;
        const next = cb.current.read(r);
        if (next > last) cb.current.onRise?.();
        last = next;
        setN(next);
      }).catch(() => undefined);
    void load();
    const t = setInterval(load, every);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, [path, every]);
  return n;
}

let speaker: AudioContext | null = null;
const wake = () => {
  speaker ??= new AudioContext();
  void speaker.resume();
};
window.addEventListener("pointerdown", wake);
window.addEventListener("keydown", wake);

function beep() {
  try {
    speaker ??= new AudioContext();
    const ctx = speaker;
    void ctx.resume();
    const o = ctx.createOscillator();
    const g = ctx.createGain();
    o.frequency.value = 880;
    g.gain.setValueAtTime(0.15, ctx.currentTime);
    g.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.6);
    o.connect(g).connect(ctx.destination);
    o.start();
    o.stop(ctx.currentTime + 0.6);
  } catch {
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
  const on = (permission: string, path: string) => (me && can(permission) ? path : null);
  const sosCount = useCount(on("safety:alert:handle", "/ops/safety/summary"), (r: { open: number }) => r.open, 10_000, beep);
  const counts: Record<string, number> = {
    "/safety": sosCount,
    "/support": useCount(on("support:ticket:write", `/ops/support/queue?limit=1${can("*") || !can("support:conversation:read_all") ? "" : "&team=cs"}`), (r: { counts: { todo: number } }) => r.counts.todo, 20_000),
    "/registrations": useCount(on("driver:profile:approve", "/ops/driver-applications?status=submitted"), (r: { counts: Record<string, number> }) => (r.counts.submitted ?? 0) + (r.counts.video_verified ?? 0), 60_000),
    "/risk": useCount(on("risk:queue:read", "/ops/risk/queue?limit=300"), (r: unknown[]) => r.length, 60_000),
  };
  const manualOtp = useCount(on("auth:otp:read", "/ops/pilot/otps"), (r: { enabled: boolean }) => (r.enabled ? 1 : 0), 600_000) > 0;
  const [password, setPassword] = useState(false);
  const waiting = (counts["/support"] ?? 0) + sosCount;
  useEffect(() => {
    document.title = `${waiting ? `(${waiting}) ` : ""}GoAn Console`;
  }, [waiting]);
  const clock = useClock();

  if (loading) return <div className="loading">Đang tải…</div>;
  if (!me) return <LoginPage />;

  const allowed = (i: Item) => (Array.isArray(i.permission) ? i.permission.some(can) : can(i.permission)) && (i.to !== "/pilot-otp" || manualOtp);
  const groups = GROUPS.map((g) => ({ ...g, items: g.items.filter(allowed) })).filter((g) => g.items.length);
  const visible = groups.flatMap((g) => g.items);
  const home = visible[0]?.to;
  const current = visible.find((i) => location.pathname.startsWith(i.to));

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
                  {counts[item.to] ? <span className={item.to === "/safety" ? "count count-sos" : "count"}>{counts[item.to]}</span> : null}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
        <div className="who">
          <span className="name">{me.full_name}</span>
          <span className="role">{me.roles.map((r) => ROLE_LABEL[r] ?? r).join(", ") || "Chưa gán vai trò"}</span>
          <div className="who-do">
            <button type="button" className="link" onClick={() => setPassword(true)}>Đổi mật khẩu</button>
            <button type="button" className="link" onClick={() => void logout()}>Đăng xuất</button>
          </div>
        </div>
      </aside>

      <div className="main-col">
        <header className="topbar">
          <h1>{current?.label ?? "Console"}</h1>
          <div className="spacer" />
          <span className="clock">{clock}</span>
          {IS_PROD ? null : <span className="env env-dev">Máy thử nghiệm</span>}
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
            <Route path="*" element={home ? <Navigate to={home} replace /> : <p className="empty">Tài khoản của bạn chưa được giao vai trò. Nhờ Boss mở mục Nhân viên và quyền để giao.</p>} />
          </Routes>
        </main>
      </div>
      {password ? <PasswordBox onClose={() => setPassword(false)} onDone={() => void logout()} /> : null}
    </div>
  );
}

function PasswordBox({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const [f, setF] = useState({ current_password: "", new_password: "", again: "" });
  const [state, setState] = useState<{ error?: string; done?: boolean }>({});
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF((p) => ({ ...p, [k]: e.target.value }));
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (f.new_password !== f.again) return setState({ error: "Hai lần nhập mật khẩu mới chưa giống nhau" });
    try {
      await api.post("/ops/auth/password", { current_password: f.current_password, new_password: f.new_password });
      setState({ done: true });
    } catch (err) {
      setState({ error: message(err) });
    }
  }
  return (
    <Modal title="Đổi mật khẩu" onClose={state.done ? onDone : onClose}>
      {state.done ? <><p>Đã đổi. Mọi máy đang mở Console bằng tài khoản này phải đăng nhập lại.</p><footer><button className="btn btn-primary" onClick={onDone}>Đăng nhập lại</button></footer></> : (
        <form onSubmit={submit}>
          <label>Mật khẩu đang dùng<input type="password" autoComplete="current-password" value={f.current_password} onChange={set("current_password")} required /></label>
          <label>Mật khẩu mới, ít nhất 12 ký tự<input type="password" autoComplete="new-password" minLength={12} value={f.new_password} onChange={set("new_password")} required /></label>
          <label>Nhập lại mật khẩu mới<input type="password" autoComplete="new-password" value={f.again} onChange={set("again")} required /></label>
          {state.error ? <p className="error">{state.error}</p> : null}
          <footer><button type="button" className="btn" onClick={onClose}>Quay lại</button><button type="submit" className="btn btn-primary">Đổi mật khẩu</button></footer>
        </form>
      )}
    </Modal>
  );
}
