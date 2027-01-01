import { useState } from "react";
import { Badge, Button, Card, Empty, ErrorText } from "@goan/ui";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Modal, useAsk } from "@/components/Ask";
import { Head } from "@/components/Head";
import { Icon } from "@/components/Icon";
import { utc, when } from "@/lib";
import { FormEnd, Pick, orNull, useData, useOnceKey, useSend } from "../company";
import { lighter } from "./draw";
import { photoUrl, sendPhoto } from "./posts";
import { BASE } from "./shared";

type Group = "all" | "never" | "sleeping" | "frequent" | "inspection" | "debut";
type Target = "search" | "promotions" | "errand" | "referral" | "membership" | "hourly" | "party";
type State = "draft" | "pending" | "approved" | "rejected" | "done" | "stopped";

export interface Campaign {
  id: string;
  name: string;
  audience: Group;
  auto: boolean;
  title: string;
  body: string;
  promo_code: string | null;
  send_at: string | null;
  state: State;
  review_note: string | null;
  approved_at: string | null;
  updated_at: string;
  photo: string | null;
  screen: Target | null;
  inbox_only: boolean;
  inbox: number;
  push: number;
  email: number;
  missed: number;
  opened: number;
  riders: number;
}
interface Count { total: number; agreed: number; push: number; email: number }
interface Template { key: string; name: string; audience: Group; auto: boolean; title: string; body: string }

const GROUP: Record<Group, string> = { all: "Tất cả khách", never: "Chưa đi chuyến nào", sleeping: "Lâu chưa đi lại", frequent: "Khách đi nhiều", inspection: "Xe sắp hạn đăng kiểm", debut: "Vừa xong chuyến đầu" };
const AUTO: Group[] = ["never", "sleeping", "debut"];
const STATE: Record<State, [string, "ok" | "warn" | "bad" | "muted"]> = { draft: ["Nháp", "muted"], pending: ["Chờ Boss duyệt", "warn"], approved: ["Đang gửi", "ok"], rejected: ["Trả lại", "bad"], done: ["Đã xong", "muted"], stopped: ["Đã dừng", "muted"] };

const meaning = (g: Group, auto: boolean) =>
  ({
    all: "Mọi khách đang dùng GoAn.",
    never: auto ? "Tạo tài khoản từ 3 tới 14 ngày trước mà chưa đi chuyến nào." : "Có tài khoản mà chưa đi chuyến nào.",
    sleeping: auto ? "Chuyến gần nhất cách đây 30 tới 60 ngày." : "Chuyến gần nhất đã hơn 30 ngày.",
    frequent: "Đã đi từ 5 chuyến và có đi trong 30 ngày qua.",
    inspection: "Hạn đăng kiểm khách tự nhập rơi vào 30 ngày tới.",
    debut: "Mới đi đúng 1 chuyến, xong từ 2 giờ tới 3 ngày trước.",
  })[g];

const TARGET: Record<Target, string> = { search: "Đặt tài xế", promotions: "Ưu đãi", errand: "Đưa xe đi việc", referral: "Giới thiệu bạn bè", membership: "Gói hội viên", hourly: "Thuê theo giờ", party: "Gói tiệc" };
const ACTION: Record<Target, string> = { search: "Đặt tài xế", promotions: "Xem ưu đãi", errand: "Đưa xe đi việc", referral: "Giới thiệu bạn bè", membership: "Xem gói hội viên", hourly: "Thuê theo giờ", party: "Xem gói tiệc" };
const usual = (g: Group, code: string): Target => (code ? "promotions" : g === "debut" ? "referral" : g === "inspection" ? "errand" : "search");
const PHOTO_BYTES = 300 * 1024;
const countPath = (g: Group, auto: boolean) => `${BASE}/campaigns/audience?audience=${g}&auto=${auto}`;
const words = (body: string, code: string) => (!code ? body : body.includes("{ma}") ? body.replace(/\{ma\}/g, code) : `${body} Mã ${code}.`);
const localInput = (iso: string) => new Date(utc(iso).getTime() + 7 * 3_600_000).toISOString().slice(0, 16);

function Reach({ n, auto, inboxOnly }: { n: Count; auto: boolean; inboxOnly: boolean }) {
  return (
    <div className="mk-c-reach">
      <dl className="mk-c-count">
        <div><dt>Hộp thông báo</dt><dd>{n.total.toLocaleString("vi-VN")}</dd></div>
        <div><dt>Thông báo</dt><dd>{inboxOnly ? 0 : n.push.toLocaleString("vi-VN")}</dd></div>
        <div><dt>Email</dt><dd>{inboxOnly ? 0 : n.email.toLocaleString("vi-VN")}</dd></div>
      </dl>
      <p className="hint">{inboxOnly ? "Không gửi thông báo hay email cho ai." : "Thông báo và email chỉ tới người đã tự bật Nhận ưu đãi. Ai vừa nhận tin khác thì đợi đủ ngày mới nhận tiếp."}{auto ? " Ai vào nhóm sau cũng nhận." : ""}</p>
    </div>
  );
}

type Draft = Pick<Campaign, "title" | "body" | "audience" | "photo" | "inbox_only"> & { code: string; screen: Target | "" | null };

function Preview({ c }: { c: Draft }) {
  const title = c.title || "Tiêu đề";
  const text = words(c.body || "Nội dung tin", c.code);
  const target = c.screen || usual(c.audience, c.code);
  return (
    <div className="mk-c-preview">
      <p className="hint">Trong hộp thông báo của app</p>
      <div className="mk-c-phone">
        <div className="mk-c-item">
          {c.photo ? <img src={photoUrl(c.photo)} alt="" /> : null}
          <div><b>{title}</b><span>{text}</span></div>
          <i aria-hidden />
        </div>
      </div>
      <p className="hint">Khi khách mở tin</p>
      <div className="mk-c-phone mk-c-open">
        {c.photo ? <img src={photoUrl(c.photo)} alt="Ảnh của tin" /> : null}
        <b>{title}</b>
        <span>{text}</span>
        {c.code ? <code>{c.code}</code> : null}
        <em>{target === "promotions" && c.code ? "Dùng mã này" : ACTION[target]}</em>
      </div>
      {c.inbox_only ? null : (
        <>
          <p className="hint">Thông báo trên màn hình khoá</p>
          <div className="mk-c-push"><b>{title}</b><span>{text}</span></div>
          <p className="hint">Email có cùng nội dung, tiêu đề mở đầu bằng [QC], kèm link ngừng nhận.</p>
        </>
      )}
    </div>
  );
}

const SENT = [["inbox", "Vào hộp"], ["opened", "Đã mở"], ["push", "Thông báo"], ["email", "Email"], ["riders", "Có đi chuyến"]] as const;

function Rules() {
  const { data } = useData<string[]>(`${BASE}/campaigns/rules`);
  return data?.length ? <details className="skipped"><summary>{data[0]}</summary><ul>{data.slice(1).map((r) => <li key={r}>{r}</li>)}</ul></details> : null;
}

export async function approveCampaign(ask: ReturnType<typeof useAsk>, c: Campaign) {
  const n = await api.get<Count>(countPath(c.audience, c.auto));
  const later = c.send_at && utc(c.send_at).getTime() > Date.now() ? when(c.send_at) : "";
  const ok = await ask({
    title: `Duyệt và gửi "${c.name}"?`,
    confirm: "Duyệt và gửi",
    body: (
      <>
        <p>Gửi cho: {GROUP[c.audience]}. {meaning(c.audience, c.auto)}</p>
        <Preview c={{ ...c, code: c.promo_code ?? "" }} />
        <Reach n={n} auto={c.auto} inboxOnly={c.inbox_only} />
        <p>{c.auto ? "Đây là tin tự động: duyệt xong nó chạy mãi, ai mới vào nhóm cũng nhận, tới khi bạn bấm Dừng." : later ? `Bắt đầu gửi lúc ${later}.` : "Duyệt xong là bắt đầu gửi. Ngoài giờ gửi thì đợi tới giờ."}</p>
      </>
    ),
  });
  if (ok === null) return null;
  await api.post(`${BASE}/campaigns/${c.id}/approve`, { seen: c.updated_at });
  return c.auto ? "Đã duyệt, tin tự động bắt đầu chạy" : later ? `Đã duyệt, bắt đầu gửi lúc ${later}` : "Đã duyệt, tin bắt đầu gửi";
}

export function CampaignsTab() {
  const { can } = useAuth();
  const approver = can("company:marketing:send");
  const ask = useAsk();
  const { data, error, reload } = useData<Campaign[]>(`${BASE}/campaigns`);
  const { busy, error: failed, send } = useSend(reload);
  const [at, setAt] = useState("");
  const [form, setForm] = useState<Campaign | "new" | null>(null);

  function act(c: Campaign, run: () => Promise<unknown>) {
    setAt(c.id);
    return send(async () => {
      try {
        await run();
      } catch (e) {
        await reload();
        throw e;
      }
    });
  }

  const waiting = data?.filter((c) => c.state === "pending").length;
  const step = (c: Campaign, path: string, body?: unknown) => api.post(`${BASE}/campaigns/${c.id}/${path}`, body);

  const approve = (c: Campaign) => act(c, () => approveCampaign(ask, c));

  async function reject(c: Campaign) {
    const reason = await ask({ title: `Trả lại "${c.name}"?`, confirm: "Trả lại", field: { label: "Lý do, để người soạn sửa", min: 5 } });
    if (reason) await act(c, () => step(c, "reject", { reason }));
  }

  async function stop(c: Campaign) {
    const draft = c.state === "draft" || c.state === "rejected";
    const done = c.state === "done";
    const ok = await ask({ title: draft ? `Bỏ bản nháp "${c.name}"?` : done ? `Gỡ "${c.name}" khỏi hộp thông báo?` : `Dừng "${c.name}"?`, body: draft ? "Bỏ rồi không mở lại được." : done ? "Tin ẩn ngay ở mọi máy và không hiện lại được. Thông báo, email đã gửi thì không rút về được." : "Ai chưa nhận thì không nhận nữa, ai đã nhận thì tin ẩn khỏi hộp thông báo. Muốn gửi tiếp phải soạn tin mới.", confirm: draft ? "Bỏ bản nháp" : done ? "Gỡ khỏi hộp" : "Dừng gửi", danger: true });
    if (ok !== null) await act(c, () => step(c, "stop"));
  }

  return (
    <>
      <Head note={data ? `${data.length} tin${waiting ? `, ${waiting} tin chờ Boss duyệt` : ""}` : undefined}>
        <Button kind="primary" onClick={() => setForm("new")}><Icon name="plus" />Soạn tin</Button>
      </Head>
      <ErrorText>{error}</ErrorText>
      <Card title="Tin gửi khách">
        {!data ? (error ? null : <Empty>Đang tải…</Empty>) : !data.length ? <Empty>Chưa có tin nào. Có sẵn mẫu để bắt đầu, soạn xong thì trình, Boss duyệt tin mới được gửi.<Button onClick={() => setForm("new")}>Soạn tin đầu tiên</Button></Empty> : (
          <div className="table-wrap stack"><table>
            <thead><tr><th>Tin</th>{SENT.map(([k, label]) => <th key={k} className="num">{label}</th>)}<th>Trạng thái</th><th /></tr></thead>
            <tbody>
              {data.map((c) => {
                const draft = c.state === "draft" || c.state === "rejected";
                const later = c.state === "approved" && c.send_at && utc(c.send_at).getTime() > Date.now();
                return (
                  <tr key={c.id}>
                    <td className="mk-c-cell">
                      <b>{c.name}</b>
                      <div className="small muted">{[GROUP[c.audience], c.auto ? "tự động" : "gửi một lần", c.inbox_only ? "chỉ vào hộp" : null, c.send_at ? `hẹn ${when(c.send_at)}` : null, c.promo_code ? `mã ${c.promo_code}` : null].filter(Boolean).join(", ")}</div>
                      <div className="small mk-c-text">{c.title}<br />{words(c.body, c.promo_code ?? "")}</div>
                      {c.review_note && c.state !== "pending" ? <div className="mk-c-note">{c.state === "rejected" ? `Boss trả lại: ${c.review_note}` : c.review_note}</div> : null}
                      {c.missed ? <div className="small muted">{c.missed.toLocaleString("vi-VN")} người không gửi thông báo, email tới được</div> : null}
                      {at === c.id ? <ErrorText>{failed}</ErrorText> : null}
                    </td>
                    {SENT.map(([k, label]) => <td key={k} className="num" data-l={label}>{c.approved_at ? c[k].toLocaleString("vi-VN") : null}</td>)}
                    <td data-l="Trạng thái"><Badge kind={STATE[c.state][1]}>{later ? "Chờ tới giờ gửi" : STATE[c.state][0]}</Badge></td>
                    <td><div className="actions">
                      {draft ? <Button kind="primary" disabled={busy} onClick={() => void act(c, () => step(c, "submit"))}>Trình Boss duyệt</Button> : null}
                      {c.state === "pending" && approver ? <Button kind="primary" disabled={busy} onClick={() => void approve(c)}>Duyệt và gửi</Button> : null}
                      {c.state === "pending" && approver ? <Button disabled={busy} onClick={() => void reject(c)}>Trả lại</Button> : null}
                      {draft || c.state === "pending" ? <Button disabled={busy} onClick={() => setForm(c)}>Sửa</Button> : null}
                      {draft ? <Button disabled={busy} onClick={() => void stop(c)}>Bỏ</Button> : null}
                      {c.state === "approved" || c.state === "pending" ? <Button kind="danger" disabled={busy} onClick={() => void stop(c)}>Dừng</Button> : null}
                      {c.state === "done" && c.inbox ? <Button disabled={busy} onClick={() => void stop(c)}>Gỡ khỏi hộp</Button> : null}
                    </div></td>
                  </tr>
                );
              })}
            </tbody>
          </table></div>
        )}
        <Rules />
        {data?.some((c) => c.approved_at) ? <p className="foot">Có đi chuyến là người nhận có chuyến trong 7 ngày sau khi nhận tin, không chứng minh họ đi là nhờ tin. Đã mở tính mỗi người một lần, mở ở hộp hay từ thư đều vậy.</p> : null}
      </Card>
      {form ? <CampaignForm row={form === "new" ? null : form} onClose={() => setForm(null)} onDone={() => { setForm(null); setAt(""); void reload(); }} /> : null}
    </>
  );
}

function CampaignForm({ row, onClose, onDone }: { row: Campaign | null; onClose: () => void; onDone: () => void }) {
  const { busy, error, send } = useSend(onDone);
  const templates = useData<Template[]>(`${BASE}/campaigns/templates`);
  const [template, setTemplate] = useState("");
  const ask = useAsk();
  const [start] = useState({
    name: row?.name ?? "",
    audience: row?.audience ?? ("all" as Group),
    auto: row?.auto ?? false,
    title: row?.title ?? "",
    body: row?.body ?? "",
    promo_code: row?.promo_code ?? "",
    send_at: row?.send_at ? localInput(row.send_at) : "",
    photo: row?.photo ?? null,
    screen: row?.screen ?? ("" as Target | ""),
    inbox_only: row?.inbox_only ?? false,
  });
  const [f, setF] = useState(start);
  const key = useOnceKey(f);
  const count = useData<Count>(countPath(f.audience, f.auto));
  const photo = useSend(() => undefined);

  async function close() {
    if (JSON.stringify(f) === JSON.stringify(start) || (await ask({ title: "Bỏ phần đang soạn?", body: "Những gì bạn vừa gõ chưa được lưu.", confirm: "Bỏ", danger: true })) !== null) onClose();
  }
  async function fromTemplate(next: string) {
    const t = templates.data?.find((x) => x.key === next);
    const typed = f.body.trim() && !templates.data?.some((x) => x.body === f.body);
    if (t && typed && (await ask({ title: "Thay lời đang soạn bằng mẫu này?", body: "Tên, nhóm khách, tiêu đề và nội dung sẽ đổi theo mẫu.", confirm: "Dùng mẫu" })) === null) return;
    setTemplate(next);
    if (t) setF({ ...f, name: t.name, audience: t.audience, auto: t.auto, title: t.title, body: t.body });
  }

  function save() {
    const data = { ...f, promo_code: orNull(f.promo_code), screen: orNull(f.screen), send_at: f.send_at && !f.auto ? `${f.send_at}:00+07:00` : null };
    void send(() => (row ? api.put(`${BASE}/campaigns/${row.id}`, data) : api.post(`${BASE}/campaigns`, data, key)));
  }

  return (
    <Modal plain wide title={row ? "Sửa tin" : "Soạn tin gửi khách"} onClose={() => void close()}>
      <form className="mk-c-modal" onSubmit={(e) => { e.preventDefault(); save(); }}>
        {row?.state === "pending" ? <p className="mk-c-note">Tin đang chờ duyệt. Lưu sửa đổi thì tin về bản nháp, phải trình lại.</p> : null}
        {row?.state === "rejected" && row.review_note ? <p className="mk-c-note">Boss trả lại: {row.review_note}</p> : null}
        {row ? null : <Pick label="Bắt đầu từ mẫu" value={template} options={{ "": "Tin trống", ...Object.fromEntries((templates.data ?? []).map((t) => [t.key, t.auto ? `${t.name} (tự động)` : t.name])) }} onChange={(next) => void fromTemplate(next)} />}
        <ErrorText>{templates.error}</ErrorText>
        <div className="mk-c-compose">
          <div className="mk-c-fields">
            <label>Tên nội bộ, khách không thấy<input required minLength={3} maxLength={120} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></label>
            <Pick label="Gửi cho" value={f.audience} options={GROUP} onChange={(v) => { const g = v as Group; setF({ ...f, audience: g, auto: g === "debut" || (f.auto && AUTO.includes(g)) }); }} />
            <p className="hint">{meaning(f.audience, f.auto)}</p>
            {AUTO.includes(f.audience) ? (
              <label className="inline"><input type="checkbox" checked={f.auto} disabled={f.audience === "debut"} onChange={(e) => setF({ ...f, auto: e.target.checked })} />Tự gửi mỗi khi có khách vào nhóm</label>
            ) : null}
            {f.auto ? null : <label>Hẹn giờ gửi, giờ Việt Nam<input type="datetime-local" value={f.send_at} onChange={(e) => setF({ ...f, send_at: e.target.value })} /><span className="hint">Để trống thì gửi ngay khi Boss duyệt.</span></label>}
            <label>Tiêu đề<input required minLength={3} maxLength={60} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /><span className="hint">{f.title.length}/60 ký tự</span></label>
            <label>Nội dung<textarea required rows={4} minLength={10} maxLength={300} value={f.body} onChange={(e) => setF({ ...f, body: e.target.value })} /><span className="hint">{f.body.length}/300 ký tự. Gõ {"{ma}"} ở chỗ muốn hiện mã voucher; không gõ thì mã nằm ở cuối tin.</span></label>
            <label>Mã voucher đi kèm, nếu có<input maxLength={32} required={f.body.includes("{ma}")} autoComplete="off" spellCheck={false} value={f.promo_code} onChange={(e) => setF({ ...f, promo_code: e.target.value.toUpperCase() })} /></label>
            <Pick label="Nút trong tin mở" value={f.screen} options={{ "": `Tự chọn: ${TARGET[usual(f.audience, f.promo_code.trim())]}`, ...TARGET }} onChange={(v) => setF({ ...f, screen: v as Target | "" })} />
            <div>
              <div className="actions">
                <label className="btn file">{f.photo ? "Đổi ảnh khác" : "Thêm ảnh"}<input type="file" accept="image/jpeg,image/png" disabled={photo.busy} onChange={(e) => { const file = e.target.files?.[0]; e.target.value = ""; if (file) void photo.send(async () => { const name = await sendPhoto(await lighter(file, PHOTO_BYTES, 1200)); setF((old) => ({ ...old, photo: name })); }); }} /></label>
                {f.photo ? <Button disabled={photo.busy} onClick={() => setF({ ...f, photo: null })}>Bỏ ảnh</Button> : null}
              </div>
              <ErrorText>{photo.error}</ErrorText>
            </div>
            <label className="inline"><input type="checkbox" checked={f.inbox_only} onChange={(e) => setF({ ...f, inbox_only: e.target.checked })} />Chỉ vào hộp thông báo, không gửi thông báo và email</label>
          </div>
          <div>
            <Preview c={{ ...f, code: f.promo_code.trim() }} />
            <div aria-live="polite">
              {count.data ? <Reach n={count.data} auto={f.auto} inboxOnly={f.inbox_only} /> : count.error ? <ErrorText>{count.error}</ErrorText> : <p className="hint">Đang đếm khách…</p>}
            </div>
          </div>
        </div>
        <Rules />
        <FormEnd busy={busy || photo.busy} error={error} onClose={() => void close()} save="Lưu nháp" />
      </form>
    </Modal>
  );
}
