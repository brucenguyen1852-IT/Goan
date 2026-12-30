import { useState } from "react";
import { Badge, Button, Card, Empty, ErrorText } from "@goan/ui";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Modal, useAsk } from "@/components/Ask";
import { Head } from "@/components/Head";
import { Icon } from "@/components/Icon";
import { utc, when } from "@/lib";
import { FormEnd, Pick, orNull, useData, useOnceKey, useSend } from "../company";
import { BASE } from "./shared";

type Group = "all" | "never" | "sleeping" | "frequent" | "inspection" | "debut";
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

const opensAt = (g: Group, code: string) => (code ? "mục Ưu đãi" : g === "debut" ? "mục Giới thiệu bạn bè" : g === "inspection" ? "mục Đưa xe đi việc" : "trang chủ app");
const countPath = (g: Group, auto: boolean) => `${BASE}/campaigns/audience?audience=${g}&auto=${auto}`;
const words = (body: string, code: string) => (!code ? body : body.includes("{ma}") ? body.replace(/\{ma\}/g, code) : `${body} Mã ${code}.`);
const localInput = (iso: string) => new Date(utc(iso).getTime() + 7 * 3_600_000).toISOString().slice(0, 16);

function Reach({ n, auto }: { n: Count; auto: boolean }) {
  return (
    <div className="mk-c-reach">
      <p><b>{n.total.toLocaleString("vi-VN")} khách trong nhóm, {n.agreed.toLocaleString("vi-VN")} người đã đồng ý nhận.</b></p>
      {n.agreed ? (
        <p>{n.push} người qua thông báo, {n.email} người chỉ tới được bằng email. Ai vừa nhận tin khác thì đợi đủ ngày mới nhận tiếp.</p>
      ) : (
        <p>Khách chỉ được tính khi tự bật Nhận ưu đãi trong app. {auto ? "Hiện chưa ai nhận, tin tự động sẽ gửi khi có người bật và vào nhóm." : "Gửi lúc này sẽ không tới ai."}</p>
      )}
    </div>
  );
}

function Preview({ title, body, code, group }: { title: string; body: string; code: string; group: Group }) {
  return (
    <div className="mk-c-preview">
      <p className="hint">Thông báo trên điện thoại</p>
      <div className="mk-c-push">
        <b>{title || "Tiêu đề"}</b>
        <span>{words(body || "Nội dung tin", code)}</span>
      </div>
      <p className="hint">Bấm vào thông báo thì mở {opensAt(group, code)}.</p>
      <p>Tiêu đề email: <b>[QC] {title || "Tiêu đề"}</b></p>
      <p className="hint">Email có cùng nội dung, thêm link xem thêm, thông tin công ty và link ngừng nhận.</p>
    </div>
  );
}

const SENT = [["push", "Thông báo"], ["email", "Email"], ["missed", "Không tới"], ["opened", "Đã mở"], ["riders", "Có đi chuyến"]] as const;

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
        <Preview title={c.title} body={c.body} code={c.promo_code ?? ""} group={c.audience} />
        <Reach n={n} auto={c.auto} />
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
    const ok = await ask({ title: draft ? `Bỏ bản nháp "${c.name}"?` : `Dừng "${c.name}"?`, body: draft ? "Bỏ rồi không mở lại được." : "Ai chưa nhận thì không nhận nữa. Dừng rồi không chạy lại được, muốn gửi tiếp phải soạn tin mới.", confirm: draft ? "Bỏ bản nháp" : "Dừng gửi", danger: true });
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
                    <td>
                      <b>{c.name}</b>
                      <div className="small muted">{[GROUP[c.audience], c.auto ? "tự động" : "gửi một lần", c.send_at ? `hẹn ${when(c.send_at)}` : null, c.promo_code ? `mã ${c.promo_code}` : null].filter(Boolean).join(", ")}</div>
                      <div className="small mk-c-text">{c.title}<br />{words(c.body, c.promo_code ?? "")}</div>
                      {c.review_note && c.state !== "pending" ? <div className="mk-c-note">{c.state === "rejected" ? `Boss trả lại: ${c.review_note}` : c.review_note}</div> : null}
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
                    </div></td>
                  </tr>
                );
              })}
            </tbody>
          </table></div>
        )}
        <Rules />
        {data?.some((c) => c.approved_at) ? <p className="foot">Có đi chuyến là người nhận có chuyến trong 7 ngày sau khi nhận tin, không chứng minh họ đi là nhờ tin.</p> : null}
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
  });
  const [f, setF] = useState(start);
  const key = useOnceKey(f);
  const count = useData<Count>(countPath(f.audience, f.auto));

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
    const data = { ...f, promo_code: orNull(f.promo_code), send_at: f.send_at && !f.auto ? `${f.send_at}:00+07:00` : null };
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
          </div>
          <div>
            <Preview title={f.title} body={f.body} code={f.promo_code.trim()} group={f.audience} />
            <div aria-live="polite">
              {count.data ? <Reach n={count.data} auto={f.auto} /> : count.error ? <ErrorText>{count.error}</ErrorText> : <p className="hint">Đang đếm khách…</p>}
            </div>
          </div>
        </div>
        <Rules />
        <FormEnd busy={busy} error={error} onClose={() => void close()} save="Lưu nháp" />
      </form>
    </Modal>
  );
}
