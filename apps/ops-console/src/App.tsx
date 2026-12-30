import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link, Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { api } from "@/api/client";
import { moveTo } from "@/auth/handoff";
import { useAuth } from "@/auth/useAuth";
import { SlotsProvider } from "@/components/Head";
import { Icon } from "@/components/Icon";
import { Modal } from "@/components/Ask";
import { toast } from "@/components/toast";
import { CountsProvider, useLiveCounts, type Counts } from "@/counts";
import { ROLE_LABEL, message } from "@/lib";
import { LoginPage } from "@/pages/LoginPage";
import { Mine } from "@/pages/payroll/Mine";
import { PAGES, hereRoom, hostsByRoom, keepRoom, logo, pathsOf, roomById, roomsFor, tabAt, type Room, type RoomId } from "@/rooms";

const IS_PROD = !["localhost", "127.0.0.1"].includes(window.location.hostname) && !/^192\.168\.|^10\.|\.localhost$/.test(window.location.hostname);
const waitingIn = (r: Room, counts: Counts) => r.tabs.reduce((n, t) => n + (counts[t.to] ?? 0), 0);

export function App() {
  const { me, loading, can, logout } = useAuth();
  const { counts, manualOtp } = useLiveCounts();
  const here = useLocation();
  const go = useNavigate();
  const [picked, setPicked] = useState<string | null>(hereRoom);
  const [hosts, setHosts] = useState<Partial<Record<RoomId, string>>>({});
  const [box, setBox] = useState<"jump" | "password" | "mine" | null>(null);
  const [door, setDoor] = useState<{ room: Room; host: string } | null>(null);
  const [menu, setMenu] = useState(false);
  const [note, setNote] = useState<HTMLElement | null>(null);
  const [actions, setActions] = useState<HTMLElement | null>(null);
  const slots = useMemo(() => ({ note, actions }), [note, actions]);
  const leaving = useRef(false);

  const rooms = me ? roomsFor(can, manualOtp) : [];
  const mine = rooms.find((r) => r.id === ((history.state as { room?: string } | null)?.room ?? picked));
  const known = rooms.some((r) => tabAt(r, here.pathname, here.search));
  const room = (mine && (!known || tabAt(mine, here.pathname, here.search)) ? mine : null) ?? rooms.find((r) => tabAt(r, here.pathname, here.search)) ?? mine ?? rooms[0];
  const tab = room && tabAt(room, here.pathname, here.search);
  const look = room?.id ?? hereRoom() ?? "dieuhanh";

  useLayoutEffect(() => { document.documentElement.dataset.room = look; }, [look]);
  useEffect(() => {
    if (!room) return;
    setPicked(room.id);
    keepRoom(room.id);
  }, [room?.id, here.key]);
  useEffect(() => {
    const back = (e: PageTransitionEvent) => { if (e.persisted) { leaving.current = false; setDoor(null); } };
    window.addEventListener("pageshow", back);
    return () => window.removeEventListener("pageshow", back);
  }, []);
  useEffect(() => {
    if (me) void api.get<{ hosts: string[] }>("/ops/auth/rooms").then((r) => setHosts(hostsByRoom(r.hosts)), () => undefined);
  }, [me?.id]);

  const cross = useCallback(async (target: Room, host: string, path: string, instead = false) => {
    if (leaving.current) return;
    leaving.current = true;
    try {
      await moveTo(host, path, instead);
    } catch (e) {
      leaving.current = false;
      setDoor(null);
      setPicked(target.id);
      toast(message(e, "Chưa mở được địa chỉ của phòng này"));
      go(path);
    }
  }, [go]);

  useEffect(() => setMenu(false), [here.key, Boolean(me)]);
  useEffect(() => {
    if (!menu) return;
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") setMenu(false); };
    window.addEventListener("keydown", key);
    const narrow = window.matchMedia("(max-width: 900px)");
    const widen = () => { if (!narrow.matches) setMenu(false); };
    narrow.addEventListener("change", widen);
    const work = document.querySelector<HTMLElement>(".work");
    if (work) work.inert = true;
    document.querySelector<HTMLElement>("#side [aria-current]")?.focus();
    return () => {
      window.removeEventListener("keydown", key);
      narrow.removeEventListener("change", widen);
      if (work) work.inert = false;
      document.querySelector<HTMLElement>(".head-menu")?.focus({ preventScroll: true });
    };
  }, [menu]);

  const away = room ? hosts[room.id] : undefined;
  const lost = Boolean(away && away !== location.host && Object.values(hosts).includes(location.host));
  useEffect(() => {
    if (lost && room && away && tab) void cross(room, away, here.pathname + here.search, true);
  }, [lost, away, room?.id, Boolean(tab)]);

  const waiting = (counts["/support"] ?? 0) + (counts["/safety"] ?? 0);
  useEffect(() => { document.title = `${waiting ? `(${waiting}) ` : ""}${roomById(look)?.name ?? "Console"}, GoAn`; }, [waiting, look]);
  useEffect(() => {
    const key = (e: KeyboardEvent) => { if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setBox("jump"); } };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);

  if (loading) return <div className="loading">Đang tải…</div>;
  if (!me) return <LoginPage />;
  if (!room) return <main><p className="empty">Tài khoản của bạn chưa được giao vai trò. Nhờ Boss mở mục Nhân viên và quyền để giao.</p><div className="actions" style={{ justifyContent: "center" }}><button type="button" className="btn" onClick={() => void logout()}>Đăng xuất</button></div></main>;

  function enter(target: Room, path: string) {
    setBox(null);
    const host = hosts[target.id];
    if (host && host !== location.host) {
      setDoor({ room: target, host });
      return void cross(target, host, path);
    }
    setPicked(target.id);
    go(path);
    window.scrollTo(0, 0);
  }

  const page = tab ? PAGES[tab.to.split("?")[0]!] : undefined;
  const sos = counts["/safety"] ?? 0;
  const others = rooms.filter((r) => r.id !== room.id);
  const open = (what: "mine" | "password") => { document.querySelector<HTMLElement>(".side-me")?.focus(); setBox(what); };
  return (
    <CountsProvider value={counts}>
      <SlotsProvider value={slots}>
        <div className={menu ? "app menu-open" : "app"}>
          <button type="button" className="veil" aria-label="Đóng menu" tabIndex={menu ? 0 : -1} onClick={() => setMenu(false)} />
          <Side room={room} current={tab?.to} counts={counts} name={me.full_name} job={me.roles.map((r) => ROLE_LABEL[r] ?? r).join(", ") || "Chưa gán vai trò"} onJump={() => setBox("jump")}>
            {others.length ? (
              <div className="rooms">
                <b>Mở phòng khác</b>
                {others.map((r) => <button key={r.id} type="button" onClick={() => enter(r, r.tabs[0]!.to)}>{r.name}{waitingIn(r, counts) ? <span className="count">{waitingIn(r, counts)}</span> : null}</button>)}
              </div>
            ) : null}
            <button type="button" onClick={() => open("mine")}>Hồ sơ của tôi</button>
            <button type="button" onClick={() => open("password")}>Đổi mật khẩu</button>
            <button type="button" onClick={() => void logout()}>Đăng xuất</button>
          </Side>
          <div className="work">
            {sos > 0 && !/^\/(safety|fleet)/.test(here.pathname) ? <Link to="/safety" className="sos-banner" role="alert"><strong>{sos} cảnh báo SOS chưa có người nhận.</strong> Mở để xử lý ngay.</Link> : null}
            <div className="head-bar">
              <button type="button" className="head-menu" aria-label="Mở menu" aria-expanded={menu} aria-controls="side" onClick={() => setMenu(true)}><Icon name="menu" /></button>
              <img src={logo(room.id)} alt="GoAn" />
              <span>{room.name}</span>
            </div>
            <header className="head">
              <div className="head-title"><h1>{tab?.label ?? room.name}</h1><p ref={setNote} /></div>
              {IS_PROD ? null : <span className="env">Máy thử</span>}
              <div className="head-actions" ref={setActions} />
            </header>
            <main className={page?.full ? "full" : ""}>
              <Routes>
                {pathsOf(rooms).map((p) => <Route key={p} path={p} element={PAGES[p]!.element} />)}
                <Route path="*" element={<Navigate to={room.tabs[0]!.to} replace />} />
              </Routes>
            </main>
          </div>
        </div>
        {box === "jump" ? <JumpBox rooms={rooms} first={room} onOpen={enter} onClose={() => setBox(null)} /> : null}
        {box === "mine" ? <Mine onClose={() => setBox(null)} /> : null}
        {box === "password" ? <PasswordBox onClose={() => setBox(null)} onDone={() => void logout()} /> : null}
        {door ? <div className="door" data-room={door.room.id} role="status"><img src={logo(door.room.id)} alt="GoAn" /><b>{door.room.name}</b><small>Đang mở {door.host}</small></div> : null}
      </SlotsProvider>
    </CountsProvider>
  );
}

interface SideProps { room: Room; current?: string; counts: Counts; name: string; job: string; onJump: () => void; children: ReactNode }

function Side({ room, current, counts, name, job, onJump, children }: SideProps) {
  const groups = [...new Set(room.tabs.map((t) => t.group))];
  const initials = name.trim().split(/\s+/).slice(-2).map((w) => w[0]).join("").toUpperCase();
  return (
    <aside className="side" id="side">
      <Link className="side-logo" to={room.tabs[0]!.to} aria-label={`GoAn ${room.name}, về trang đầu`}><img src={logo(room.id)} width={647} height={245} alt="" /></Link>
      <p className="side-room">{room.name}</p>
      <button type="button" className="side-find" onClick={onJump}><Icon name="search" />Tìm mục<kbd>{/Mac/.test(navigator.platform) ? "⌘K" : "Ctrl K"}</kbd></button>
      <nav aria-label={`Mục của phòng ${room.name}`}>
        {groups.map((g) => (
          <div key={g} role={g ? "group" : undefined} aria-label={g || undefined}>
            {g ? <span aria-hidden="true">{g}</span> : null}
            {room.tabs.filter((t) => t.group === g).map((t) => (
              <Link key={t.to} to={t.to} aria-current={t.to === current ? "page" : undefined}>
                <Icon name={t.icon} />{t.label}{counts[t.to] ? <i className={t.to === "/safety" ? "count count-sos" : "count"}>{counts[t.to]}</i> : null}
              </Link>
            ))}
          </div>
        ))}
      </nav>
      <button type="button" className="side-me" {...{ popovertarget: "me-card" }}><i aria-hidden="true">{initials}</i><span><b>{name}</b><small>{job}</small></span><Icon name="down" /></button>
      <div id="me-card" className="me-card" {...{ popover: "auto" }}>{children}</div>
    </aside>
  );
}

const plain = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/gi, "d").toLowerCase();

function JumpBox({ rooms, first, onOpen, onClose }: { rooms: Room[]; first: Room; onOpen: (r: Room, path: string) => void; onClose: () => void }) {
  const [q, setQ] = useState("");
  const all = [first, ...rooms.filter((r) => r !== first)].flatMap((r) => r.tabs.map((t) => ({ room: r, tab: t })));
  const found = all.filter(({ room, tab }) => plain(`${tab.label} ${room.name}`).includes(plain(q.trim())));
  return (
    <Modal plain title="Tìm mục" onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); const hit = found[0]; if (hit) onOpen(hit.room, hit.tab.to); }}>
        <input type="search" autoFocus aria-label="Tên mục" placeholder="Ví dụ: thu chi, voucher, tài xế" value={q} onChange={(e) => setQ(e.target.value)} />
        <div className="jump-list">
          {found.map(({ room, tab }) => <button key={room.id + tab.to} type="button" onClick={() => onOpen(room, tab.to)}><Icon name={tab.icon} />{tab.label}<small>{room.name}</small></button>)}
          {found.length ? null : <p className="muted">Không có mục nào khớp.</p>}
        </div>
      </form>
    </Modal>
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
    <Modal plain={state.done} title="Đổi mật khẩu" onClose={state.done ? onDone : onClose}>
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
