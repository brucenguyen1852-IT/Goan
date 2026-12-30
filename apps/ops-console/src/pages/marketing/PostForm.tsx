import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Button, ErrorText } from "@goan/ui";
import { api } from "@/api/client";
import { Modal, useAsk } from "@/components/Ask";
import { orNull, Pick, useData, useOnceKey, useSend } from "../company";
import { lighter } from "./draw";
import { ImageMaker } from "./ImageMaker";
import { photoUrl, PROFILES, selfPosting, wall, type ChannelInfo, type Post, type Profile, type TemplateList } from "./posts";
import { BASE, PAGES } from "./shared";

const SLOT = /\{[^{}\s]{1,30}\}/g;

async function sendPhoto(file: Blob) {
  const form = new FormData();
  form.append("file", file, "anh.jpg");
  return (await api.upload<{ photo: string }>(`${BASE}/posts/photo`, form)).photo;
}

function draftOf(post: Post | null) {
  const at = post?.publish_at ? wall(post.publish_at) : "";
  return {
    channel: post?.channel ?? ("facebook" as Profile),
    title: post?.title ?? "",
    body: post?.body ?? "",
    note: post?.note ?? "",
    photo: post?.photo ?? null,
    page: post?.page ?? "/gioi-thieu",
    promo_code: post?.promo_code ?? "",
    date: at.slice(0, 10),
    time: at.slice(11),
  };
}

export function PostForm({ post, channels, onClose, onSaved }: { post: Post | null; channels: ChannelInfo[]; onClose: () => void; onSaved: (p: Post) => void }) {
  const ask = useAsk();
  const { data: ready, error: noTemplates } = useData<TemplateList>(`${BASE}/templates`);
  const [start] = useState(() => draftOf(post));
  const [f, setF] = useState(start);
  const [template, setTemplate] = useState("");
  const [making, setMaking] = useState(false);
  const key = useOnceKey(f);
  const { busy, error, send } = useSend(() => undefined);
  const area = useRef<HTMLTextAreaElement>(null);
  const set = (change: Partial<typeof f>) => setF((old) => ({ ...old, ...change }));

  const templates = ready?.items ?? [];
  const max = f.channel === "google" ? 1500 : 2000;
  const facebook = channels.find((c) => c.key === "facebook");
  const values: Record<string, string | null> = Object.fromEntries(ready?.slots.map((s) => [s.slot, s.value]) ?? []);
  values["{link}"] = post?.link ?? "(link của bài, có sau khi lưu)";
  values["{ma}"] = f.promo_code || null;
  const text = f.body.replace(SLOT, (s) => values[s] ?? s);
  const left = ready ? [...new Set(text.match(SLOT) ?? [])] : [];

  async function close() {
    if (JSON.stringify(f) === JSON.stringify(start) || (await ask({ title: "Bỏ phần đang soạn?", body: "Những gì bạn vừa gõ chưa được lưu.", confirm: "Bỏ", danger: true })) !== null) onClose();
  }
  async function use(key: string) {
    const t = templates.find((x) => x.key === key);
    const typed = f.body.trim() && !templates.some((x) => x.body === f.body);
    if (t && typed && (await ask({ title: "Thay lời đang soạn bằng mẫu này?", body: "Tên, lời bài, ghi chú, kênh và trang mở sẽ đổi theo mẫu.", confirm: "Dùng mẫu" })) === null) return;
    setTemplate(key);
    if (t) set({ channel: t.channel, title: t.title, body: t.body, note: t.note, page: t.page });
  }
  function insert(slot: string) {
    const el = area.current;
    if (!el) return;
    el.setRangeText(slot, el.selectionStart, el.selectionEnd, "end");
    set({ body: el.value });
    el.focus();
  }
  function save(form: HTMLFormElement, scheduled: boolean) {
    if (!form.reportValidity()) return;
    const { date, time, ...rest } = f;
    const body = { ...rest, note: orNull(f.note), promo_code: orNull(f.promo_code), publish_at: date && time ? `${date}T${time}:00+07:00` : null, scheduled };
    void send(async () => onSaved(await (post ? api.put<Post>(`${BASE}/posts/${post.id}`, body) : api.post<Post>(`${BASE}/posts`, body, key))));
  }

  return (
    <>
      <Modal plain wide title={post ? "Sửa bài" : "Soạn bài"} onClose={() => void close()}>
        <form className="mk-p mk-p-form" onSubmit={(e) => e.preventDefault()}>
          <div className="mk-p-two">
            <div className="mk-p-fields">
              <label>
                Bắt đầu từ
                <select value={template} disabled={!ready} onChange={(e) => void use(e.target.value)}>
                  <option value="">{post ? "Lời đang có" : "Viết từ đầu"}</option>
                  {Object.entries(PROFILES).map(([key, name]) => (
                    <optgroup key={key} label={`Mẫu ${name}`}>
                      {templates.filter((t) => t.channel === key).map((t) => <option key={t.key} value={t.key}>{t.title}</option>)}
                    </optgroup>
                  ))}
                </select>
                {noTemplates ? <span className="hint">Không tải được mẫu bài: {noTemplates}</span> : null}
              </label>
              <div className="form-2">
                <Pick label="Kênh" value={f.channel} options={PROFILES} onChange={(channel) => set({ channel: channel as Profile })} />
                <Pick label="Link trong bài mở trang" value={f.page} options={PAGES} onChange={(page) => set({ page })} />
              </div>
              <label>Tên bài, chỉ người trong công ty thấy<input required minLength={3} maxLength={120} value={f.title} onChange={(e) => set({ title: e.target.value })} /></label>
              <label>
                Lời bài
                <textarea ref={area} required minLength={3} maxLength={max} rows={9} value={f.body} onChange={(e) => set({ body: e.target.value })} />
                <span className="hint">{f.body.length.toLocaleString("vi-VN")}/{max.toLocaleString("vi-VN")} chữ. Bấm một ô dưới đây để chèn vào chỗ con trỏ, GoAn điền giá trị lúc đăng.</span>
              </label>
              <div className="chips mk-p-slots" role="group" aria-label="Chèn ô tự điền">
                {ready?.slots.map((s) => <button key={s.slot} type="button" onClick={() => insert(s.slot)}>{s.label}</button>)}
              </div>
              <label>Mã voucher, nếu có<input autoComplete="off" maxLength={32} required={f.body.includes("{ma}")} value={f.promo_code} onChange={(e) => set({ promo_code: e.target.value.toUpperCase().trim() })} /><span className="hint">Voucher công khai đã tạo ở mục Voucher.</span></label>
              <label>Ghi chú cho người làm bài<textarea maxLength={600} rows={3} value={f.note} onChange={(e) => set({ note: e.target.value })} /></label>
              <div className="form-2">
                <label>Ngày đăng<input type="date" required={!!f.time} value={f.date} onChange={(e) => set({ date: e.target.value })} /></label>
                <label>Giờ đăng, giờ Việt Nam<input type="time" required={!!f.date} value={f.time} onChange={(e) => set({ time: e.target.value })} /></label>
              </div>
              <p className="hint">
                {f.channel !== "facebook" ? `GoAn không tự đăng lên ${PROFILES[f.channel]}. Tới giờ, bài nằm ở đầu trang Lịch đăng bài để bạn chép lời, tải ảnh và đăng tay.`
                  : selfPosting("facebook", channels) ? `Tới giờ hẹn, GoAn tự đăng lên trang ${facebook?.page_name ?? "Facebook"}.`
                  : <>Facebook {facebook?.error ? "mất kết nối" : "chưa nối"} nên GoAn chưa tự đăng được. <Link to="?tab=channels" target="_blank">Nối ở phần Kênh</Link>, không thì tới giờ bạn đăng tay.</>}
              </p>
            </div>
            <div className="mk-p-side">
              <h3>Bài sẽ hiện như sau</h3>
              <div className="mk-p-look">
                <p>{text || "Chưa có lời bài."}</p>
                {f.photo ? <img src={photoUrl(f.photo)} alt="Ảnh của bài" /> : null}
              </div>
              {left.length ? <p className="mk-p-note">{left.includes("{ma}") ? "Bài có ô mã voucher mà chưa nhập mã." : `GoAn không có ô ${left[0]}. Chọn ô có sẵn dưới khung lời bài.`}</p> : null}
              <div className="actions">
                <Button disabled={busy} onClick={() => setMaking(true)}>Làm ảnh</Button>
                <label className="btn file">{f.photo ? "Đổi ảnh khác" : "Tải ảnh lên"}<input type="file" accept="image/jpeg,image/png" disabled={busy} onChange={(e) => { const file = e.target.files?.[0]; e.target.value = ""; if (file) void send(async () => set({ photo: await sendPhoto(await lighter(file)) })); }} /></label>
                {f.photo ? <Button disabled={busy} onClick={() => set({ photo: null })}>Bỏ ảnh</Button> : null}
              </div>
              <p className="hint">Ảnh JPG hoặc PNG. Ảnh quá 4 MB được thu nhỏ trước khi gửi.</p>
            </div>
          </div>
          <div className="mk-p-end">
            <ErrorText>{error}</ErrorText>
            <footer>
              <Button onClick={() => void close()}>Quay lại</Button>
              <button className="btn" type="button" disabled={busy} onClick={(e) => save(e.currentTarget.form!, false)}>{post && post.state !== "draft" ? "Chuyển về nháp" : "Lưu nháp"}</button>
              <button className="btn btn-primary" type="button" disabled={busy} onClick={(e) => save(e.currentTarget.form!, true)}>Hẹn giờ</button>
            </footer>
          </div>
        </form>
      </Modal>
      {making ? <ImageMaker headline={templates.find((t) => t.title === f.title)?.headline ?? (f.title || "Bạn và xe cùng về nhà")} code={f.promo_code} tall={f.channel === "tiktok"} onClose={() => setMaking(false)} onUse={async (image) => { set({ photo: await sendPhoto(image) }); setMaking(false); }} /> : null}
    </>
  );
}
