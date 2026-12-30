import { useCallback, useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type FormEvent, type MouseEvent } from "react";
import { flushSync } from "react-dom";
import { Link, Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { api } from "@/api/client";
import { moveTo } from "@/auth/handoff";
import { useAuth } from "@/auth/useAuth";
import { Icon } from "@/components/Icon";
import { Modal } from "@/components/Ask";
import { toast } from "@/components/toast";
import { CountsProvider, useLiveCounts, type Counts } from "@/counts";
import { ROLE_LABEL, message } from "@/lib";
import { calm } from "@/live/gl";
import { LoginPage } from "@/pages/LoginPage";
import { Requests } from "@/pages/RequestsPage";
import { PAGES, TITLED, hereRoom, hostsByRoom, keepRoom, pathsOf, roomById, roomsFor, tabAt, type Room, type RoomId } from "@/rooms";

const IS_PROD = !["localhost", "127.0.0.1"].includes(window.location.hostname) && !/^192\.168\.|^10\.|\.localhost$/.test(window.location.hostname);
const icon = (id: RoomId) => `/rooms/${id}.webp`;
const waitingIn = (r: Room, counts: Counts) => r.tabs.reduce((n, t) => n + (counts[t.to] ?? 0), 0);

export function App() {
  const { me, loading, can, logout } = useAuth();
  const { counts, manualOtp } = useLiveCounts();
  const here = useLocation();
  const go = useNavigate();
  const [picked, setPicked] = useState<string | null>(hereRoom);
  const [hosts, setHosts] = useState<Partial<Record<RoomId, string>>>({});
  const [box, setBox] = useState<"rooms" | "jump" | "password" | "mine" | null>(null);
  const [door, setDoor] = useState<{ room: Room; host: string; x: number; y: number } | null>(null);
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

  function enter(target: Room, path: string, x = window.innerWidth / 2, y = 60) {
    setBox(null);
    const host = hosts[target.id];
    if (host && host !== location.host) {
      setDoor({ room: target, host, x, y });
      return void cross(target, host, path);
    }
    const change = () => { setPicked(target.id); go(path); window.scrollTo(0, 0); };
    if (target.id === room!.id || !document.startViewTransition || calm()) return change();
    const r = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y));
    document.startViewTransition(() => { flushSync(change); document.documentElement.dataset.room = target.id; }).ready.then(() => {
      document.documentElement.animate({ clipPath: [`circle(0 at ${x}px ${y}px)`, `circle(${r}px at ${x}px ${y}px)`] }, { duration: 560, easing: "cubic-bezier(.3,.7,.2,1)", pseudoElement: "::view-transition-new(root)" });
    }).catch(() => undefined);
  }

  const page = tab ? PAGES[tab.to.split("?")[0]!] : undefined;
  const sos = counts["/safety"] ?? 0;
  return (
    <CountsProvider value={counts}>
      <Band room={room} many={rooms.length > 1} current={tab?.to} counts={counts} host={location.host} name={me.full_name} onRooms={() => setBox("rooms")} onJump={() => setBox("jump")}>
        <b>{me.full_name}</b>
        <p>{me.roles.map((r) => ROLE_LABEL[r] ?? r).join(", ") || "Chưa gán vai trò"}</p>
        <button type="button" className="btn" onClick={() => { document.querySelector<HTMLElement>(".band-btn.me")?.focus(); setBox("mine"); }}>Đề xuất của tôi</button>
        <button type="button" className="btn" onClick={() => { document.querySelector<HTMLElement>(".band-btn.me")?.focus(); setBox("password"); }}>Đổi mật khẩu</button>
        <button type="button" className="btn" onClick={() => void logout()}>Đăng xuất</button>
      </Band>
      {sos > 0 && !/^\/(safety|fleet)/.test(here.pathname) ? <Link to="/safety" className="sos-banner" role="alert"><strong>{sos} cảnh báo SOS chưa có người nhận.</strong> Mở để xử lý ngay.</Link> : null}
      <main className={page?.full ? "full" : ""}>
        {tab && !TITLED.has(tab.to) ? <h1 className={page?.full ? "sr" : "page-name"}>{tab.label}</h1> : null}
        <Routes>
          {pathsOf(rooms).map((p) => <Route key={p} path={p} element={PAGES[p]!.element} />)}
          <Route path="*" element={<Navigate to={room.tabs[0]!.to} replace />} />
        </Routes>
      </main>
      {box === "rooms" ? <Picker rooms={rooms} counts={counts} onPick={enter} onClose={() => setBox(null)} /> : null}
      {box === "jump" ? <JumpBox rooms={rooms} first={room} onOpen={enter} onClose={() => setBox(null)} /> : null}
      {box === "mine" ? <Modal title="Đề xuất của tôi" wide onClose={() => setBox(null)}><Requests mine /></Modal> : null}
      {box === "password" ? <PasswordBox onClose={() => setBox(null)} onDone={() => void logout()} /> : null}
      {door ? <div className="door" data-room={door.room.id} role="status" style={{ "--x": `${door.x}px`, "--y": `${door.y}px` } as CSSProperties}><img src={icon(door.room.id)} alt="" />{door.room.name}<small>{door.host}</small></div> : null}
    </CountsProvider>
  );
}

interface BandProps { room: Room; many: boolean; current?: string; counts: Counts; host: string; name: string; onRooms: () => void; onJump: () => void; children: React.ReactNode }

function Band({ room, many, current, counts, host, name, onRooms, onJump, children }: BandProps) {
  const nav = useRef<HTMLElement>(null);
  const [ink, setInk] = useState({ left: 0, width: 0 });
  useLayoutEffect(() => {
    const el = nav.current;
    if (!el) return;
    const measure = () => {
      const on = el.querySelector<HTMLElement>(".on");
      setInk(on ? { left: on.offsetLeft + 13, width: on.offsetWidth - 26 } : { left: 0, width: 0 });
    };
    measure();
    const on = el.querySelector<HTMLElement>(".on");
    if (on) el.scrollTo({ left: on.offsetLeft - (el.clientWidth - on.offsetWidth) / 2, behavior: calm() ? "auto" : "smooth" });
    const watch = new ResizeObserver(measure);
    for (const a of el.children) watch.observe(a);
    return () => watch.disconnect();
  }, [room.id, current, room.tabs.length]);
  const title = <><img src={icon(room.id)} alt="" /><span><b>{room.name}</b><small>{host}</small></span></>;
  const initials = name.trim().split(/\s+/).slice(-2).map((w) => w[0]).join("").toUpperCase();
  return (
    <header className="band">
      <img className="logo" src="/wordmark-white.png" alt="GoAn" />
      {many ? <button type="button" className="room" aria-haspopup="dialog" aria-label={`Phòng ${room.name}, bấm để đổi phòng`} onClick={onRooms}>{title}<i className="caret" /></button> : <div className="room">{title}</div>}
      <nav ref={nav} aria-label={`Mục của phòng ${room.name}`}>
        {room.tabs.map((t) => (
          <Link key={t.to} to={t.to} className={t.to === current ? "on" : ""} aria-current={t.to === current ? "page" : undefined}>
            {t.label}{counts[t.to] ? <span className={t.to === "/safety" ? "count count-sos" : "count"}>{counts[t.to]}</span> : null}
          </Link>
        ))}
        <i style={ink} />
      </nav>
      {IS_PROD ? null : <span className="env">Máy thử</span>}
      <button type="button" className="band-btn" aria-label="Tìm mục" title={`Tìm mục, ${/Mac/.test(navigator.platform) ? "⌘K" : "Ctrl K"}`} onClick={onJump}><Icon name="search" /></button>
      <button type="button" className="band-btn me" aria-label="Tài khoản của bạn" {...{ popovertarget: "me-card" }}>{initials}</button>
      <div id="me-card" className="me-card" {...{ popover: "auto" }}>{children}</div>
    </header>
  );
}

function Picker({ rooms, counts, onPick, onClose }: { rooms: Room[]; counts: Counts; onPick: (r: Room, path: string, x: number, y: number) => void; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (el && !el.open) el.showModal();
    return () => el?.close();
  }, []);
  function choose(e: MouseEvent, r: Room) {
    const at = e.currentTarget.getBoundingClientRect();
    onPick(r, r.tabs[0]!.to, at.x + at.width / 2, at.y + at.height / 2);
  }
  return (
    <dialog ref={ref} className="picker" aria-label="Chọn phòng ban" onCancel={(e) => { e.preventDefault(); onClose(); }} onMouseDown={(e) => { if (e.target === ref.current) onClose(); }}>
      <div style={{ "--cols": rooms.length } as CSSProperties}>
        {rooms.map((r, n) => {
          const wait = waitingIn(r, counts);
          return (
            <button key={r.id} type="button" data-room={r.id} style={{ "--n": n } as CSSProperties} onClick={(e) => choose(e, r)}>
              <img src={icon(r.id)} alt="" />
              {wait ? <i className="count" style={{ fontStyle: "normal" }} aria-label={`${wait} việc đang chờ`}>{wait}</i> : null}
              <b>{r.name}</b><span>{r.note}</span>
            </button>
          );
        })}
      </div>
    </dialog>
  );
}

const plain = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/gi, "d").toLowerCase();

function JumpBox({ rooms, first, onOpen, onClose }: { rooms: Room[]; first: Room; onOpen: (r: Room, path: string) => void; onClose: () => void }) {
  const [q, setQ] = useState("");
  const all = [first, ...rooms.filter((r) => r !== first)].flatMap((r) => r.tabs.map((t) => ({ room: r, tab: t })));
  const found = all.filter(({ room, tab }) => plain(`${tab.label} ${room.name}`).includes(plain(q.trim())));
  return (
    <Modal title="Tìm mục" onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); const hit = found[0]; if (hit) onOpen(hit.room, hit.tab.to); }}>
        <input type="search" autoFocus aria-label="Tên mục" placeholder="Ví dụ: thu chi, voucher, tài xế" value={q} onChange={(e) => setQ(e.target.value)} />
        <div className="jump-list">
          {found.map(({ room, tab }) => <button key={room.id + tab.to} type="button" onClick={() => onOpen(room, tab.to)}><img src={icon(room.id)} alt="" />{tab.label}<small>{room.name}</small></button>)}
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
