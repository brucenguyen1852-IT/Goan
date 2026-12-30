import { useState } from "react";
import { Button, ErrorText } from "@goan/ui";
import { api } from "@/api/client";
import { useAsk } from "@/components/Ask";
import { useSend } from "../company";
import { photoUrl, postAt, PROFILES, selfPosting, type ChannelInfo, type Post } from "./posts";
import { BASE } from "./shared";

export function PostActions({ post, channels, brief, onEdit, onChanged }: { post: Post; channels: ChannelInfo[]; brief?: boolean; onEdit: () => void; onChanged: () => unknown }) {
  const ask = useAsk();
  const { busy, error, send } = useSend(onChanged);
  const [copied, setCopied] = useState("");
  const name = PROFILES[post.channel];
  const page = postAt(post, channels);
  const posted = post.state === "posted";
  const byHand = !posted && (post.state === "failed" || (post.state !== "unsure" && !selfPosting(post.channel, channels)));

  async function copy() {
    try {
      await navigator.clipboard.writeText(post.text);
      setCopied(`Đã chép lời bài. Dán vào ${name}, đăng xong quay lại đây dán link.`);
    } catch {
      setCopied("Trình duyệt không cho chép. Mở bài ra, bôi đen lời rồi chép tay.");
      return;
    }
    window.open(page, "_blank", "noopener");
  }
  async function paste() {
    const url = await ask({ title: `Dán link bài đã đăng trên ${name}`, body: "Bài chuyển sang Đã đăng. Dán nhầm thì mở bài ra dán lại được.", confirm: "Ghi là đã đăng", field: { label: "Link bài", type: "url", min: 12, placeholder: "https://" } });
    if (url !== null) await send(() => api.post(`${BASE}/posts/${post.id}/posted`, { url }));
  }
  async function remove() {
    const body = posted ? "Chỉ xoá khỏi lịch ở đây, bài trên mạng vẫn còn. Muốn gỡ thì gỡ ngay trên trang đó." : post.visits ? "Link của bài đã có người mở. Link đó vẫn vào được website, chỉ ngừng đếm." : "Bài và ảnh của bài bị xoá, không lấy lại được.";
    if ((await ask({ title: `Xoá bài "${post.title}"?`, body, confirm: "Xoá bài", danger: true })) !== null) await send(() => api.delete(`${BASE}/posts/${post.id}`));
  }

  return (
    <div className="mk-p-act">
      <div className="actions">
        {post.state === "unsure" ? <a className="btn btn-primary" href={page} target="_blank" rel="noreferrer">Mở trang Facebook</a> : null}
        {byHand ? <Button kind={brief && post.state === "scheduled" ? "primary" : "default"} onClick={() => void copy()}>Chép lời và mở {name}</Button> : null}
        {byHand && post.photo ? <a className="btn" href={photoUrl(post.photo)} download={`goan-${post.photo.slice(0, 6)}.${post.photo.split(".")[1]}`}>Tải ảnh</a> : null}
        {posted && post.external_url ? <a className="btn btn-primary" href={post.external_url} target="_blank" rel="noreferrer">Mở bài đã đăng</a> : null}
        {byHand || posted || post.state === "unsure" ? <Button disabled={busy} onClick={() => void paste()}>{posted ? "Dán lại link" : "Dán link bài đã đăng"}</Button> : null}
        {posted ? null : <Button disabled={busy} onClick={onEdit}>{post.state === "draft" || post.state === "scheduled" ? "Sửa bài" : "Sửa và hẹn lại"}</Button>}
        {brief ? null : <Button kind="danger" disabled={busy} onClick={() => void remove()}>Xoá</Button>}
      </div>
      <p className="hint" role="status">{copied}</p>
      <ErrorText>{error}</ErrorText>
    </div>
  );
}
