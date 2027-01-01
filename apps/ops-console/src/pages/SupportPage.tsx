import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Badge, Button, Card, Empty, ErrorText } from "@goan/ui";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Modal, useAsk } from "@/components/Ask";
import { Head } from "@/components/Head";
import { Icon } from "@/components/Icon";
import { Messages, type ChatMessage } from "@/components/Messages";
import { PhoneButton } from "@/components/PhoneButton";
import { toast } from "@/components/toast";
import { ROLE_LABEL, TEAM_LABEL, TRIP_STATUS, ago, message, utc, vnd, when } from "@/lib";
import { ERASE_SUBJECT, EraseBox } from "./EraseBox";
import { PayBox } from "./money";
import { SupportStats } from "./SupportStats";

interface Row {
  id: string;
  code: string;
  subject: string;
  subject_id: string;
  subject_type: "rider" | "driver";
  conversation_id: string | null;
  category: string;
  priority: string;
  status: string;
  team: string;
  assigned_agent_id: string | null;
  first_response_at: string | null;
  sla_due_at: string;
  resolution_note: string | null;
  created_at: string;
  person_name: string | null;
  person_phone_masked: string | null;
  agent_name: string | null;
  last_message: string | null;
  last_message_at: string | null;
  last_from_staff: boolean;
  overdue: boolean;
}

interface Event { id: string; event_type: string; actor_name: string | null; note: string | null; to_name: string | null; to_team: string | null; created_at: string }

interface Detail extends Row {
  by_system: boolean | null;
  follow_up?: boolean;
  trip: { id: string; status: string; pickup_address: string | null; dropoff_address: string | null; requested_at: string | null; fare: string | null; rider_name: string | null; driver_name: string | null; hire_minutes: number | null } | null;
  events: Event[];
  past: { id: string; code: string; subject: string; status: string; created_at: string }[];
  suggested_reply: string | null;
}

interface Page { counts: { todo: number; mine: number; waiting: number; overdue: number }; items: Row[] }
interface Canned { id: string; team: string; title: string; body: string; shortcut: string; is_active: boolean }
interface Colleague { id: string; full_name: string; roles: string[]; on_duty: boolean }

type View = "todo" | "mine" | "waiting" | "done";
const VIEWS: { key: View; label: string }[] = [
  { key: "todo", label: "Cần trả lời" },
  { key: "mine", label: "Của tôi" },
  { key: "waiting", label: "Chờ khách" },
  { key: "done", label: "Đã đóng" },
];
const WHO = { rider: "Khách", driver: "Tài xế" } as const;
const CATEGORY: Record<string, string> = { payment: "Tiền, cước phí", fraud: "Gian lận", safety: "An toàn", app_issue: "Lỗi app", driver_conduct: "Thái độ tài xế", rider_conduct: "Thái độ khách", other: "Khác" };
const isClosed = (t: { status: string }) => t.status === "resolved" || t.status === "closed";

function stateOf(t: Row): { text: string; kind: "ok" | "warn" | "bad" | "muted" } {
  if (isClosed(t)) return { text: "Đã đóng", kind: "muted" };
  if (t.overdue) return { text: `Quá hạn ${ago(t.sla_due_at)}`, kind: "bad" };
  if (t.status === "waiting_customer") return { text: "Chờ khách", kind: "ok" };
  if (!t.first_response_at) return { text: `Trả lời trong ${Math.max(1, Math.round((utc(t.sla_due_at).getTime() - Date.now()) / 60_000))} phút`, kind: "warn" };
  return { text: "Khách vừa nhắn", kind: "warn" };
}

function eventText(e: Event): string {
  const by = e.actor_name ?? "Hệ thống";
  switch (e.event_type) {
    case "created": return "Phiếu được mở";
    case "assigned": return e.actor_name && e.actor_name === e.to_name ? `${by} nhận phiếu` : `Giao cho ${e.to_name ?? "nhân viên"}`;
    case "first_response": return `${by} trả lời lần đầu`;
    case "transferred": return `${by} chuyển cho ${e.to_name ?? TEAM_LABEL[e.to_team ?? ""] ?? "bộ phận khác"}`;
    case "escalated": return "Quá hạn trả lời, hệ thống báo lên";
    case "resolved": return `${by} đóng phiếu`;
    case "reopened": return `${e.actor_name ?? "Người gửi nhắn tiếp"}${e.actor_name ? " mở lại phiếu" : ", phiếu mở lại"}`;
    case "released": return "Trả phiếu về hàng chung vì người nhận đã nghỉ ca";
    default: return `${by} ghi chú`;
  }
}

export function SupportPage() {
  const { can } = useAuth();
  const ask = useAsk();
  const seeAll = can("support:conversation:read_all");
  const [team, setTeam] = useState(seeAll && !can("*") ? "cs" : "");
  const [params, setParams] = useSearchParams();
  const openId = params.get("phieu");
  const [view, setView] = useState<View>("todo");
  const [text, setText] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState<Page | null>(null);
  const [ticket, setTicket] = useState<Detail | null>(null);
  const [talk, setTalk] = useState<ChatMessage[] | null>(null);
  const [canned, setCanned] = useState<Canned[]>([]);
  const [draft, setDraft] = useState("");
  const [asNote, setAsNote] = useState(false);
  const [busy, setBusy] = useState(false);
  const [paying, setPaying] = useState(false);
  const [error, setError] = useState("");
  const [offline, setOffline] = useState(false);
  const attempt = useRef<{ body: string; id: string } | null>(null);
  const [box, setBox] = useState<"new" | "transfer" | "canned" | null>(null);
  const [stats, setStats] = useState(false);
  const wanted = useRef<string | null>(openId);
  wanted.current = openId;

  const open = useCallback((id: string | null) => setParams(id ? { phieu: id } : {}, { replace: true }), [setParams]);

  const loadQueue = useCallback(async () => {
    try {
      const p = new URLSearchParams({ view });
      if (team) p.set("team", team);
      if (q) p.set("q", q);
      setPage(await api.get<Page>(`/ops/support/queue?${p}`));
      setOffline(false);
    } catch (e) {
      setOffline(true);
    }
  }, [view, team, q]);

  const loadTicket = useCallback(async (id: string) => {
    try {
      const t = await api.get<Detail>(`/ops/support/tickets/${id}`);
      const m = t.conversation_id ? await api.get<ChatMessage[]>(`/ops/chat/conversations/${t.conversation_id}/messages`) : [];
      if (wanted.current !== id) return;
      setTicket(t);
      setTalk(m);
    } catch (e) {
      if (wanted.current === id) setError(message(e, "Không mở được phiếu"));
    }
  }, []);

  const loadCanned = useCallback(() => {
    api.get<Canned[]>("/ops/support/canned-responses").then(setCanned).catch(() => setCanned([]));
  }, []);

  useEffect(() => {
    void loadQueue();
    const t = setInterval(() => void loadQueue(), 10_000);
    return () => clearInterval(t);
  }, [loadQueue]);
  useEffect(() => {
    setTicket(null);
    setTalk(null);
    setDraft("");
    setError("");
    attempt.current = null;
    setAsNote(false);
    if (!openId) return;
    void loadTicket(openId);
    const t = setInterval(() => void loadTicket(openId), 5_000);
    return () => clearInterval(t);
  }, [openId, loadTicket]);
  useEffect(() => {
    const t = setTimeout(() => setQ(text.trim()), 300);
    return () => clearTimeout(t);
  }, [text]);
  useEffect(loadCanned, [loadCanned]);

  async function act(path: string, body?: unknown): Promise<boolean> {
    if (!ticket) return false;
    setBusy(true);
    try {
      await api.post(`/ops/support/tickets/${ticket.id}/${path}`, body);
      setError("");
      await Promise.all([loadTicket(ticket.id), loadQueue()]);
      return true;
    } catch (e) {
      setError(message(e));
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function send() {
    const body = draft.trim();
    if (!body || busy) return;
    if (attempt.current?.body !== body) attempt.current = { body, id: crypto.randomUUID?.() ?? `${Date.now()}-${Math.random()}` };
    const ok = asNote ? body.length >= 3 && (await act("note", { note: body })) : await act("reply", { body, client_msg_id: attempt.current.id });
    if (!ok) return;
    attempt.current = null;
    setDraft("");
  }

  async function resolve() {
    const note = await ask({ title: "Đóng phiếu", body: "Ghi ngắn gọn đã xử lý thế nào. Khách không thấy ghi chú này. Khách nhắn tiếp thì phiếu tự mở lại.", confirm: "Đóng phiếu", field: { label: "Đã xử lý thế nào", min: 3, quick: ["Đã trả lời xong", "Đã hoàn tiền", "Khách không phản hồi", "Đã gọi điện giải quyết"] } });
    if (note) await act("resolve", { note });
  }

  async function reopen() {
    const reason = await ask({ title: "Mở lại phiếu", confirm: "Mở lại", field: { label: "Vì sao mở lại", min: 3 } });
    if (reason) await act("reopen", { reason });
  }

  const counts = page?.counts;
  if (stats) {
    return <SupportStats onBack={() => setStats(false)} />;
  }
  return (
    <>
      <Head note={counts ? `${counts.todo} phiếu cần trả lời${counts.overdue ? `, ${counts.overdue} quá hạn` : ""}` : ""}>
        <Duty seeAll={seeAll} />
        {can("analytics:report:read") ? <Button onClick={() => setStats(true)}>Số liệu</Button> : null}
        {seeAll ? <Button onClick={() => setBox("canned")}>Mẫu trả lời</Button> : null}
        <Button kind="primary" onClick={() => setBox("new")}><Icon name="plus" />Mở phiếu cho người gọi tới</Button>
      </Head>
      <ErrorText>{error || (offline ? "Mất kết nối với máy chủ, đang thử lại." : "")}</ErrorText>
      <Card>
        <div className="tools">
          {q ? null : (
            <div className="tabs" role="group" aria-label="Lọc phiếu">
              {VIEWS.map((v) => (
                <button key={v.key} type="button" aria-pressed={view === v.key} onClick={() => setView(v.key)}>
                  {v.label}{counts && v.key !== "done" ? <b>{counts[v.key]}</b> : null}
                </button>
              ))}
            </div>
          )}
          <div className="spacer" />
          <input type="search" aria-label="Tìm phiếu" placeholder="Tên, số điện thoại, mã phiếu" value={text} onChange={(e) => setText(e.target.value)} />
            {seeAll ? (
              <select aria-label="Bộ phận" value={team} onChange={(e) => setTeam(e.target.value)}>
                <option value="">Mọi bộ phận</option>
                <option value="cs">Tổng đài</option>
                <option value="driver_ops">Nhân sự</option>
                <option value="finance">Boss: tiền</option>
                <option value="risk">Boss: gian lận</option>
              </select>
            ) : null}
        </div>
        <div className={openId ? "inbox has-open" : "inbox"}>
        <section className="inbox-list" aria-label="Hàng đợi">
          <div className="inbox-rows">
            {!page ? <p className="quiet">Đang tải…</p> : !page.items.length ? <p className="quiet">{q ? "Không có phiếu nào khớp." : view === "todo" ? "Đã trả lời hết. Phiếu mới sẽ tự hiện ở đây." : "Không có phiếu nào ở mục này."}</p> : page.items.map((t) => {
              const s = stateOf(t);
              return (
                <button key={t.id} type="button" className="ticket" aria-current={openId === t.id} onClick={() => open(t.id)}>
                  <span className="ticket-top">
                    <b>{t.person_name ?? "Đã xoá tài khoản"}</b>
                    <span className="small muted">{ago(t.last_message_at ?? t.created_at)}</span>
                  </span>
                  <span className="ticket-sub">{t.subject}</span>
                  {t.last_message ? <span className="ticket-last">{t.last_from_staff ? "GoAn: " : ""}{t.last_message}</span> : null}
                  <span className="ticket-foot">
                    {t.priority === "urgent" ? <Badge kind="bad">Khẩn</Badge> : null}
                    <Badge kind={s.kind}>{s.text}</Badge>
                    <span className="small muted">{WHO[t.subject_type]}{t.agent_name ? `, ${t.agent_name} nhận` : `, chờ ${TEAM_LABEL[t.team]}`}</span>
                  </span>
                </button>
              );
            })}
          </div>
        </section>

        {!openId ? (
          <section className="inbox-empty"><Empty>{!page ? "Đang tải…" : page.items.length ? "Chọn một phiếu ở bên trái để xem và trả lời." : `${seeAll ? "Khách và tài xế" : "Tài xế"} nhắn từ mục Hỗ trợ trong app thì phiếu hiện ở cột bên trái. Có người gọi điện tới thì mở phiếu cho họ để không quên.`}</Empty></section>
        ) : !ticket ? (
          <section className="inbox-empty"><Empty>Đang mở phiếu…</Empty></section>
        ) : (
          <>
            <section className="inbox-talk" aria-label="Hội thoại">
              <header>
                <button type="button" className="link back" onClick={() => open(null)}>Về hàng đợi</button>
                <div>
                  <h2>{ticket.subject}</h2>
                  <span className="small muted">{ticket.code}, {CATEGORY[ticket.category] ?? ticket.category}, {ticket.agent_name ? `${ticket.agent_name} đang xử lý` : `chờ ${TEAM_LABEL[ticket.team]} nhận`}</span>
                </div>
                <div className="actions">
                  {isClosed(ticket) ? <Button disabled={busy} onClick={() => void reopen()}>Mở lại</Button> : (
                    <>
                      {!ticket.assigned_agent_id ? <Button disabled={busy} onClick={() => void act("claim")}>Nhận phiếu</Button> : null}
                      <Button disabled={busy} onClick={() => setBox("transfer")}>Chuyển</Button>
                      <Button disabled={busy} onClick={() => void resolve()}>Đóng phiếu</Button>
                    </>
                  )}
                </div>
              </header>
              <Messages items={talk} />
              {isClosed(ticket) ? (
                <p className="closed-note">Đã đóng{ticket.resolution_note ? `: ${ticket.resolution_note}` : "."}</p>
              ) : (
                <div className={asNote ? "composer note" : "composer"}>
                  <div className="composer-top">
                    <div className="segmented" role="group" aria-label="Loại nội dung">
                      <button type="button" aria-pressed={!asNote} onClick={() => setAsNote(false)}>Trả lời {WHO[ticket.subject_type].toLowerCase()}</button>
                      <button type="button" aria-pressed={asNote} onClick={() => setAsNote(true)}>Ghi chú nội bộ</button>
                    </div>
                    {!asNote && ticket.suggested_reply && !draft ? <button type="button" className="link" onClick={() => setDraft(ticket.suggested_reply ?? "")}>Dùng câu gợi ý</button> : null}
                    {!asNote && canned.length ? (
                      <select aria-label="Chèn mẫu trả lời" value="" onChange={(e) => setDraft(canned.find((c) => c.id === e.target.value)?.body ?? draft)}>
                        <option value="">Chèn mẫu</option>
                        {canned.map((c) => <option key={c.id} value={c.id}>{c.title}</option>)}
                      </select>
                    ) : null}
                  </div>
                  <textarea
                    rows={3}
                    aria-label={asNote ? "Ghi chú nội bộ" : "Nội dung trả lời"}
                    placeholder={asNote ? "Chỉ người trong GoAn thấy ghi chú này" : "Viết câu trả lời. Ctrl hoặc ⌘ + Enter để gửi"}
                    value={draft}
                    onChange={(e) => setDraft(e.target.value)}
                    onKeyDown={(e: KeyboardEvent) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) void send(); }}
                  />
                  <Button kind="primary" disabled={busy || draft.trim().length < (asNote ? 3 : 1)} onClick={() => void send()}>{asNote ? "Lưu ghi chú" : "Gửi trả lời"}</Button>
                </div>
              )}
            </section>
            <aside className="inbox-info" aria-label="Thông tin phiếu">
              <section>
                <h3>{WHO[ticket.subject_type]}</h3>
                <p><b>{ticket.person_name ?? "Đã xoá tài khoản"}</b></p>
                <PhoneButton key={ticket.id} userId={ticket.subject_id} masked={ticket.person_phone_masked} reason={`Gọi lại cho người gửi phiếu ${ticket.code}`} />
              </section>
              {ticket.team === "finance" && !isClosed(ticket) ? (
                <p className={(ticket.by_system || ticket.follow_up) && !ticket.events.some((e) => e.event_type === "resolved") ? "hint" : "error"}>
                  {ticket.events.some((e) => e.event_type === "resolved")
                    ? "Phiếu này từng được đóng. Xem lại đã chuyển tiền chưa trước khi chuyển."
                    : ticket.follow_up
                      ? "Hệ thống mở phiếu này, ví không bị trừ. Hỏi cả khách và tài xế xem tiền đã trả và đã trả lại chưa rồi mới đóng."
                    : ticket.by_system
                      ? "Hệ thống mở phiếu này và đã trừ tiền trên sổ. Làm theo đúng nội dung phiếu."
                      : ticket.by_system === false
                        ? "Người gửi tự viết phiếu này, ví chưa bị trừ. Không chuyển tiền theo nội dung phiếu."
                        : "Phiếu mở trước khi có dấu của hệ thống. Đối chiếu ví trước khi chuyển tiền."}
                </p>
              ) : null}
              {ticket.team === "finance" && ticket.by_system !== false && can("finance:payout:create") && !ticket.events.some((e) => e.event_type === "resolved") ? <Button kind="primary" onClick={() => setPaying(true)}>Ghi đã chuyển tiền</Button> : null}
              {ticket.subject === ERASE_SUBJECT ? <EraseBox userId={ticket.subject_id} /> : null}
              {ticket.trip ? (
                <section>
                  <h3>Chuyến liên quan</h3>
                  <p>{TRIP_STATUS[ticket.trip.status] ?? ticket.trip.status}, {when(ticket.trip.requested_at)}</p>
                  <p className="small">{ticket.trip.pickup_address ?? "—"}<br />{ticket.trip.hire_minutes ? `thuê ${ticket.trip.hire_minutes / 60} giờ, kết thúc ở` : "đến"} {ticket.trip.dropoff_address ?? "—"}</p>
                  <p className="small muted">Khách {ticket.trip.rider_name ?? "—"}, tài xế {ticket.trip.driver_name ?? "chưa có"}, cước {vnd(ticket.trip.fare)}</p>
                  {can("trip:trip:read_all") ? <Link to={`/trips?q=${ticket.trip.id}`}>Mở chuyến</Link> : null}
                </section>
              ) : null}
              <section>
                <h3>Đã xử lý</h3>
                <ol className="timeline">
                  {ticket.events.filter((e, i, all) => !(e.event_type === "assigned" && all.some((x, j) => j > i && x.event_type === "transferred" && Math.abs(utc(x.created_at).getTime() - utc(e.created_at).getTime()) < 2000))).map((e) => (
                    <li key={e.id} className={e.event_type === "note" ? "is-note" : ""}>
                      {eventText(e)}{e.note ? <q>{e.note}</q> : null}
                      <span className="small muted">{when(e.created_at)}</span>
                    </li>
                  ))}
                </ol>
              </section>
              {ticket.past.length ? (
                <section>
                  <h3>Phiếu khác của người này</h3>
                  <ul className="plain">
                    {ticket.past.map((p) => (
                      <li key={p.id}><button type="button" className="link" onClick={() => open(p.id)}>{p.subject}</button> <span className="small muted">{isClosed(p) ? "đã đóng" : "đang mở"}, {when(p.created_at)}</span></li>
                    ))}
                  </ul>
                </section>
              ) : null}
            </aside>
          </>
        )}
        </div>
      </Card>
      {paying && ticket ? (
        <PayBox title={`Đã chuyển tiền cho ${ticket.person_name ?? "tài xế"}?`} amount="0" edit={!ticket.by_system} save="Đã chuyển" onClose={() => setPaying(false)}
          onSend={async (p, key) => {
            const out = await api.post<{ voucher_no: string; ticket_closed: boolean }>(`/ops/finance/payouts/${ticket.id}/paid`, { fund_id: p.fund_id, paid_on: p.paid_on, ...(ticket.by_system ? {} : { amount: p.amount }) }, key);
            setPaying(false);
            toast(`Đã ghi phiếu chi ${out.voucher_no}${out.ticket_closed ? ", trả lời tài xế và đóng phiếu" : ". Phiếu hỗ trợ này bạn tự đóng"}`);
            await Promise.all([loadTicket(ticket.id), loadQueue()]);
          }}>
          <p>{ticket.subject}. {ticket.by_system ? "Số tiền lấy đúng theo phiếu." : "Phiếu cũ không ghi sẵn số tiền, gõ đúng số vừa chuyển."} Chỉ bấm khi tiền đã đi.</p>
        </PayBox>
      ) : null}
      {box === "new" ? <NewTicket onClose={() => setBox(null)} onDone={(id) => { setBox(null); open(id); void loadQueue(); }} /> : null}
      {box === "transfer" && ticket ? <Transfer ticket={ticket} onClose={() => setBox(null)} onSend={async (body) => { if (await act("transfer", body)) setBox(null); }} /> : null}
      {box === "canned" ? <CannedBox rows={canned} onClose={() => setBox(null)} onSaved={loadCanned} /> : null}
    </>
  );
}

function Duty({ seeAll }: { seeAll: boolean }) {
  const [on, setOn] = useState<boolean | null>(null);
  const [error, setError] = useState("");
  const team = seeAll ? "cs" : "driver_ops";
  useEffect(() => {
    api.get<{ status: string } | null>("/ops/support/presence").then((p) => setOn(p?.status === "available")).catch(() => setOn(false));
  }, []);
  const tell = useCallback((next: boolean) => api.post("/ops/support/presence", { status: next ? "available" : "offline", team }), [team]);
  useEffect(() => {
    if (!on) return;
    void tell(true).catch((err) => { setOn(false); setError(message(err)); });
    const t = setInterval(() => void tell(true).catch(() => undefined), 120_000);
    return () => clearInterval(t);
  }, [on, tell]);
  if (on === null) return null;
  return (
    <label className="inline switch">
      <input type="checkbox" role="switch" checked={on} onChange={(e) => {
        const next = e.target.checked;
        setOn(next);
        setError("");
        if (!next) tell(false).catch((err) => { setOn(!next); setError(message(err)); });
      }} />
      <span>{on ? "Đang trực, phiếu tự chia về bạn" : "Chưa trực, bật để nhận phiếu"}{error ? <span className="small bad-text">. {error}</span> : null}</span>
    </label>
  );
}

function NewTicket({ onClose, onDone }: { onClose: () => void; onDone: (id: string) => void }) {
  const [f, setF] = useState({ phone: "", role: "rider", category: "other", subject: "", note: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF((p) => ({ ...p, [k]: e.target.value }));
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      onDone((await api.post<Detail>("/ops/support/tickets", f)).id);
    } catch (err) {
      setError(message(err));
      setBusy(false);
    }
  }
  return (
    <Modal title="Mở phiếu cho người gọi tới" onClose={onClose}>
      <form onSubmit={submit}>
        <div className="form-2">
          <label>Số điện thoại<input autoFocus inputMode="tel" value={f.phone} onChange={set("phone")} required minLength={9} /></label>
          <label>Người gọi là<select value={f.role} onChange={set("role")}><option value="rider">Khách</option><option value="driver">Tài xế</option></select></label>
        </div>
        <label>Việc gì<input value={f.subject} onChange={set("subject")} required minLength={3} maxLength={200} placeholder="Ví dụ: Quên điện thoại trên xe" /></label>
        <label>Loại<select value={f.category} onChange={set("category")}>{Object.entries(CATEGORY).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        <label>Người gọi nói gì<textarea rows={4} value={f.note} onChange={set("note")} required minLength={3} /></label>
        <p className="hint">Phiếu được giao cho bạn. Người gọi thấy phiếu này trong mục Hỗ trợ của app, trừ phần ghi chú.</p>
        <ErrorText>{error}</ErrorText>
        <footer><Button onClick={onClose}>Quay lại</Button><Button type="submit" kind="primary" disabled={busy}>Mở phiếu</Button></footer>
      </form>
    </Modal>
  );
}

function Transfer({ ticket, onClose, onSend }: { ticket: Detail; onClose: () => void; onSend: (body: unknown) => Promise<void> }) {
  const { me } = useAuth();
  const [people, setPeople] = useState<Colleague[]>([]);
  const [to, setTo] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.get<Colleague[]>("/ops/support/colleagues").then(setPeople).catch(() => setPeople([])); }, []);
  const teams = [["cs", "Tổng đài"], ["driver_ops", "Nhân sự"], ["finance", "Boss: tiền"], ["risk", "Boss: gian lận"]].filter(([k]) => k !== ticket.team);
  return (
    <Modal title="Chuyển phiếu" onClose={onClose}>
      <form onSubmit={(e) => {
        e.preventDefault();
        const [kind, id] = to.split(":");
        setBusy(true);
        void onSend({ reason: reason.trim(), ...(kind === "team" ? { to_team: id } : { to_agent_id: id }) }).finally(() => setBusy(false));
      }}>
        <label>Chuyển cho
          <select value={to} onChange={(e) => setTo(e.target.value)} required>
            <option value="">Chọn bộ phận hoặc người</option>
            <optgroup label="Bộ phận, ai rảnh thì nhận">{teams.map(([k, v]) => <option key={k} value={`team:${k}`}>{v}</option>)}</optgroup>
            <optgroup label="Đích danh">{people.filter((p) => p.id !== ticket.assigned_agent_id).map((p) => <option key={p.id} value={`agent:${p.id}`}>{`${p.full_name}${p.id === me?.id ? " (bạn)" : ""}, ${p.roles.map((r) => ROLE_LABEL[r] ?? r).join(", ")}${p.on_duty ? ", đang trực" : ""}`}</option>)}</optgroup>
          </select>
        </label>
        <label>Người nhận cần làm gì<textarea rows={3} value={reason} onChange={(e) => setReason(e.target.value)} required minLength={3} placeholder="Ví dụ: cần tài xế giải trình chuyến tối qua" /></label>
        <footer><Button onClick={onClose}>Quay lại</Button><Button type="submit" kind="primary" disabled={busy || !to || reason.trim().length < 3}>Chuyển phiếu</Button></footer>
      </form>
    </Modal>
  );
}

const BLANK = { title: "", body: "", shortcut: "" };

function CannedBox({ rows, onClose, onSaved }: { rows: Canned[]; onClose: () => void; onSaved: () => void }) {
  const [f, setF] = useState(BLANK);
  const [error, setError] = useState("");
  async function save(body: Partial<Canned>) {
    try {
      await api.put("/ops/support/canned-responses", { team: "cs", ...body });
      setF(BLANK);
      setError("");
      onSaved();
    } catch (e) {
      setError(message(e));
    }
  }
  return (
    <Modal wide plain={!f.title && !f.body && !f.shortcut} title="Mẫu trả lời" onClose={onClose}>
      {rows.length ? (
        <ul className="plain canned">
          {rows.map((c) => (
            <li key={c.id}>
              <div><b>{c.title}</b><p>{c.body}</p></div>
              <div className="actions">
                <Button onClick={() => setF({ title: c.title, body: c.body, shortcut: c.shortcut })}>Sửa</Button>
                <Button onClick={() => void save({ team: c.team, title: c.title, body: c.body, shortcut: c.shortcut, is_active: false })}>Bỏ</Button>
              </div>
            </li>
          ))}
        </ul>
      ) : <p className="muted">Chưa có mẫu nào. Thêm những câu hay phải viết đi viết lại.</p>}
      <form onSubmit={(e) => { e.preventDefault(); void save({ ...f, shortcut: f.shortcut || crypto.randomUUID().slice(0, 8), is_active: true }); }}>
        <label>Tên mẫu<input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} required maxLength={120} placeholder="Ví dụ: Hẹn trả đồ thất lạc" /></label>
        <label>Nội dung<textarea rows={4} value={f.body} onChange={(e) => setF({ ...f, body: e.target.value })} required /></label>
        <ErrorText>{error}</ErrorText>
        <footer>{f.shortcut ? <Button onClick={() => setF(BLANK)}>Thôi sửa</Button> : null}<Button type="submit" kind="primary">{f.shortcut ? "Lưu mẫu" : "Thêm mẫu"}</Button></footer>
      </form>
    </Modal>
  );
}
