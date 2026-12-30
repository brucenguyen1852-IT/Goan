import { useState } from "react";
import { Badge, Button, Card, Empty, ErrorText, Table } from "@goan/ui";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Modal } from "@/components/Ask";
import { FilesBox, FilesButton } from "@/components/Files";
import { Head } from "@/components/Head";
import { Icon } from "@/components/Icon";
import { FormEnd, Pick, day, daysLeft, orNull, useData, useSend } from "./company";

interface Doc {
  id: string;
  kind: string;
  title: string;
  number: string | null;
  party: string | null;
  signed_on: string | null;
  expires_on: string | null;
  kept_at: string;
  note: string | null;
  archived_at: string | null;
  files: number;
}

const KIND: Record<string, string> = { license: "Giấy phép, đăng ký", contract: "Hợp đồng", insurance: "Bảo hiểm", tax: "Thuế, kế toán", policy: "Nội quy, chính sách", other: "Khác" };

function Expiry({ on }: { on: string | null }) {
  if (!on) return <span className="muted">Không có hạn</span>;
  const left = daysLeft(on);
  return <>{day(on)}{left < 0 ? <div><Badge kind="bad">Đã hết hạn</Badge></div> : left <= 30 ? <div><Badge kind="warn">{left ? `Còn ${left} ngày` : "Hết hạn hôm nay"}</Badge></div> : null}</>;
}

export function DocumentsPage() {
  const { can } = useAuth();
  const write = can("company:document:write");
  const [archived, setArchived] = useState(false);
  const { data, error, reload } = useData<Doc[]>(`/ops/company/documents?archived=${archived}`);
  const [editing, setEditing] = useState<Doc | "new" | null>(null);
  const [files, setFiles] = useState<Doc | null>(null);
  return (
    <>
      <Head note="GoAn nhắc qua email trước 30, 14, 7, 3, 1 ngày và đúng ngày hết hạn">
        {write ? <Button kind="primary" onClick={() => setEditing("new")}><Icon name="plus" />Thêm giấy tờ</Button> : null}
      </Head>
      <ErrorText>{error}</ErrorText>
      <Card>
        <div className="tools">
          <div className="segmented" role="group" aria-label="Lọc giấy tờ">
            <button type="button" aria-pressed={!archived} onClick={() => setArchived(false)}>Đang dùng</button>
            <button type="button" aria-pressed={archived} onClick={() => setArchived(true)}>Đã cất</button>
          </div>
        </div>
        {!data ? (error ? null : <Empty>Đang tải…</Empty>) : !data.length ? <Empty>{archived ? "Chưa cất giấy nào." : "Chưa có giấy tờ nào. Bắt đầu với giấy đăng ký doanh nghiệp và hợp đồng bảo hiểm."}{write && !archived ? <Button onClick={() => setEditing("new")}>Thêm giấy tờ</Button> : null}</Empty> : (
          <Table head={["Giấy tờ", "Loại", "Ký với, cấp bởi", "Hết hạn", "Bản gốc ở đâu", "Bản PDF", ""]}>
            {data.map((d) => (
              <tr key={d.id}>
                <td><b>{d.title}</b><div className="small muted">{[d.number ? `Số ${d.number}` : null, d.signed_on ? `ngày ${day(d.signed_on)}` : null].filter(Boolean).join(", ")}</div>{d.note ? <div className="small">{d.note}</div> : null}</td>
                <td>{KIND[d.kind]}</td>
                <td>{d.party}</td>
                <td className="nowrap"><Expiry on={d.expires_on} /></td>
                <td className="break">{d.kept_at}</td>
                <td><FilesButton count={d.files} onClick={() => setFiles(d)} /></td>
                <td>{write ? <Button onClick={() => setEditing(d)}>Sửa</Button> : null}</td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
      {editing ? <DocForm doc={editing === "new" ? null : editing} onClose={() => setEditing(null)} onDone={(d) => { if (editing === "new") setFiles(d); setEditing(null); void reload(); }} /> : null}
      {files ? <FilesBox kind="document" id={files.id} title={files.title} hint="Lưu bản quét PDF để mở lúc cần. Bản gốc vẫn phải cất ở chỗ đã ghi." onClose={() => { setFiles(null); void reload(); }} /> : null}
    </>
  );
}

function DocForm({ doc, onClose, onDone }: { doc: Doc | null; onClose: () => void; onDone: (d: Doc) => void }) {
  const { busy, error, send } = useSend(() => undefined);
  const [f, setF] = useState({ kind: doc?.kind ?? "license", title: doc?.title ?? "", number: doc?.number ?? "", party: doc?.party ?? "", signed_on: doc?.signed_on ?? "", expires_on: doc?.expires_on ?? "", kept_at: doc?.kept_at ?? "", note: doc?.note ?? "", archived: Boolean(doc?.archived_at) });
  const save = () => {
    const data = { ...f, number: orNull(f.number), party: orNull(f.party), signed_on: orNull(f.signed_on), expires_on: orNull(f.expires_on), note: orNull(f.note) };
    return doc ? api.put<Doc>(`/ops/company/documents/${doc.id}`, data) : api.post<Doc>("/ops/company/documents", data);
  };
  return (
    <Modal title={doc ? "Sửa giấy tờ" : "Thêm giấy tờ"} onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); void send(async () => onDone(await save())); }}>
        <label>Tên giấy tờ<input autoFocus required minLength={3} maxLength={200} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></label>
        <div className="form-2">
          <Pick label="Loại" value={f.kind} options={KIND} onChange={(kind) => setF({ ...f, kind })} />
          <label>Số giấy tờ<input maxLength={80} value={f.number} onChange={(e) => setF({ ...f, number: e.target.value })} /></label>
          <label>Ngày ký, ngày cấp<input type="date" value={f.signed_on} onChange={(e) => setF({ ...f, signed_on: e.target.value })} /></label>
          <label>Ngày hết hạn<input type="date" value={f.expires_on} onChange={(e) => setF({ ...f, expires_on: e.target.value })} /></label>
        </div>
        <label>Ký với ai, cơ quan nào cấp<input maxLength={160} value={f.party} onChange={(e) => setF({ ...f, party: e.target.value })} /></label>
        <label>Bản gốc cất ở đâu<input required minLength={2} maxLength={300} placeholder="Tủ hồ sơ văn phòng, hoặc link thư mục Drive" value={f.kept_at} onChange={(e) => setF({ ...f, kept_at: e.target.value })} /></label>
        <label>Ghi chú<textarea rows={2} maxLength={500} placeholder="Đừng ghi mật khẩu hay khoá API" value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} /></label>
        {doc ? <label className="inline"><input type="checkbox" checked={f.archived} onChange={(e) => setF({ ...f, archived: e.target.checked })} />Không dùng nữa, cất đi và ngừng nhắc hạn</label> : null}
        <FormEnd busy={busy} error={error} onClose={onClose} />
      </form>
    </Modal>
  );
}
