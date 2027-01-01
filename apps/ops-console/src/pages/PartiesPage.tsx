import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Badge, Button, Card, Empty, ErrorText } from "@goan/ui";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Modal, useAsk } from "@/components/Ask";
import { Head } from "@/components/Head";
import { Icon } from "@/components/Icon";
import { toast } from "@/components/toast";
import { utc, vnd, when } from "@/lib";
import type { Seed } from "./InvoicesPage";
import { FormEnd, Money, Pick, day, orNull, today, useData, useOnceKey, useSend } from "./company";
import { PayBox } from "./money";

type State = "waiting" | "upcoming" | "active" | "spent" | "ended" | "expired" | "void";
interface Party {
  id: string; state: State; event_name: string; event_at: string; guests: number | null; cap: string; budget: string; used: string; held: string; left: string; trips: number;
  starts_at: string; ends_at: string; code: string | null; link: string | null; poster: string | null;
  transfer: { transfer_note: string; account_no: string; account_name: string; qr_image_url: string } | null;
  from_app: boolean; buyer: string; company_name: string | null; tax_code: string | null; address: string | null; contact: string | null; phone: string | null; email: string | null; paid_at: string | null; version: string;
}
interface Listing { items: Party[]; total: number; counts: Record<State, number> }
interface Offer { caps: string[]; budget_min: string; budget_max: string; guests_max: number; trips_per_guest: number; valid_days: number; hours_before: number }

const STATE: Record<State, [string, "ok" | "warn" | "bad" | "muted"]> = {
  waiting: ["Chờ tiền", "warn"], upcoming: ["Chưa tới giờ", "ok"], active: ["Đang chạy", "ok"], spent: ["Đã dùng hết", "muted"], ended: ["Đã hết hạn", "muted"], expired: ["Hết hạn, chưa trả tiền", "muted"], void: ["Đã huỷ", "muted"],
};
const GROUPS: Record<string, [string, State[]]> = { "": ["Tất cả", []], waiting: ["Chờ tiền", ["waiting"]], live: ["Đang chạy", ["active", "upcoming", "spent"]], over: ["Đã xong", ["ended", "expired", "void"]] };
const PAGE = 50;
const dayOf = (iso: string) => utc(iso).toLocaleDateString("en-CA", { timeZone: "Asia/Ho_Chi_Minh" });
const timeOf = (iso: string) => utc(iso).toLocaleTimeString("en-GB", { timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit" });
const waitsMoney = (p: Party) => p.state === "waiting";

export function PartiesPage() {
  const { can } = useAuth();
  const write = can("pricing:promo:write");
  const [group, setGroup] = useState("");
  const [text, setText] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(0);
  useEffect(() => { const t = setTimeout(() => { setQ(text.trim()); setPage(0); }, 300); return () => clearTimeout(t); }, [text]);
  const { data, error, reload } = useData<Listing>(`/ops/parties?${new URLSearchParams({ ...(group ? { group } : {}), q, limit: String(PAGE), offset: String(page * PAGE) })}`);
  const [box, setBox] = useState<{ way: "form" | "see" | "paid" | "refund"; at: Party | null } | null>(null);
  const at = box?.at ?? null;
  const count = (states: State[]) => states.reduce((n, s) => n + (data?.counts[s] ?? 0), 0);
  const done = () => { setBox(null); void reload(); };
  const see = (p: Party) => {
    setBox({ way: "see", at: p });
    api.get<Party>(`/ops/parties/${p.id}`).then((now) => setBox((b) => (b?.way === "see" && b.at?.id === p.id ? { way: "see", at: now } : b))).catch(() => undefined);
  };
  const saved = (p: Party) => { void reload(); setBox({ way: "see", at: p }); };
  return (
    <>
      <Head note={data ? `${count(["active", "upcoming"])} gói đang chạy hoặc sắp tới, ${count(["waiting"])} gói chờ tiền${q ? " khớp ô tìm" : ""}` : undefined}>
        {write ? <Button kind="primary" onClick={() => setBox({ way: "form", at: null })}><Icon name="plus" />Tạo gói tiệc</Button> : null}
      </Head>
      <ErrorText>{error}</ErrorText>
      <Card>
        <div className="tools">
          <div className="tabs" role="group" aria-label="Lọc gói tiệc">
            {Object.entries(GROUPS).map(([k, [name]]) => <button key={k} type="button" aria-pressed={group === k} onClick={() => { setGroup(k); setPage(0); }}>{name}</button>)}
          </div>
          <div className="spacer" />
          <input type="search" aria-label="Tìm gói tiệc" placeholder="Tên, mã, số điện thoại" value={text} onChange={(e) => setText(e.target.value)} />
        </div>
        {!data ? (error ? null : <Empty>Đang tải…</Empty>) : !data.items.length ? (q || group) ? <Empty>Không có gói nào khớp.</Empty> : (
          <Empty>Chưa có gói tiệc nào. Công ty trả trước một khoản, khách của họ quét một mã để về nhà.{write ? <Button onClick={() => setBox({ way: "form", at: null })}>Tạo gói đầu tiên</Button> : null}</Empty>
        ) : (
          <div className="table-wrap stack"><table>
            <thead><tr><th>Tiệc</th><th>Người mua</th><th>Trạng thái</th><th className="num">Ngân sách</th><th className="num">Đã dùng</th><th className="num">Còn lại</th><th /></tr></thead>
            <tbody>
              {data.items.map((p) => (
                <tr key={p.id} className={p.state === "void" ? "dim" : ""}>
                  <td><b>{p.event_name}</b><div className="small muted">{timeOf(p.event_at)}, {day(dayOf(p.event_at))}</div></td>
                  <td data-l="Người mua">{p.buyer || "Khách"}<div className="small muted">{[p.from_app ? "Đặt trên app" : p.company_name ? p.contact : null, p.phone].filter(Boolean).join(", ")}</div></td>
                  <td data-l="Trạng thái"><Badge kind={STATE[p.state][1]}>{STATE[p.state][0]}</Badge></td>
                  <td className="num nowrap" data-l="Ngân sách">{vnd(p.budget)}</td>
                  <td className="num nowrap" data-l="Đã dùng">{vnd(p.used)}<div className="small muted">{p.trips} chuyến</div></td>
                  <td className="num nowrap" data-l="Còn lại">{p.paid_at ? <b>{vnd(p.left)}</b> : "Chưa trả"}</td>
                  <td><div className="actions one-line"><Button onClick={() => see(p)}>Chi tiết</Button></div></td>
                </tr>
              ))}
            </tbody>
          </table></div>
        )}
        {data && data.total > PAGE ? <div className="pager"><Button disabled={!page} onClick={() => setPage(page - 1)}>Trang trước</Button><span className="muted">{page * PAGE + 1} tới {page * PAGE + data.items.length}, trong {data.total} gói</span><Button disabled={(page + 1) * PAGE >= data.total} onClick={() => setPage(page + 1)}>Trang sau</Button></div> : null}
      </Card>
      {box?.way === "form" ? <PartyForm old={at} onClose={() => (at ? see(at) : setBox(null))} onDone={saved} /> : null}
      {box?.way === "see" && at ? <SeeBox p={at} write={write} money={can("finance:payout:create")} invoice={can("company:ledger:write")} go={(way) => setBox({ way, at })} onDone={done} onClose={done} /> : null}
      {box?.way === "paid" && at ? (
        <PayBox title={`Đã nhận ${vnd(at.budget)}?`} amount={at.budget} into kinds={["cash", "bank"]} fundLabel="Tiền vào quỹ" save="Ghi phiếu thu" onClose={() => see(at)}
          onSend={async (f, key) => { const p = await api.post<Party>(`/ops/parties/${at.id}/paid`, { amount: f.amount, fund_id: f.fund_id, paid_on: f.paid_on }, key); toast("Đã ghi phiếu thu, mã tiệc đã chạy"); saved(p); }}>
          {at.buyer}, tiệc {at.event_name}. Ghi xong là mã chạy ngay. Chuyển khoản đúng nội dung thì máy tự khớp, đừng ghi tay nữa.
        </PayBox>
      ) : null}
      {box?.way === "refund" && at ? (
        <PayBox title="Hoàn phần chưa dùng" amount={at.left} edit fundLabel="Chi từ quỹ" save="Ghi phiếu chi" onClose={() => see(at)}
          onSend={async (f, key) => { const p = await api.post<Party>(`/ops/parties/${at.id}/refund`, { amount: f.amount, fund_id: f.fund_id, paid_on: f.paid_on }, key); toast("Đã ghi phiếu chi"); saved(p); }}>
          Hoàn được nhiều nhất {vnd(at.left)}. Ngân sách giảm đúng số này, hoàn hết thì mã ngừng.
        </PayBox>
      ) : null}
    </>
  );
}

function SeeBox({ p, write, money, invoice, go, onDone, onClose }: { p: Party; write: boolean; money: boolean; invoice: boolean; go: (way: "form" | "paid" | "refund") => void; onDone: () => void; onClose: () => void }) {
  const ask = useAsk();
  const navigate = useNavigate();
  const status = useData<{ on: boolean }>(invoice ? "/ops/company/invoices/status" : null);
  const { busy, error, send } = useSend(onDone);
  const live = Boolean(p.code) && p.state !== "void";
  const seed: Seed = {
    buyer_name: p.company_name ? p.contact : p.buyer, buyer_company: p.company_name, buyer_tax_code: p.tax_code, buyer_address: p.address, buyer_email: p.email,
    buyer_phone: p.phone?.includes("*") ? null : p.phone, note: `Gói tiệc ${p.code ?? ""}`, line: `Dịch vụ lái xe hộ trả trước, ${p.event_name}`, total: p.budget,
  };
  const copy = (text: string) => void navigator.clipboard?.writeText(text).then(() => toast("Đã chép"));
  async function drop() {
    if ((await ask({ title: `Huỷ gói ${p.event_name}?`, body: "Gói chưa nhận tiền. Huỷ rồi thì tiền chuyển đến sau sẽ không tự khớp.", confirm: "Huỷ gói", danger: true })) !== null) await send(() => api.post(`/ops/parties/${p.id}/void`, {}));
  }
  return (
    <Modal title={p.event_name} onClose={onClose}>
      {waitsMoney(p) && p.transfer ? (
        <>
          <img src={p.transfer.qr_image_url} alt="Mã VietQR" width={260} style={{ display: "block", margin: "0 auto", maxWidth: "100%" }} />
          <dl className="facts"><dt>Số tiền</dt><dd><b>{vnd(p.budget)}</b></dd><dt>Nội dung</dt><dd className="mono">{p.transfer.transfer_note}</dd><dt>Tài khoản</dt><dd>{p.transfer.account_no}, {p.transfer.account_name}</dd></dl>
        </>
      ) : null}
      <dl className="facts">
        <dt>Trạng thái</dt><dd><Badge kind={STATE[p.state][1]}>{STATE[p.state][0]}</Badge></dd>
        {live ? <><dt>Mã</dt><dd className="mono">{p.code}</dd></> : null}
        <dt>Ngày tiệc</dt><dd>{timeOf(p.event_at)}, {day(dayOf(p.event_at))}{p.guests ? `, ${p.guests} khách` : ""}</dd>
        <dt>Mã dùng được</dt><dd>{when(p.starts_at)} tới hết {day(dayOf(p.ends_at))}</dd>
        <dt>Mỗi chuyến tới</dt><dd>{vnd(p.cap)}</dd>
        {p.paid_at ? <><dt>Ngân sách</dt><dd>{vnd(p.budget)}, đã dùng {vnd(p.used)} cho {p.trips} chuyến{Number(p.held) ? `, đang giữ ${vnd(p.held)}` : ""}, còn <b>{vnd(p.left)}</b></dd><dt>Nhận tiền</dt><dd>{when(p.paid_at)}</dd></> : null}
        <dt>Người mua</dt><dd>{[p.buyer || "Khách", p.company_name ? p.contact : null, p.phone, p.email].filter(Boolean).join(", ")}</dd>
        {p.tax_code ? <><dt>Hoá đơn</dt><dd>{p.tax_code}, {p.address}</dd></> : null}
      </dl>
      {waitsMoney(p) && !p.transfer ? <p className="hint">Chưa đặt tài khoản ngân hàng nên không có mã VietQR. Kế toán nhận tiền rồi ghi phiếu thu.</p> : null}
      <ErrorText>{error}</ErrorText>
      <footer>
        {write && waitsMoney(p) ? <Button kind="danger" disabled={busy} onClick={() => void drop()}>Huỷ gói</Button> : null}
        {money && p.paid_at && Number(p.left) > 0 && p.state !== "void" ? <Button onClick={() => go("refund")}>Hoàn tiền</Button> : null}
        {status.data?.on && p.paid_at && p.state !== "void" ? <Button onClick={() => navigate("/invoices", { state: { seed } })}>Soạn hoá đơn</Button> : null}
        {write && p.state !== "void" ? <Button onClick={() => go("form")}>Sửa</Button> : null}
        {live && p.poster ? <Button onClick={() => window.open(p.poster!, "_blank", "noopener")}>Tờ in</Button> : null}
        {live && p.link ? <Button kind="primary" onClick={() => copy(p.link!)}>Chép link cho khách</Button> : null}
        {money && waitsMoney(p) ? <Button kind="primary" onClick={() => go("paid")}>Đã nhận tiền</Button> : null}
      </footer>
    </Modal>
  );
}

function PartyForm({ old, onClose, onDone }: { old: Party | null; onClose: () => void; onDone: (p: Party) => void }) {
  const offer = useData<Offer>("/ops/parties/offer");
  const [f, setF] = useState({
    event_name: old?.event_name ?? "", on: old ? dayOf(old.event_at) : "", at: old ? timeOf(old.event_at) : "18:00", guests: old?.guests ? String(old.guests) : "",
    cap: old ? String(Number(old.cap)) : "200000", budget: old ? String(Number(old.budget)) : "", company_name: old?.company_name ?? "", tax_code: old?.tax_code ?? "", address: old?.address ?? "",
    contact: old?.contact ?? (old?.from_app ? old.buyer : ""), phone: old?.phone?.includes("*") ? "" : old?.phone ?? "", email: old?.email ?? "",
  });
  const set = (patch: Partial<typeof f>) => setF({ ...f, ...patch });
  const wish = offer.data ? Math.min(Number(offer.data.budget_max), Math.max(Number(offer.data.budget_min), Math.ceil((Number(f.guests) * Number(f.cap)) / 200000) * 100000)) : 0;
  const body = {
    event_name: f.event_name.trim(), event_at: `${f.on}T${f.at}:00+07:00`, guests: Number(f.guests) || null, cap: f.cap, budget: f.budget,
    company_name: orNull(f.company_name), tax_code: orNull(f.tax_code), address: orNull(f.address), contact: orNull(f.contact), phone: orNull(f.phone), email: orNull(f.email),
  };
  const key = useOnceKey(body);
  const { busy, error, send } = useSend(() => undefined);
  const caps = Object.fromEntries((offer.data?.caps ?? []).map((c) => [String(Number(c)), vnd(c)]));
  return (
    <Modal wide title={old ? `Sửa ${old.event_name}` : "Tạo gói tiệc"} onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); void send(async () => onDone(old ? await api.put<Party>(`/ops/parties/${old.id}`, { ...body, seen: old.version }) : await api.post<Party>("/ops/parties", body, key))); }}>
        <div className="form-2">
          <label>Tên tiệc<input autoFocus required minLength={2} maxLength={80} value={f.event_name} onChange={(e) => set({ event_name: e.target.value })} /></label>
          <label>Số khách<input type="number" min={1} max={offer.data?.guests_max} value={f.guests} onChange={(e) => set({ guests: e.target.value })} /></label>
          <label>Ngày<input type="date" required min={old ? undefined : today()} value={f.on} onChange={(e) => set({ on: e.target.value })} /></label>
          <label>Giờ bắt đầu<input type="time" required value={f.at} onChange={(e) => set({ at: e.target.value })} /></label>
          <Pick label="Trả tối đa mỗi chuyến" value={f.cap} options={caps} onChange={(cap) => set({ cap })} />
          <Money label="Ngân sách" required value={f.budget} onChange={(budget) => set({ budget })} hint={offer.data && !old?.paid_at ? `Từ ${vnd(offer.data.budget_min)} tới ${vnd(offer.data.budget_max)}${f.guests ? `, ${f.guests} khách nên để ${vnd(wish)}` : ""}` : undefined} />
          <label>Tên công ty<input maxLength={300} required={!f.contact.trim()} value={f.company_name} onChange={(e) => set({ company_name: e.target.value })} /></label>
          <label>Mã số thuế<input pattern="\d{10}(-\d{3})?|\d{12}" title="10 số, 10 số và 3 số chi nhánh, hoặc 12 số" value={f.tax_code} onChange={(e) => set({ tax_code: e.target.value })} /></label>
        </div>
        <label>Địa chỉ trên hoá đơn<input maxLength={300} required={Boolean(f.tax_code.trim())} value={f.address} onChange={(e) => set({ address: e.target.value })} /></label>
        <div className="form-2">
          <label>Người liên hệ<input maxLength={120} value={f.contact} onChange={(e) => set({ contact: e.target.value })} /></label>
          <label>Số điện thoại<input type="tel" value={f.phone} onChange={(e) => set({ phone: e.target.value })} /></label>
          <label>Email<input type="email" maxLength={160} value={f.email} onChange={(e) => set({ email: e.target.value })} /></label>
        </div>
        {offer.data ? <p className="hint">Mỗi khách đi được {offer.data.trips_per_guest} chuyến, mã chạy từ trước tiệc {offer.data.hours_before} giờ tới {offer.data.valid_days} ngày sau tiệc. Mã chỉ chạy khi tiền đã về.</p> : null}
        <ErrorText>{offer.error}</ErrorText>
        <FormEnd busy={busy || !offer.data} error={error} onClose={onClose} save={old ? "Lưu" : "Tạo và lấy mã chuyển khoản"} />
      </form>
    </Modal>
  );
}
