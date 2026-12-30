import { useState } from "react";
import { Badge, Button, Card, Empty, ErrorText, Table } from "@goan/ui";
import { api } from "@/api/client";
import { Modal, useAsk } from "@/components/Ask";
import { FilesBox, FilesButton } from "@/components/Files";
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
  const [editing, setEditing] = useState<Lead | "new" | null>(null);
  const [files, setFiles] = useState<Lead | null>(null);
  const rows = (data ?? []).filter((l) => (stage ? l.stage === stage : l.stage !== "won" && l.stage !== "lost"));
  const active = (data ?? []).filter((l) => l.stage !== "won" && l.stage !== "lost").length;
  return (
    <>
      <div className="tabs" role="group" aria-label="Lọc theo bước">
        <button type="button" aria-pressed={!stage} onClick={() => setStage("")}>Đang theo<b>{active}</b></button>
        {Object.entries(STAGE).map(([k, v]) => <button key={k} type="button" aria-pressed={stage === k} onClick={() => setStage(k)}>{v}<b>{(data ?? []).filter((l) => l.stage === k).length}</b></button>)}
      </div>
      <Card title="Quán, gara, công ty" action={<Button kind="primary" onClick={() => setEditing("new")}>Thêm nơi mới</Button>}>
        <ErrorText>{error}</ErrorText>
        {!data ? (error ? null : <Empty>Đang tải…</Empty>) : !rows.length ? <Empty>{stage ? "Không có nơi nào ở bước này." : "Chưa có nơi nào đang theo. Thêm 5 gara gần bạn để bắt đầu."}</Empty> : (
          <Table head={["Nơi", "Người liên hệ", "Bước", "Gọi lại", "Ghi chú", ""]}>
            {rows.map((l) => (
              <tr key={l.id}>
                <td><b>{l.name}</b> <span className="small muted">{KIND[l.kind]}</span>{l.source === "site" ? <div><Badge kind="ok">Tự gửi từ website</Badge></div> : null}<div className="small muted">{l.address}</div></td>
                <td>{l.contact}{l.phone ? <div><a href={`tel:${l.phone.replace(/[^\d+]/g, "")}`}>{l.phone}</a></div> : null}</td>
                <td><Badge kind={l.stage === "won" ? "ok" : l.stage === "meeting" ? "warn" : "muted"}>{STAGE[l.stage]}</Badge></td>
                <td className="nowrap">{l.next_on ? <>{day(l.next_on)}{active && l.stage !== "won" && l.stage !== "lost" && daysLeft(l.next_on) <= 0 ? <div><Badge kind="bad">{daysLeft(l.next_on) ? "Quá hẹn" : "Hôm nay"}</Badge></div> : null}</> : <span className="muted">Chưa hẹn</span>}</td>
                <td>{l.note}</td>
                <td><div className="actions one-line"><FilesButton count={l.files} onClick={() => setFiles(l)} /><Button onClick={() => setEditing(l)}>Sửa</Button></div></td>
              </tr>
            ))}
          </Table>
        )}
        <p className="hint">Nơi đã đồng ý thì tài xế tạo mã QR trong app, rồi theo dõi ở mục Mã QR quán, gara.</p>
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
