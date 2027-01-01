import { useState } from "react";
import { Badge, Button, Card, Empty, ErrorText } from "@goan/ui";
import { api } from "@/api/client";
import { Modal, useAsk } from "@/components/Ask";
import { Head } from "@/components/Head";
import { Icon } from "@/components/Icon";
import { FormEnd, Pick, day, orNull, today, useData, useSend } from "../company";
import { CHANNEL, PAGES } from "./shared";

interface Tracked { id: string; name: string; channel: string; page: string; promo_code: string | null; visits: number; downloads: number; closed_at: string | null; url: string; qr: string }
interface Notice { id: string; title: string; body: string | null; page: string | null; on_web: boolean; on_app: boolean; starts_on: string; ends_on: string; stopped_at: string | null }

export function LinksTab() {
  return (
    <>
      <Links />
      <Notices />
    </>
  );
}

function Notices() {
  const { data, error, reload } = useData<Notice[]>("/ops/company/marketing/notices");
  const { busy, error: failed, send } = useSend(reload);
  const [adding, setAdding] = useState(false);
  const now = today();
  return (
    <>
      <Card title="Tin trên website và app" action={<Button onClick={() => setAdding(true)}><Icon name="plus" />Đăng tin</Button>}>
        <ErrorText>{error || failed}</ErrorText>
        {!data ? (error ? null : <Empty>Đang tải…</Empty>) : !data.length ? <Empty>Chưa có tin nào. Tin hiện thành một dòng ở đầu website và nằm đầu hộp thông báo của app khách, tới hết ngày bạn chọn.</Empty> : (
          <div className="table-wrap stack"><table>
            <thead><tr><th>Tin</th><th>Hiện ở</th><th>Từ ngày</th><th>Tới ngày</th><th>Trạng thái</th><th /></tr></thead>
            <tbody>
            {data.map((n) => {
              const running = !n.stopped_at && n.ends_on >= now;
              return (
                <tr key={n.id}>
                  <td><b>{n.title}</b><div className="small muted">{n.body}</div></td>
                  <td data-l="Hiện ở">{[n.on_web ? "Website" : null, n.on_app ? "App khách" : null].filter(Boolean).join(", ")}</td>
                  <td className="nowrap" data-l="Từ ngày">{day(n.starts_on)}</td>
                  <td className="nowrap" data-l="Tới ngày">{day(n.ends_on)}</td>
                  <td data-l="Trạng thái">{!running ? <Badge>Đã dừng</Badge> : n.starts_on > now ? <Badge kind="warn">Chờ tới ngày</Badge> : <Badge kind="ok">Đang hiện</Badge>}</td>
                  <td>{running ? <div className="actions"><Button disabled={busy} onClick={() => void send(() => api.post(`/ops/company/marketing/notices/${n.id}/stop`))}>Gỡ xuống</Button></div> : null}</td>
                </tr>
              );
            })}
            </tbody>
          </table></div>
        )}
        {data && data.length > 1 ? <p className="foot">Website chỉ hiện tin đăng sau cùng còn hạn. Hộp thông báo của app hiện mọi tin còn hạn.</p> : null}
      </Card>
      {adding ? <NoticeForm onClose={() => setAdding(false)} onDone={() => { setAdding(false); void reload(); }} /> : null}
    </>
  );
}

function NoticeForm({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const { busy, error, send } = useSend(onDone);
  const [f, setF] = useState({ title: "", body: "", page: "", on_web: true, on_app: true, starts_on: today(), ends_on: "" });
  return (
    <Modal title="Đăng tin" onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); void send(() => api.post("/ops/company/marketing/notices", { ...f, body: orNull(f.body), page: orNull(f.page) })); }}>
        <label>Tin chính<input autoFocus required minLength={3} maxLength={80} placeholder="Giảm 30.000đ cho chuyến đầu với mã CHAOBAN" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></label>
        <label>Nói thêm<input maxLength={200} value={f.body} onChange={(e) => setF({ ...f, body: e.target.value })} /></label>
        <Pick label="Bấm vào thì mở trang (chỉ trên website)" value={f.page} options={{ "": "Không mở gì", ...PAGES }} onChange={(page) => setF({ ...f, page })} />
        <div className="form-2">
          <label>Từ ngày<input type="date" required value={f.starts_on} onChange={(e) => setF({ ...f, starts_on: e.target.value })} /></label>
          <label>Tới hết ngày<input type="date" required min={f.starts_on > today() ? f.starts_on : today()} value={f.ends_on} onChange={(e) => setF({ ...f, ends_on: e.target.value })} /></label>
        </div>
        <label className="inline"><input type="checkbox" checked={f.on_web} onChange={(e) => setF({ ...f, on_web: e.target.checked })} />Hiện trên website</label>
        <label className="inline"><input type="checkbox" checked={f.on_app} onChange={(e) => setF({ ...f, on_app: e.target.checked })} />Hiện trong hộp thông báo của app khách</label>
        <p className="hint">Từ ngày bắt đầu, mọi khách mở app hay website đều thấy. Tin nói giảm giá thì tạo voucher trước.</p>
        <FormEnd busy={busy || !(f.on_web || f.on_app)} error={error} onClose={onClose} save="Đăng tin" />
      </form>
    </Modal>
  );
}

function Links() {
  const ask = useAsk();
  const { data, error, reload } = useData<Tracked[]>("/ops/company/marketing/links");
  const { busy, error: failed, send } = useSend(reload);
  const [adding, setAdding] = useState(false);
  const [qr, setQr] = useState<Tracked | null>(null);
  async function close(l: Tracked) {
    if ((await ask({ title: `Ngừng đếm "${l.name}"?`, body: "Link cũ vẫn mở được trang chủ, chỉ không đếm nữa.", confirm: "Ngừng đếm" })) !== null) await send(() => api.post(`/ops/company/marketing/links/${l.id}/close`));
  }
  return (
    <>
      <Card title="Link và mã QR quảng bá">
        <Head note={data ? `${data.filter((l) => !l.closed_at).length} link đang đếm` : undefined}><Button kind="primary" onClick={() => setAdding(true)}><Icon name="plus" />Tạo link</Button></Head>
        <ErrorText>{error || failed}</ErrorText>
        {!data ? (error ? null : <Empty>Đang tải…</Empty>) : !data.length ? <Empty>Chưa có link nào. Tạo một link riêng cho mỗi bài đăng hay tờ rơi để biết chỗ nào có người xem.<Button onClick={() => setAdding(true)}>Tạo link đầu tiên</Button></Empty> : (
          <div className="table-wrap stack"><table>
            <thead><tr><th>Dùng cho</th><th>Kênh</th><th>Mở trang</th><th className="num">Lượt mở</th><th className="num">Bấm tải app</th><th /></tr></thead>
            <tbody>
            {data.map((l) => (
              <tr key={l.id}>
                <td><b>{l.name}</b><div className="mono muted break">{l.url}</div>{l.closed_at ? <Badge>Đã ngừng</Badge> : null}</td>
                <td data-l="Kênh">{CHANNEL[l.channel]}</td>
                <td data-l="Mở trang">{PAGES[l.page]}{l.promo_code ? <div className="small muted">Kèm mã {l.promo_code}</div> : null}</td>
                <td className="num" data-l="Lượt mở">{l.visits.toLocaleString("vi-VN")}</td>
                <td className="num" data-l="Bấm tải app">{l.downloads.toLocaleString("vi-VN")}</td>
                <td><div className="actions one-line"><Button onClick={() => setQr(l)}>Link và QR</Button>{l.closed_at ? null : <Button disabled={busy} onClick={() => void close(l)}>Ngừng</Button>}</div></td>
              </tr>
            ))}
            </tbody>
          </table></div>
        )}
      </Card>
      {adding ? <LinkForm onClose={() => setAdding(false)} onDone={(l) => { setAdding(false); setQr(l); void reload(); }} /> : null}
      {qr ? (
        <Modal title={qr.name} onClose={() => setQr(null)}>
          <img className="qr" src={qr.qr} alt={`Mã QR mở ${qr.url}`} />
          <label>Link để dán vào bài đăng<input readOnly value={qr.url} onFocus={(e) => e.target.select()} /></label>
          <footer><a className="btn" href={qr.qr} download={`goan-qr-${qr.name}.svg`}>Tải mã QR để in</a><Button kind="primary" onClick={() => setQr(null)}>Xong</Button></footer>
        </Modal>
      ) : null}
    </>
  );
}

function LinkForm({ onClose, onDone }: { onClose: () => void; onDone: (l: Tracked) => void }) {
  const { busy, error, send } = useSend(() => undefined);
  const [f, setF] = useState({ name: "", channel: "facebook", page: "/gioi-thieu", promo_code: "" });
  return (
    <Modal title="Tạo link quảng bá" onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); void send(async () => onDone(await api.post<Tracked>("/ops/company/marketing/links", { ...f, promo_code: orNull(f.promo_code) }))); }}>
        <label>Dùng cho việc gì<input autoFocus required minLength={3} maxLength={120} placeholder="Tờ rơi ở phố nhậu Trần Thị Lý" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></label>
        <div className="form-2">
          <Pick label="Kênh" value={f.channel} options={CHANNEL} onChange={(channel) => setF({ ...f, channel })} />
          <Pick label="Mở trang" value={f.page} options={PAGES} onChange={(page) => setF({ ...f, page })} />
        </div>
        <label>Mã voucher đi kèm, nếu có<input maxLength={32} value={f.promo_code} onChange={(e) => setF({ ...f, promo_code: e.target.value.toUpperCase() })} /></label>
        <FormEnd busy={busy} error={error} onClose={onClose} save="Tạo link" />
      </form>
    </Modal>
  );
}
