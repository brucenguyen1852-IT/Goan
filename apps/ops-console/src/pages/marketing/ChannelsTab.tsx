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
      {!data ? (error ? null : <Empty>Đang tải…</Empty>) : (
        <>
          <p className="hint">Link trang hiện ở chân website GoAn. Lưu xong, website đổi trong vòng 5 phút. Để trống rồi lưu thì gỡ link.</p>
          <div className="mk-c-channels">
            {data.map((c) => <ChannelCard key={c.key} c={c} onSaved={reload} />)}
          </div>
        </>
      )}
    </>
  );
}

function ChannelCard({ c, onSaved }: { c: Channel; onSaved: () => unknown }) {
  const [url, setUrl] = useState(c.url ?? "");
  const [review, setReview] = useState(c.review_url ?? "");
  const [saved, setSaved] = useState(false);
  const { busy, error, send } = useSend(async () => { setSaved(true); await onSaved(); });
  const name = CHANNEL[c.key] ?? c.key;
  const facebook = c.key === "facebook";
  return (
    <Card title={name} action={facebook ? (c.connected ? <Badge kind="ok">Đã nối trang</Badge> : c.error ? <Badge kind="bad">Khoá hết hiệu lực</Badge> : <Badge>Chưa nối</Badge>) : undefined}>
      <form className="mk-c-form" onSubmit={(e) => { e.preventDefault(); setSaved(false); void send(() => api.put(`${BASE}/channels/${c.key}`, { url, review_url: review })); }}>
        <label>Link trang {name}<input type="url" inputMode="url" autoComplete="off" spellCheck={false} maxLength={300} placeholder={SAMPLE[c.key]} value={url} onChange={(e) => { setUrl(e.target.value); setSaved(false); }} /></label>
        {c.key === "google" ? (
          <label>Link xin đánh giá<input type="url" inputMode="url" autoComplete="off" spellCheck={false} maxLength={300} placeholder="https://g.page/r/ma-cua-ban/review" value={review} onChange={(e) => { setReview(e.target.value); setSaved(false); }} /><span className="hint">App khách dùng link này để mời khách đánh giá sau khi họ chấm sao chuyến đi.</span></label>
        ) : null}
        <ErrorText>{error}</ErrorText>
        <div className="mk-c-save">
          <Button type="submit" disabled={busy}>{busy ? "Đang lưu…" : "Lưu link"}</Button>
          <span role="status">{saved ? "Đã lưu." : ""}</span>
        </div>
      </form>
      {facebook ? (
        c.connected ? <p className="mk-c-state">GoAn tự đăng bài đã hẹn lên trang <b>{c.page_name}</b>.</p> : (
          <div className="mk-c-state">
            {c.error ? <p className="mk-c-note">Trang {c.page_name}: {c.error}</p> : null}
            <p>{c.error ? "Để nối lại" : "Để GoAn tự đăng bài"}, chủ công ty làm trên máy chủ:</p>
            <ol>
              <li>Tạo ứng dụng trên Meta for Developers cho trang của công ty.</li>
              <li>Chạy <code>deploy/set-facebook.sh</code> trên máy chủ rồi dán App ID, App Secret và mã truy cập khi được hỏi. Cách lấy ba mã ghi trong <code>deploy/README.md</code>.</li>
            </ol>
            <p>Không gõ khoá vào Console. Chưa nối thì bài vẫn lên lịch được, tới giờ bạn chép nội dung và đăng tay.</p>
          </div>
        )
      ) : <p className="mk-c-state">GoAn chưa tự đăng lên {name}. Bài vẫn lên lịch được, tới giờ bạn chép nội dung và đăng tay.</p>}
    </Card>
  );
}
