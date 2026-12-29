import { useEffect, useRef, useState } from "react";
import { api } from "@/api/client";
import { message, when } from "@/lib";
import { Empty } from "@goan/ui";

export interface ChatMessage {
  id: string;
  kind: string;
  body: string;
  sender_user_id: string | null;
  sender_staff_id: string | null;
  sender_name: string | null;
  attachment_id: string | null;
  created_at: string;
}

function Photo({ id }: { id: string }) {
  const [url, setUrl] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    let alive = true;
    api.get<{ download_url: string | null }>(`/ops/chat/attachments/${id}`)
      .then((a) => alive && (a.download_url ? setUrl(a.download_url) : setError("Ảnh đã hết hạn lưu")))
      .catch((e) => alive && setError(message(e, "Không mở được ảnh")));
    return () => { alive = false; };
  }, [id]);
  if (error) return <span className="muted">{error}</span>;
  return url ? <a href={url} target="_blank" rel="noreferrer"><img src={url} alt="Ảnh trong hội thoại" /></a> : <span className="muted">Đang tải ảnh…</span>;
}

export function Messages({ items, right }: { items: ChatMessage[] | null; right?: (m: ChatMessage) => boolean }) {
  const box = useRef<HTMLDivElement>(null);
  const last = items?.[items.length - 1]?.id;
  useEffect(() => {
    if (box.current) box.current.scrollTop = box.current.scrollHeight;
  }, [last]);
  const mine = right ?? ((m: ChatMessage) => m.sender_staff_id !== null);
  return (
    <div className="talk" ref={box} tabIndex={0} role="log" aria-label="Nội dung hội thoại">
      {!items ? <Empty>Đang tải tin nhắn…</Empty> : !items.length ? <Empty>Chưa có tin nhắn nào.</Empty> : items.map((m) =>
        m.kind === "system" ? (
          <p key={m.id} className="talk-sys">{m.body}, {when(m.created_at)}</p>
        ) : (
          <div key={m.id} className={mine(m) ? "talk-row out" : "talk-row"}>
            <div className="bubble">{m.attachment_id ? <Photo id={m.attachment_id} /> : m.body}</div>
            <span className="small muted">{m.sender_name ?? "Người dùng"}, {when(m.created_at)}</span>
          </div>
        ),
      )}
    </div>
  );
}
