import { useState } from "react";
import { Button, Empty, ErrorText } from "@goan/ui";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { message, when } from "@/lib";
import { useData } from "@/pages/company";
import { Modal, useAsk } from "./Ask";

export type OwnerKind = "document" | "entry" | "employee" | "driver" | "lead" | "request";
export interface StoredFile {
  id: string;
  owner_kind: OwnerKind;
  owner_label: string;
  name: string;
  ext: string;
  size: number;
  created_at: string;
  created_by_name: string | null;
}

const WRITE: Partial<Record<OwnerKind, string>> = { document: "company:document:write", entry: "company:ledger:write", employee: "company:payroll:write", driver: "driver:profile:approve", lead: "company:lead:write" };
export const size = (n: number) => (n < 1_048_576 ? `${Math.max(1, Math.round(n / 1024))} KB` : `${(n / 1_048_576).toLocaleString("vi-VN", { maximumFractionDigits: 1 })} MB`);

export function FileLink({ file, onError }: { file: StoredFile; onError: (e: string) => void }) {
  async function open() {
    const tab = window.open("", "_blank");
    try {
      const url = URL.createObjectURL(await api.blob(`/ops/company/files/${file.id}/content`));
      if (tab) tab.location.href = url;
      else {
        const a = document.createElement("a");
        a.href = url;
        a.download = file.name;
        a.click();
      }
      setTimeout(() => URL.revokeObjectURL(url), 600_000);
      onError("");
    } catch (e) {
      tab?.close();
      onError(message(e, "Không mở được tệp"));
    }
  }
  return <button type="button" className="link file-name" onClick={() => void open()}><span className={`ext ext-${file.ext}`}>{file.ext.toUpperCase()}</span>{file.name}</button>;
}

export function FilesButton({ count, onClick }: { count: number; onClick: () => void }) {
  return <button type="button" className="btn btn-default files-btn" aria-label={count ? `${count} tệp đính kèm` : "Đính kèm tệp"} onClick={onClick}>{count ? `${count} tệp` : "Đính kèm"}</button>;
}

export function FilesBox({ kind, id, title, hint, write: own, onClose }: { kind: OwnerKind; id: string; title: string; hint?: string; write?: boolean; onClose: () => void }) {
  const { can } = useAuth();
  const ask = useAsk();
  const { data, error, setError, reload } = useData<StoredFile[]>(`/ops/company/files?owner_kind=${kind}&owner_id=${id}`);
  const [busy, setBusy] = useState(false);
  const perm = WRITE[kind];
  const write = perm ? can(perm) : !!own;

  async function add(list: FileList | null) {
    if (!list?.length) return;
    setBusy(true);
    const failed: string[] = [];
    for (const file of list) {
      const body = new FormData();
      body.set("owner_kind", kind);
      body.set("owner_id", id);
      body.set("file", file);
      try {
        await api.upload("/ops/company/files", body);
      } catch (e) {
        failed.push(`${file.name}: ${message(e)}`);
      }
    }
    await reload();
    setError(failed.join(". "));
    setBusy(false);
  }
  async function remove(f: StoredFile) {
    if ((await ask({ title: `Xoá ${f.name}?`, body: "Tệp bị xoá khỏi máy chủ, không lấy lại được.", confirm: "Xoá tệp", danger: true })) === null) return;
    try {
      await api.delete(`/ops/company/files/${f.id}`);
      await reload();
    } catch (e) {
      setError(message(e));
    }
  }

  return (
    <Modal title={title} onClose={onClose} wide>
      {hint ? <p className="muted">{hint}</p> : null}
      {write ? (
        <label className={`drop${busy ? " busy" : ""}`} onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); if (!busy) void add(e.dataTransfer.files); }}>
          <input type="file" multiple disabled={busy} accept="application/pdf,image/jpeg,image/png,image/webp" onChange={(e) => { void add(e.target.files).then(() => { e.target.value = ""; }); }} />
          <b>{busy ? "Đang tải lên…" : "Chọn tệp hoặc kéo thả vào đây"}</b>
          <span>PDF hoặc ảnh JPG, PNG, WEBP, mỗi tệp tối đa 10 MB</span>
        </label>
      ) : null}
      <ErrorText>{error}</ErrorText>
      {!data ? (error ? null : <Empty>Đang tải…</Empty>) : !data.length ? <Empty>Chưa có tệp nào.</Empty> : (
        <ul className="file-list">
          {data.map((f) => (
            <li key={f.id}>
              <FileLink file={f} onError={setError} />
              <span className="small muted">{size(f.size)}, {f.created_by_name ?? "không rõ ai"} gửi {when(f.created_at)}</span>
              {write ? <Button kind="danger" onClick={() => void remove(f)}>Xoá</Button> : null}
            </li>
          ))}
        </ul>
      )}
      <footer><Button kind="primary" onClick={onClose}>Xong</Button></footer>
    </Modal>
  );
}
