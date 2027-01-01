import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Badge, Button, Card, Empty, ErrorText } from "@goan/ui";
import { api } from "@/api/client";
import { Modal, useAsk } from "@/components/Ask";
import { FilesBox, FilesButton } from "@/components/Files";
import { Head } from "@/components/Head";
import { Icon } from "@/components/Icon";
import { FormEnd, Pick, day, daysLeft, orNull, useData, useSend } from "./company";

interface Lead {
  id: string;
  kind: string;
  name: string;
  contact: string | null;
  phone: string | null;
  address: string | null;
  stage: string;
  next_on: string | null;
  note: string | null;
  source: string;
  updated_at: string;
  files: number;
}

const KIND: Record<string, string> = { restaurant: "Quán", garage: "Gara", hotel: "Khách sạn", company: "Công ty", other: "Khác" };
const STAGE: Record<string, string> = { new: "Chưa gọi", contacted: "Đã liên hệ", meeting: "Đã hẹn gặp", won: "Đã đồng ý", lost: "Từ chối" };

export function LeadsPage() {
  const { data, error, reload } = useData<Lead[]>("/ops/company/leads");
  const [stage, setStage] = useState("");
  const [params, setParams] = useSearchParams();
  const [editing, setEditing] = useState<Lead | "new" | null>(params.has("them") ? "new" : null);
  useEffect(() => { if (params.has("them")) setParams({}, { replace: true }); }, []);
  const [files, setFiles] = useState<Lead | null>(null);
  const all = data ?? [];
  const open = all.filter((l) => l.stage !== "won" && l.stage !== "lost");
  const late = open.filter((l) => l.next_on && daysLeft(l.next_on) < 0).length;
  const rows = stage ? all.filter((l) => l.stage === stage) : open;
  return (
    <>
      <Head note={data ? `${open.length} nơi đang theo${late ? `, ${late} nơi quá hẹn gọi lại` : ""}` : undefined}>
        <Button kind="primary" onClick={() => setEditing("new")}><Icon name="plus" />Thêm nơi mới</Button>
      </Head>
      <ErrorText>{error}</ErrorText>
      <Card>
        <div className="tools">
          <div className="tabs" role="group" aria-label="Lọc theo bước">
            <button type="button" aria-pressed={!stage} onClick={() => setStage("")}>Đang theo<b>{open.length}</b></button>
            {Object.entries(STAGE).map(([k, v]) => <button key={k} type="button" aria-pressed={stage === k} onClick={() => setStage(k)}>{v}<b>{all.filter((l) => l.stage === k).length}</b></button>)}
          </div>
        </div>
        {!data ? (error ? null : <Empty>Đang tải…</Empty>) : !rows.length ? (
          <Empty>{stage ? "Không có nơi nào ở bước này." : <>Chưa có nơi nào đang theo. Thêm 5 gara gần bạn để bắt đầu, ghi ngày gọi lại để không quên ai.<Button onClick={() => setEditing("new")}>Thêm nơi đầu tiên</Button></>}</Empty>
        ) : (
          <div className="table-wrap stack"><table>
            <thead><tr><th>Nơi</th><th>Người liên hệ</th><th>Gọi lại</th><th>Bước</th><th>Ghi chú</th><th /></tr></thead>
            <tbody>
              {rows.map((l) => (
                <tr key={l.id}>
                  <td><b>{l.name}</b><div className="small muted">{[KIND[l.kind], l.address].filter(Boolean).join(", ")}</div>{l.source === "site" ? <Badge kind="ok">Tự gửi từ website</Badge> : l.source === "app" ? <Badge kind="ok">Tự gửi từ app</Badge> : null}</td>
                  <td data-l="Người liên hệ">{l.contact}{l.phone ? <div><a className="nowrap" href={`tel:${l.phone.replace(/[^\d+]/g, "")}`}>{l.phone}</a></div> : null}</td>
                  <td className="nowrap" data-l="Gọi lại">{l.next_on ? <>{day(l.next_on)}{open.includes(l) && daysLeft(l.next_on) <= 0 ? <div><Badge kind="bad">{daysLeft(l.next_on) ? "Quá hẹn" : "Hôm nay"}</Badge></div> : null}</> : <span className="muted">Chưa hẹn</span>}</td>
                  <td data-l="Bước"><Badge kind={l.stage === "won" ? "ok" : l.stage === "meeting" ? "warn" : "muted"}>{STAGE[l.stage]}</Badge></td>
                  <td className="wrap">{l.note}</td>
                  <td><div className="actions one-line"><FilesButton count={l.files} onClick={() => setFiles(l)} /><Button onClick={() => setEditing(l)}>Sửa</Button></div></td>
                </tr>
              ))}
            </tbody>
          </table></div>
        )}
        {stage === "won" ? <p className="foot">Nơi đã đồng ý thì tài xế tạo mã QR trong app, rồi theo dõi ở mục Quán và gara.</p> : null}
      </Card>
      {editing ? <LeadForm lead={editing === "new" ? null : editing} onClose={() => { setEditing(null); void reload(); }} onDone={() => { setEditing(null); void reload(); }} /> : null}
      {files ? <FilesBox kind="lead" id={files.id} title={files.name} hint="Hợp đồng hợp tác, ảnh giấy phép, ảnh quán." onClose={() => { setFiles(null); void reload(); }} /> : null}
    </>
  );
}

function LeadForm({ lead, onClose, onDone }: { lead: Lead | null; onClose: () => void; onDone: () => void }) {
  const ask = useAsk();
  const { busy, error, send } = useSend(onDone);
  const [f, setF] = useState({ kind: lead?.kind ?? "garage", name: lead?.name ?? "", contact: lead?.contact ?? "", phone: lead?.phone ?? "", address: lead?.address ?? "", stage: lead?.stage ?? "new", next_on: lead?.next_on ?? "", note: lead?.note ?? "" });
  const save = () => {
    const data = { ...f, contact: orNull(f.contact), phone: orNull(f.phone), address: orNull(f.address), next_on: orNull(f.next_on), note: orNull(f.note) };
    return lead ? api.put(`/ops/company/leads/${lead.id}`, { ...data, seen: lead.updated_at }) : api.post("/ops/company/leads", data);
  };
  async function remove() {
    if (lead && (await ask({ title: `Xoá ${lead.name}?`, body: "Xoá hẳn cả tên và số người liên hệ, không lấy lại được.", confirm: "Xoá", danger: true })) !== null) await send(() => api.delete(`/ops/company/leads/${lead.id}`));
  }
  return (
    <Modal title={lead ? lead.name : "Thêm nơi mới"} onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); void send(save); }}>
        <div className="form-2">
          <label>Tên<input autoFocus required minLength={2} maxLength={160} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></label>
          <Pick label="Loại" value={f.kind} options={KIND} onChange={(kind) => setF({ ...f, kind })} />
          <label>Người liên hệ<input maxLength={120} value={f.contact} onChange={(e) => setF({ ...f, contact: e.target.value })} /></label>
          <label>Số điện thoại<input type="tel" value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} /></label>
          <Pick label="Bước" value={f.stage} options={STAGE} onChange={(stage) => setF({ ...f, stage })} />
          <label>Ngày gọi lại<input type="date" value={f.next_on} onChange={(e) => setF({ ...f, next_on: e.target.value })} /></label>
        </div>
        <label>Địa chỉ<input maxLength={255} value={f.address} onChange={(e) => setF({ ...f, address: e.target.value })} /></label>
        <label>Ghi chú<textarea rows={3} maxLength={1000} value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} /></label>
        <FormEnd busy={busy} error={error} onClose={onClose} extra={lead ? <Button kind="danger" disabled={busy} onClick={() => void remove()}>Xoá</Button> : null} />
      </form>
    </Modal>
  );
}
