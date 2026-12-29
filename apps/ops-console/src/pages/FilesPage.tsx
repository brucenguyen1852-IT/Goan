import { useEffect, useState } from "react";
import { Card, Empty, ErrorText, Table } from "@goan/ui";
import { FileLink, size, type StoredFile } from "@/components/Files";
import { useAuth } from "@/auth/useAuth";
import { when } from "@/lib";
import { useData } from "./company";

const KIND: Record<string, [string, string]> = {
  document: ["Giấy tờ công ty", "company:document:read"],
  entry: ["Chứng từ thu chi", "company:ledger:read"],
  employee: ["Hồ sơ nhân viên", "company:payroll:read"],
  driver: ["Hồ sơ tài xế", "driver:profile:approve"],
  lead: ["Quán, gara", "company:lead:write"],
};

export function FilesPage() {
  const { can } = useAuth();
  const [kind, setKind] = useState("");
  const [text, setText] = useState("");
  const [q, setQ] = useState("");
  const [failed, setFailed] = useState("");
  useEffect(() => {
    const t = setTimeout(() => setQ(text.trim()), 300);
    return () => clearTimeout(t);
  }, [text]);
  const { data, error } = useData<StoredFile[]>(`/ops/company/files?${new URLSearchParams({ q, limit: "200", ...(kind ? { owner_kind: kind } : {}) })}`);
  return (
    <>
      <div className="bar">
        <input type="search" className="search" aria-label="Tìm tệp" placeholder="Tên tệp" value={text} onChange={(e) => setText(e.target.value)} />
        <div className="tabs" role="group" aria-label="Lọc theo loại">
          <button type="button" aria-pressed={!kind} onClick={() => setKind("")}>Tất cả</button>
          {Object.entries(KIND).filter(([, [, p]]) => can(p)).map(([k, [label]]) => <button key={k} type="button" aria-pressed={kind === k} onClick={() => setKind(k)}>{label}</button>)}
        </div>
      </div>
      <Card>
        <ErrorText>{error || failed}</ErrorText>
        {!data ? (error ? null : <Empty>Đang tải…</Empty>) : !data.length ? <Empty>{q ? "Không có tệp nào khớp." : "Chưa có tệp nào. Đính kèm từ khoản thu chi, giấy tờ, nhân viên, tài xế hoặc quán."}</Empty> : (
          <Table head={["Tệp", "Thuộc về", "Loại", "Dung lượng", "Người gửi", "Lúc"]}>
            {data.map((f) => (
              <tr key={f.id}>
                <td><FileLink file={f} onError={setFailed} /></td>
                <td>{f.owner_label}</td>
                <td>{KIND[f.owner_kind]?.[0]}</td>
                <td className="nowrap">{size(f.size)}</td>
                <td>{f.created_by_name}</td>
                <td className="nowrap">{when(f.created_at)}</td>
              </tr>
            ))}
          </Table>
        )}
        {data?.length === 200 ? <p className="hint">Chỉ hiện 200 tệp mới nhất. Tìm theo tên để thấy tệp cũ hơn.</p> : null}
      </Card>
    </>
  );
}
