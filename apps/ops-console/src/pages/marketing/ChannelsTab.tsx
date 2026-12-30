import { useState } from "react";
import { Badge, Button, Card, Empty, ErrorText } from "@goan/ui";
import { api } from "@/api/client";
import { useData, useSend } from "../company";
import { BASE, CHANNEL } from "./shared";

interface Channel { key: "facebook" | "tiktok" | "google"; url: string | null; review_url: string | null; connected: boolean; page_name: string | null; error: string | null }

const SAMPLE = { facebook: "https://www.facebook.com/goan.laiho", tiktok: "https://www.tiktok.com/@goan.laiho", google: "https://g.page/goan-laiho" };

export function ChannelsTab() {
  const { data, error, reload } = useData<Channel[]>(`${BASE}/channels`);
  return (
    <>
      <ErrorText>{error}</ErrorText>
      <Card title="Link trang ở chân website">
        {!data ? (error ? null : <Empty>Đang tải…</Empty>) : data.map((c) => <ChannelRow key={c.key} c={c} onSaved={reload} />)}
        <p className="foot">Lưu xong, website đổi trong vòng 5 phút. Để trống rồi lưu thì gỡ link. Kênh đăng tay vẫn lên lịch bài được, tới giờ bạn chép nội dung và đăng.</p>
      </Card>
    </>
  );
}

function ChannelRow({ c, onSaved }: { c: Channel; onSaved: () => unknown }) {
  const [url, setUrl] = useState(c.url ?? "");
  const [review, setReview] = useState(c.review_url ?? "");
  const [saved, setSaved] = useState(false);
  const { busy, error, send } = useSend(async () => { setSaved(true); await onSaved(); });
  const name = CHANNEL[c.key] ?? c.key;
  const facebook = c.key === "facebook";
  return (
    <form className="kd-channel" onSubmit={(e) => { e.preventDefault(); setSaved(false); void send(() => api.put(`${BASE}/channels/${c.key}`, { url, review_url: review })); }}>
      <div><b>{name}</b>{!facebook ? <Badge>Đăng tay</Badge> : c.connected ? <><Badge kind="ok">Đã nối trang</Badge><small className="muted">Tự đăng lên {c.page_name}</small></> : c.error ? <Badge kind="bad">Khoá hết hiệu lực</Badge> : <Badge>Chưa nối, đăng tay</Badge>}</div>
      <div className="form-2">
        <label>Link trang {name}<input type="url" inputMode="url" autoComplete="off" spellCheck={false} maxLength={300} placeholder={SAMPLE[c.key]} value={url} onChange={(e) => { setUrl(e.target.value); setSaved(false); }} /></label>
        {c.key === "google" ? (
          <label>Link xin đánh giá, app mời khách sau khi chấm sao<input type="url" inputMode="url" autoComplete="off" spellCheck={false} maxLength={300} placeholder="https://g.page/r/ma-cua-ban/review" value={review} onChange={(e) => { setReview(e.target.value); setSaved(false); }} /></label>
        ) : null}
      </div>
      <Button type="submit" disabled={busy}>{busy ? "Đang lưu…" : saved ? "Đã lưu" : "Lưu link"}</Button>
      <span className="sr" role="status">{saved ? "Đã lưu." : ""}</span>
      <ErrorText>{error}</ErrorText>
      {facebook && c.error ? <p className="mk-c-note">Trang {c.page_name}: {c.error}</p> : null}
      {facebook && !c.connected ? (
        <details className="skipped">
          <summary>{c.error ? "Cách nối lại" : "Cách nối để GoAn tự đăng bài"}, dành cho chủ công ty</summary>
          <ol>
            <li>Tạo ứng dụng trên Meta for Developers cho trang của công ty.</li>
            <li>Chạy <code>deploy/set-facebook.sh</code> trên máy chủ rồi dán App ID, App Secret và mã truy cập khi được hỏi. Cách lấy ba mã ghi trong <code>deploy/README.md</code>.</li>
          </ol>
          <p className="hint">Không gõ khoá vào Console.</p>
        </details>
      ) : null}
    </form>
  );
}
