import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { useSearchParams } from "react-router-dom";
import { Badge, Button, Card, Empty, ErrorText } from "@goan/ui";
import { api, request } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Modal, useAsk } from "@/components/Ask";
import { Head } from "@/components/Head";
import { VideoCall } from "@/components/VideoCall";
import { ago, message, utc, when } from "@/lib";

type Status = "submitted" | "needs_changes" | "video_verified" | "appointment" | "activated" | "rejected";

interface Row {
  id: string;
  status: Status;
  full_name: string;
  phone_masked: string | null;
  area: string;
  license_class: string;
  docs_source: string;
  appointment_at: string | null;
  missing: number;
  created_at: string;
  updated_at: string;
}

interface Registration {
  id: string;
  status: Status;
  phone: string | null;
  full_name: string;
  email: string;
  national_id: string;
  date_of_birth: string | null;
  address: string | null;
  gender: string | null;
  national_id_issued_on: string | null;
  license_class: string;
  license_number: string;
  license_years: number;
  license_issued_on: string | null;
  scanned: string[];
  warnings: string[];
  area: string;
  docs: Record<string, string>;
  docs_source: string;
  staff_note: string | null;
  video_requested_at: string | null;
  video_verified_at: string | null;
  appointment_at: string | null;
  office_portrait_url: string | null;
  office_portrait_confirmed_at: string | null;
  vneid_verified_at: string | null;
  license_expires_on: string | null;
  missing_steps: string[];
  checklist: Record<string, boolean>;
  checklist_items: Record<string, string>;
  checklist_required: string[];
  activated_at: string | null;
  code_expires_at: string | null;
  done_by: Record<string, string>;
  created_at: string;
}

const TABS: { key: Status; label: string; empty: string }[] = [
  { key: "submitted", label: "Hồ sơ mới", empty: "Không có hồ sơ nào chờ xem. Hồ sơ mới sẽ tự hiện ở đây." },
  { key: "video_verified", label: "Đã gọi, chờ hẹn", empty: "Không có ai đã gọi video mà chưa hẹn lịch." },
  { key: "appointment", label: "Đã hẹn", empty: "Chưa có lịch hẹn nào." },
  { key: "needs_changes", label: "Chờ bổ sung", empty: "Không có tài xế nào đang bổ sung giấy tờ." },
  { key: "activated", label: "Đã kích hoạt", empty: "Chưa có tài xế nào được kích hoạt." },
  { key: "rejected", label: "Từ chối", empty: "Chưa từ chối hồ sơ nào." },
];
const STATE: Record<Status, { text: string; kind: "ok" | "warn" | "bad" | "muted" }> = {
  submitted: { text: "Chờ hẹn lịch", kind: "warn" },
  needs_changes: { text: "Chờ tài xế bổ sung", kind: "muted" },
  video_verified: { text: "Đã gọi video, chờ hẹn", kind: "warn" },
  appointment: { text: "Đã hẹn văn phòng", kind: "warn" },
  activated: { text: "Đã kích hoạt", kind: "ok" },
  rejected: { text: "Đã từ chối", kind: "bad" },
};
const STEPS = ["Xem hồ sơ, hẹn lịch", "Kiểm tra tại văn phòng", "Tài xế nhập mã"];
const DOCS: [string, string, string][] = [
  ["selfie", "Chân dung", "Chân dung"],
  ["id_front", "CCCD mặt trước", "Căn cước trên VNeID"],
  ["id_back", "CCCD mặt sau", "CCCD mặt sau"],
  ["license", "Giấy phép lái xe", "GPLX trên VNeID"],
];
const CLASSES = ["B1", "B2", "B", "C1", "C", "D", "E", "FB2", "FC"];
const FIX = ["Ảnh CCCD mặt trước bị loá, chụp lại giúp", "Ảnh CCCD mặt sau bị loá, chụp lại giúp", "Ảnh GPLX không đọc được, chụp lại giúp", "Ảnh chân dung chưa rõ mặt", "Thông tin gõ vào không khớp giấy tờ"];
const REFUSE = ["GPLX đã hết hạn", "Chưa đủ số năm cầm lái", "Giấy tờ không đúng của người đăng ký", "Khu vực chưa hoạt động"];
const day = (s: string) => (/^\d{4}-\d{2}-\d{2}$/.test(s) ? s.split("-").reverse().join("/") : s);

function stepOf(r: Registration): number {
  if (r.status === "activated") return 3;
  if (r.status === "appointment") return r.code_expires_at && !r.missing_steps.length ? 2 : 1;
  return 0;
}

export function RegistrationsPage() {
  const { can } = useAuth();
  const canAct = can("driver:profile:approve");
  const ask = useAsk();
  const [params, setParams] = useSearchParams();
  const openId = params.get("ho-so");
  const [tab, setTab] = useState<Status>("submitted");
  const [text, setText] = useState("");
  const [q, setQ] = useState("");
  const [list, setList] = useState<{ counts: Record<Status, number>; items: Row[] } | null>(null);
  const [item, setItem] = useState<Registration | null>(null);
  const [code, setCode] = useState<{ name: string; code: string; hours: number } | null>(null);
  const [calling, setCalling] = useState<{ id: string; name: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const shownAt = useRef(0);
  const wanted = useRef(openId);
  wanted.current = openId;

  const open = useCallback((id: string | null) => setParams(id ? { "ho-so": id } : {}, { replace: true }), [setParams]);
  const load = useCallback(async () => {
    try {
      const p = new URLSearchParams(q ? { q } : { status: tab });
      setList(await api.get(`/ops/driver-applications?${p}`));
    } catch (e) {
      setError(message(e, "Không tải được hồ sơ"));
    }
  }, [tab, q]);
  const loadItem = useCallback(async (id: string) => {
    try {
      const r = await api.get<Registration>(`/ops/driver-applications/${id}`);
      if (wanted.current !== id) return;
      const stale = Date.now() - shownAt.current > 10 * 60_000;
      setItem((old) => (!stale && old && JSON.stringify({ ...old, docs: 0, office_portrait_url: !!old.office_portrait_url }) === JSON.stringify({ ...r, docs: 0, office_portrait_url: !!r.office_portrait_url }) ? old : ((shownAt.current = Date.now()), r)));
    } catch (e) {
      if (wanted.current === id) setError(message(e, "Không mở được hồ sơ"));
    }
  }, []);

  useEffect(() => {
    void load();
    const t = setInterval(() => void load(), 20_000);
    return () => clearInterval(t);
  }, [load]);
  useEffect(() => {
    setItem(null);
    setError("");
    if (!openId) return;
    void loadItem(openId);
    const t = setInterval(() => void loadItem(openId), 10_000);
    return () => clearInterval(t);
  }, [openId, loadItem]);
  useEffect(() => {
    const t = setTimeout(() => setQ(text.trim()), 300);
    return () => clearTimeout(t);
  }, [text]);

  async function run<T>(send: () => Promise<T>): Promise<T | null> {
    if (!item) return null;
    setBusy(true);
    setError("");
    try {
      const r = await send();
      await Promise.all([loadItem(item.id), load()]);
      return r;
    } catch (e) {
      setError(message(e));
      return null;
    } finally {
      setBusy(false);
    }
  }
  const post = <T,>(path: string, body?: unknown) => run(() => api.post<T>(`/ops/driver-applications/${item!.id}/${path}`, body ?? {}));

  async function requestChanges(title: string) {
    const reason = await ask({ title, body: "Tài xế nhận thông báo kèm nội dung này và mở lại được màn hình nộp giấy tờ.", confirm: "Gửi cho tài xế", field: { label: "Cần sửa gì", min: 5, quick: FIX } });
    if (reason) await post("request-changes", { reason });
  }
  async function reject() {
    const reason = await ask({ title: `Từ chối hồ sơ của ${item?.full_name}?`, body: "Tài xế nhận thông báo kèm lý do. Sau này vẫn mở lại được hồ sơ.", confirm: "Từ chối hồ sơ", danger: true, field: { label: "Lý do", min: 5, quick: REFUSE } });
    if (reason) await post("reject", { reason });
  }
  async function issue() {
    if (!item) return;
    const yes = await ask({ title: `Cấp mã cho ${item.full_name}?`, body: "Chỉ cấp khi tài xế đang ngồi trước mặt bạn. Mã cũ, nếu có, hết dùng được.", confirm: "Cấp mã" });
    if (yes === null) return;
    const r = await post<{ code: string; expires_in_hours: number }>("issue-code");
    if (r) setCode({ name: item.full_name, code: r.code, hours: r.expires_in_hours });
  }

  const read = (field: string) => (item?.scanned.includes(field) ? <> <span className="small muted">đọc từ ảnh</span></> : null);

  return (
    <>
      <Head note={list ? `${list.counts.submitted} hồ sơ mới chờ xem, ${list.counts.appointment} tài xế đã hẹn lên văn phòng` : ""} />
      <ErrorText>{error}</ErrorText>
      <Card>
      <div className="tools">
        {q ? null : (
          <div className="tabs" role="group" aria-label="Các bước duyệt">
            {TABS.map((t) => (
              <button key={t.key} type="button" aria-pressed={tab === t.key} onClick={() => { setTab(t.key); setList(null); }}>
                {t.label}{list ? <b>{list.counts[t.key]}</b> : null}
              </button>
            ))}
          </div>
        )}
        <div className="spacer" />
        <input type="search" aria-label="Tìm hồ sơ" placeholder="Tên hoặc số điện thoại" value={text} onChange={(e) => setText(e.target.value)} />
      </div>
      <div className={openId ? "review has-open" : "review"}>
        {calling ? <VideoCall appId={calling.id} name={calling.name} onClose={() => { setCalling(null); void loadItem(calling.id); }} /> : (
          <section className="inbox-list" aria-label="Danh sách hồ sơ">
            <div className="inbox-rows">
              {!list ? <p className="quiet">Đang tải…</p> : !list.items.length ? <p className="quiet">{q ? "Không có hồ sơ nào khớp." : TABS.find((t) => t.key === tab)?.empty}</p> : list.items.map((r) => {
                const late = r.status === "appointment" && r.appointment_at && utc(r.appointment_at).getTime() < Date.now();
                return (
                  <button key={r.id} type="button" className="ticket" aria-current={openId === r.id} onClick={() => open(r.id)}>
                    <span className="ticket-top"><b>{r.full_name}</b><span className="small muted">{ago(r.updated_at)}</span></span>
                    <span className="ticket-last">{r.phone_masked}, {r.area}, hạng {r.license_class}</span>
                    <span className="ticket-foot">
                      {q ? <Badge kind={STATE[r.status].kind}>{STATE[r.status].text}</Badge> : null}
                      {r.status === "appointment" ? <Badge kind={late ? "bad" : "muted"}>{late ? "Quá giờ hẹn" : "Hẹn"} {when(r.appointment_at)}</Badge> : null}
                      {r.status === "appointment" && r.missing > 0 && r.missing < 6 ? <span className="small muted">còn {r.missing} việc</span> : null}
                      {r.docs_source === "vneid" ? <span className="small muted">Ảnh từ VNeID</span> : null}
                    </span>
                  </button>
                );
              })}
            </div>
          </section>
        )}

        {!openId ? <section className="inbox-empty"><Empty>{list?.items.length ? "Chọn một hồ sơ ở bên trái." : "Tài xế gửi hồ sơ từ app thì tên hiện ở cột bên trái. Mở hồ sơ để xem giấy tờ, hẹn lịch và cấp mã kích hoạt."}</Empty></section> : !item ? <section className="inbox-empty"><Empty>Đang mở hồ sơ…</Empty></section> : (
          <section className="case" aria-label={`Hồ sơ của ${item.full_name}`}>
            <header className="case-head">
              <button type="button" className="link back" onClick={() => open(null)}>Về danh sách</button>
              <div>
                <h2>{item.full_name}</h2>
                <span className="small muted">Gửi hồ sơ {when(item.created_at)}</span>
              </div>
              <Badge kind={STATE[item.status].kind}>{STATE[item.status].text}</Badge>
              {canAct && item.status !== "activated" && item.status !== "rejected" ? (
                <div className="actions">
                  <Button disabled={busy} onClick={() => void requestChanges("Yêu cầu bổ sung")}>Yêu cầu bổ sung</Button>
                  <Button kind="danger" disabled={busy} onClick={() => void reject()}>Từ chối</Button>
                </div>
              ) : null}
            </header>
            {item.status !== "rejected" && item.status !== "needs_changes" ? (
              <ol className="steps">
                {STEPS.map((s, i) => <li key={s} className={i < stepOf(item) ? "done" : i === stepOf(item) ? "now" : ""} aria-current={i === stepOf(item) ? "step" : undefined}>{s}</li>)}
              </ol>
            ) : null}
            {item.staff_note ? <p className="case-note"><b>{item.status === "needs_changes" ? "Đã yêu cầu tài xế:" : item.status === "rejected" ? "Lý do từ chối:" : "Ghi chú:"}</b> {item.staff_note}</p> : null}

            {item.warnings.length && item.status !== "activated" && item.status !== "rejected" ? (
              <div className="case-note warn" role="note"><b>Xem kỹ khi gặp tài xế</b><ul className="look">{item.warnings.map((w) => <li key={w}>{w}</li>)}</ul></div>
            ) : null}
            {canAct && (item.status === "submitted" || item.status === "video_verified" || item.status === "appointment") ? (
              <>
                <AppointmentStep key={item.appointment_at ?? "new"} item={item} busy={busy} post={post} />
                <VideoStep item={item} busy={busy} calling={!!calling} post={post} ask={ask} onCall={() => setCalling({ id: item.id, name: item.full_name })} />
              </>
            ) : null}
            {canAct && (item.status === "video_verified" || item.status === "appointment") ? <OfficeStep item={item} busy={busy} error={error} run={run} post={post} onIssue={() => void issue()} /> : null}
            {canAct && item.status === "rejected" ? (
              <div className="task"><p>Từ chối nhầm, hoặc tài xế đã khắc phục? Mở lại để tài xế nộp lại giấy tờ.</p><Button disabled={busy} onClick={() => void requestChanges("Mở lại hồ sơ")}>Mở lại hồ sơ</Button></div>
            ) : null}
            {item.status === "activated" ? <p className="case-note">Tài khoản hoạt động từ {when(item.activated_at)}{item.done_by.code ? `, mã do ${item.done_by.code} cấp` : ""}.</p> : null}

            <Documents item={item} />
            <h3 className="facts-title">Thông tin tài xế gửi</h3>
            {item.scanned.length ? <p className="hint">Dòng có chữ "đọc từ ảnh" là app trên máy tài xế tự đọc, dòng còn lại do tài xế gõ. Dòng nào cũng phải so với ảnh và bản gốc.</p> : null}
            <dl className="facts">
              <dt>Điện thoại</dt><dd>{item.phone && !item.phone.includes("*") ? <a className="mono" href={`tel:${item.phone}`}>{item.phone}</a> : item.phone ?? "—"}</dd>
              <dt>Email</dt><dd>{item.email || "—"}</dd>
              <dt>Số CCCD</dt><dd><span className="mono">{item.national_id}</span>{item.national_id_issued_on ? `, cấp ngày ${day(item.national_id_issued_on)}` : ""}{read("national_id")}</dd>
              <dt>Họ tên</dt><dd>{item.full_name}{read("full_name")}</dd>
              <dt>Ngày sinh</dt><dd>{item.date_of_birth ? day(item.date_of_birth) : "—"}{item.gender ? `, ${item.gender}` : ""}{read("date_of_birth")}</dd>
              <dt>Nơi thường trú</dt><dd>{item.address ?? "—"}{read("address")}</dd>
              <dt>Bằng lái</dt><dd>Hạng {item.license_class}{read("license_class")}, số <span className="mono">{item.license_number}</span>{read("license_number")}</dd>
              <dt>Kinh nghiệm</dt><dd>Khoảng {item.license_years} năm cầm lái</dd>
              <dt>Hạn bằng lái</dt><dd>{item.license_expires_on ? day(item.license_expires_on) : item.vneid_verified_at ? "Không thời hạn" : "—"}{item.license_issued_on ? `, cấp ngày ${day(item.license_issued_on)}` : ""}{read("license_expires_on")}</dd>
              <dt>Khu vực chạy</dt><dd>{item.area}</dd>
              {item.video_verified_at ? <><dt>Xem giấy tờ</dt><dd>{when(item.video_verified_at)}{item.done_by.video ? `, ${item.done_by.video}` : ""}</dd></> : null}
            </dl>
          </section>
        )}
      </div>
      </Card>
      {code ? (
        <Modal title={`Mã kích hoạt của ${code.name}`} onClose={() => setCode(null)}>
          <p className="big-code">{code.code.slice(0, 4)} {code.code.slice(4)}</p>
          <p>Đọc hoặc đưa mã này cho tài xế đang có mặt để nhập vào app. Mã chỉ hiện một lần, dùng được một lần trong {code.hours} giờ.</p>
          <footer><Button kind="primary" onClick={() => setCode(null)}>Đã đưa mã</Button></footer>
        </Modal>
      ) : null}
    </>
  );
}

type Post = <T>(path: string, body?: unknown) => Promise<T | null>;

function VideoStep({ item, busy, calling, post, ask, onCall }: { item: Registration; busy: boolean; calling: boolean; post: Post; ask: ReturnType<typeof useAsk>; onCall: () => void }) {
  async function pass() {
    const note = await ask({ title: "Giấy tờ và người khớp nhau?", body: "Hồ sơ được ghi là đã gọi video, còn chờ hẹn lịch. Tài xế nhận thông báo.", confirm: "Đã khớp", field: { label: "Ghi chú, không bắt buộc", placeholder: "Ví dụ: GPLX còn hạn tới 2031" } });
    if (note !== null) await post("video-verified", { note: note || null });
  }
  if (item.status !== "submitted") {
    return (
      <div className="task slim">
        <p>Cần nhìn mặt hoặc giấy tờ trước giờ hẹn?</p>
        <Button disabled={busy || calling} onClick={onCall}>Gọi video</Button>
      </div>
    );
  }
  return (
    <div className="task">
      <h3>Chưa chắc thì gọi video trước</h3>
      <p className="hint">Không bắt buộc. App của tài xế đổ chuông, nghe máy là thấy nhau ngay tại đây. Nhờ tài xế cầm CCCD và GPLX bản gốc lên camera để bạn so mặt với ảnh.</p>
      <div className="actions">
        <Button disabled={busy || calling} onClick={onCall}>{item.video_requested_at ? "Gọi lại video" : "Gọi video"}</Button>
        {item.video_requested_at ? <Button disabled={busy} onClick={() => void pass()}>Đã gọi, người và giấy tờ khớp</Button> : null}
      </div>
    </div>
  );
}

function localValue(d: Date): string {
  return new Date(d.getTime() + 7 * 3600_000).toISOString().slice(0, 16);
}
function tomorrow(hour: number): string {
  return `${localValue(new Date(Date.now() + 86400_000)).slice(0, 10)}T${String(hour).padStart(2, "0")}:00`;
}

function AppointmentStep({ item, busy, post }: { item: Registration; busy: boolean; post: Post }) {
  const [at, setAt] = useState("");
  const [edit, setEdit] = useState(item.status !== "appointment");
  const late = item.appointment_at && utc(item.appointment_at).getTime() < Date.now();
  if (!edit) {
    return (
      <div className="task slim">
        <p>Hẹn lúc <b>{when(item.appointment_at)}</b>{late ? <> <Badge kind="bad">Đã qua giờ hẹn</Badge></> : null}</p>
        <Button disabled={busy} onClick={() => setEdit(true)}>Đổi lịch</Button>
      </div>
    );
  }
  return (
    <div className="task">
      <h3>Hẹn lên văn phòng</h3>
      {item.status === "submitted" ? <p className="hint">Xem ảnh giấy tờ bên dưới trước khi hẹn: ảnh rõ, đủ bốn góc, chữ trùng với thông tin tài xế gửi. Chưa ổn thì bấm Yêu cầu bổ sung.</p> : null}
      <div className="form-row">
        <label>Ngày giờ hẹn<input type="datetime-local" value={at} min={localValue(new Date())} onChange={(e) => setAt(e.target.value)} /></label>
        <div className="chips">
          <button type="button" onClick={() => setAt(tomorrow(9))}>9 giờ sáng mai</button>
          <button type="button" onClick={() => setAt(tomorrow(14))}>2 giờ chiều mai</button>
        </div>
        <Button kind="primary" disabled={busy || !at} onClick={() => void post("appointment", { at: new Date(`${at}:00+07:00`).toISOString(), note: item.staff_note })}>Lưu lịch, báo tài xế</Button>
      </div>
      <p className="hint">Tài xế nhận thông báo và thấy giờ hẹn trong app. Dặn mang CCCD và GPLX bản gốc.</p>
    </div>
  );
}

function Job({ title, done, by, children }: { title: string; done: boolean; by?: string; children: ReactNode }) {
  return (
    <details className="job" open={!done}>
      <summary><span className={done ? "tick on" : "tick"} aria-hidden="true" />{title}<span className="small muted">{done ? `Xong${by ? `, ${by}` : ""}` : "Chưa xong"}</span></summary>
      <div className="job-body">{children}</div>
    </details>
  );
}

function OfficeStep({ item, busy, error, run, post, onIssue }: { item: Registration; busy: boolean; error: string; run: <T>(send: () => Promise<T>) => Promise<T | null>; post: Post; onIssue: () => void }) {
  const portrait = !!item.office_portrait_confirmed_at;
  const paper = item.checklist_required.every((k) => item.checklist[k]);
  const url = item.office_portrait_url;
  function upload(file: File) {
    const form = new FormData();
    form.append("file", file);
    void run(() => request(`/ops/driver-applications/${item.id}/portrait`, { method: "POST", body: form }));
  }
  return (
    <div className="task">
      <h3>Khi tài xế có mặt tại văn phòng</h3>
      <Job key={`p${portrait}`} title="Chụp chân dung" done={portrait} by={item.done_by.portrait}>
        <p className="hint">Tài xế tự chụp trong app, hoặc bạn chụp bằng máy văn phòng. Ảnh này dùng để so khuôn mặt mỗi ca.</p>
        {url ? (
          <div className="pair">
            <figure><img src={url} alt="Chân dung chụp tại văn phòng" /><figcaption>Vừa chụp</figcaption></figure>
            {item.docs.selfie ? <figure><img src={item.docs.selfie} alt="Chân dung trong hồ sơ" /><figcaption>Trong hồ sơ</figcaption></figure> : null}
          </div>
        ) : null}
        <div className="actions">
          {url && !portrait ? <Button kind="primary" disabled={busy} onClick={() => void post("portrait/review", { match: true })}>Đúng người trước mặt</Button> : null}
          {url ? <Button disabled={busy} onClick={() => void post("portrait/review", { match: false })}>Bỏ ảnh, chụp lại</Button> : null}
          <label className="btn file">{url ? "Chụp ảnh khác" : "Chụp hoặc chọn ảnh"}<input type="file" accept="image/*" capture="user" disabled={busy} onChange={(e) => { const f = e.target.files?.[0]; if (f) upload(f); e.target.value = ""; }} /></label>
        </div>
      </Job>
      <Job key={`v${item.vneid_verified_at}`} title="Đối chiếu VNeID" done={!!item.vneid_verified_at} by={item.done_by.vneid}>
        <VneidForm busy={busy} error={error} onSubmit={(body) => void post("vneid", body)} />
      </Job>
      <Job key={`c${paper}`} title="Giấy tờ gốc, hợp đồng, lái thử" done={paper} by={item.done_by.checklist}>
        <div className="checks">
          {Object.entries(item.checklist_items).map(([k, label]) => (
            <label key={k} className="inline"><input type="checkbox" checked={!!item.checklist[k]} disabled={busy} onChange={(e) => void post("checklist", { items: { ...item.checklist, [k]: e.target.checked } })} />{label}</label>
          ))}
        </div>
      </Job>
      <div className="issue">
        {item.code_expires_at && utc(item.code_expires_at).getTime() > Date.now() ? <p>{item.done_by.code ?? "Nhân viên"} đã cấp mã, dùng được tới {when(item.code_expires_at)}. Đang chờ tài xế nhập vào app.</p> : null}
        <Button kind="primary" disabled={busy || item.missing_steps.length > 0} onClick={onIssue}>{item.code_expires_at ? "Cấp mã mới" : "Cấp mã kích hoạt"}</Button>
        {item.missing_steps.length ? <p className="hint">Còn thiếu: {item.missing_steps.map((s) => s.replace(/^Đã /, "").toLowerCase().replace("cccd", "CCCD").replace("gplx", "GPLX").replace("vneid", "VNeID")).join(", ")}.</p> : null}
      </div>
    </div>
  );
}

function VneidForm({ busy, error, onSubmit }: { busy: boolean; error: string; onSubmit: (body: unknown) => void }) {
  const [f, setF] = useState({ qr: false, national_id: "", full_name: "", date_of_birth: "", license_number: "", license_class: "", forever: false, license_expires_on: "" });
  const set = (k: keyof typeof f, v: string | boolean) => setF((p) => ({ ...p, [k]: v }));
  const ready = f.qr && /^\d{12}$/.test(f.national_id.replace(/\s/g, "")) && f.full_name.trim().length > 3 && f.date_of_birth && f.license_number.trim().length > 5 && f.license_class && (f.forever || f.license_expires_on);
  return (
    <form className="vneid" aria-label="Đối chiếu VNeID" onSubmit={(e) => {
      e.preventDefault();
      onSubmit({ qr_valid: true, national_id: f.national_id, full_name: f.full_name, date_of_birth: f.date_of_birth, license_number: f.license_number, license_class: f.license_class, license_expires_on: f.forever ? null : f.license_expires_on });
    }}>
      <ol className="look">
        <li>Tài xế mở VNeID trên máy mình, hiện mã QR định danh.</li>
        <li>Bạn quét mã đó bằng VNeID mức 2 của mình. Mã sống khoảng một phút nên ảnh chụp cũ không qua được.</li>
        <li>Tài xế mở CCCD và GPLX trong Ví giấy tờ. Gõ lại đúng những gì bạn đọc được, máy sẽ so với hồ sơ.</li>
      </ol>
      <label className="inline"><input type="checkbox" checked={f.qr} onChange={(e) => set("qr", e.target.checked)} />Tôi đã quét mã và thấy đúng người này</label>
      <div className="form-3">
        <label>Số CCCD<input inputMode="numeric" autoComplete="off" value={f.national_id} onChange={(e) => set("national_id", e.target.value)} /></label>
        <label>Họ và tên<input autoComplete="off" value={f.full_name} onChange={(e) => set("full_name", e.target.value)} /></label>
        <label>Ngày sinh<input type="date" value={f.date_of_birth} onChange={(e) => set("date_of_birth", e.target.value)} /></label>
        <label>Số GPLX<input autoComplete="off" value={f.license_number} onChange={(e) => set("license_number", e.target.value)} /></label>
        <label>Hạng GPLX<select value={f.license_class} onChange={(e) => set("license_class", e.target.value)}><option value="">Chọn hạng</option>{CLASSES.map((c) => <option key={c}>{c}</option>)}</select></label>
        <label>GPLX có giá trị đến<input type="date" disabled={f.forever} value={f.forever ? "" : f.license_expires_on} onChange={(e) => set("license_expires_on", e.target.value)} /></label>
      </div>
      <label className="inline"><input type="checkbox" checked={f.forever} onChange={(e) => set("forever", e.target.checked)} />GPLX không thời hạn</label>
      <div className="actions"><Button kind="primary" type="submit" disabled={busy || !ready}>So với hồ sơ</Button></div>
      <ErrorText>{error}</ErrorText>
    </form>
  );
}

function Documents({ item }: { item: Registration }) {
  const docs = DOCS.filter(([k]) => item.docs[k]).map(([k, photo, vneid]) => ({ k, url: item.docs[k]!, label: item.docs_source === "vneid" ? vneid : photo }));
  const [at, setAt] = useState<number | null>(null);
  const [turn, setTurn] = useState(0);
  const go = (n: number) => { setAt((n + docs.length) % docs.length); setTurn(0); };
  const now = at === null ? null : docs[at];
  return (
    <section>
      <h3>Giấy tờ {item.docs_source === "vneid" ? <Badge kind="warn">Ảnh màn hình VNeID, chưa phải bằng chứng</Badge> : null}</h3>
      <div className="docs">
        {docs.map((d, i) => <button key={d.k} type="button" className={d.k === "selfie" ? "tall" : ""} onClick={() => go(i)}><img src={d.url} alt="" /><span>{d.label}</span></button>)}
      </div>
      {now ? (
        <Modal title={now.label} onClose={() => setAt(null)} wide>
          <div className="viewer">
            <img src={now.url} alt={now.label} style={{ transform: `rotate(${turn}deg)` }} />
            {item.docs.selfie && now.k !== "selfie" ? <img className="face" src={item.docs.selfie} alt="Chân dung để so mặt" /> : null}
          </div>
          <footer>
            <Button onClick={() => setTurn((t) => t + 90)}>Xoay</Button>
            <a className="btn" href={now.url} target="_blank" rel="noreferrer">Mở cỡ gốc</a>
            <Button onClick={() => go(at! - 1)}>Ảnh trước</Button>
            <Button kind="primary" onClick={() => go(at! + 1)}>Ảnh sau</Button>
          </footer>
        </Modal>
      ) : null}
    </section>
  );
}
