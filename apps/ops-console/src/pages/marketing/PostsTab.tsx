import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Badge, Button, Card, Empty, ErrorText } from "@goan/ui";
import { api } from "@/api/client";
import { Modal, useAsk } from "@/components/Ask";
import { Head } from "@/components/Head";
import { Icon } from "@/components/Icon";
import { utc, when } from "@/lib";
import { day, today, useData, useSend } from "../company";
import { ChannelBars } from "./ChannelBars";
import { ImageMaker } from "./ImageMaker";
import { PostActions } from "./PostActions";
import { PostForm } from "./PostForm";
import { addDays, moment, monday, photoUrl, PROFILES, reason, selfPosting, STATE, wall, WEEKDAYS, type ChannelInfo, type Post } from "./posts";
import { BASE, PAGES } from "./shared";

const count = (n: number) => n.toLocaleString("vi-VN");
const short = (date: string) => day(date).slice(0, 5);
const scene = (t: string) => { const h = Number(t.slice(11, 13)); return h >= 6 && h < 16 ? "day" : h >= 16 && h < 19 ? "dusk" : "night"; };

function headline(posts: Post[], thisWeek: boolean) {
  const next = posts.filter((p) => p.state === "scheduled" && p.publish_at && utc(p.publish_at) > new Date()).sort((a, b) => utc(a.publish_at!).getTime() - utc(b.publish_at!).getTime())[0];
  const n = posts.filter(moment).length;
  if (!n) return thisWeek ? "Tuần này chưa có bài nào" : "Tuần đó chưa có bài nào";
  const head = `${thisWeek ? "Tuần này" : "Tuần đó"} ${n} bài`;
  if (!next) return `${head}, không còn bài nào chờ đăng`;
  const t = wall(next.publish_at!);
  const date = t.slice(0, 10);
  return `${head}, bài kế tiếp lên lúc ${t.slice(11)} ${date === today() ? "hôm nay" : date === addDays(today(), 1) ? "ngày mai" : `ngày ${short(date)}`}`;
}

export function PostsTab() {
  const ask = useAsk();
  const [week, setWeek] = useState(() => monday());
  const days = WEEKDAYS.map((name, i) => ({ name, date: addDays(week, i) }));
  const { data: posts, error, reload } = useData<Post[]>(`${BASE}/posts?since=${week}&until=${addDays(week, 6)}`);
  const { data: channels, error: channelError } = useData<ChannelInfo[]>(`${BASE}/channels`);
  const { busy, error: failed, send } = useSend(reload);
  const [viewing, setViewing] = useState<string | null>(null);
  const [editing, setEditing] = useState<Post | "new" | null>(null);
  const [making, setMaking] = useState(false);
  useEffect(() => {
    const timer = setInterval(() => void reload(), 60_000);
    return () => clearInterval(timer);
  }, [reload]);

  const known = channels ?? [];
  const waiting = channels ? (posts ?? []).flatMap((post) => { const why = reason(post, known); return why ? [{ post, why }] : []; }) : [];
  const undated = (posts ?? []).filter((p) => !moment(p));
  const view = posts?.find((p) => p.id === viewing);
  const here = monday();
  const on = (date: string) => (posts ?? []).filter((p) => { const t = moment(p); return t && wall(t).startsWith(date); });
  const empty = posts && !undated.length && !days.some((d) => on(d.date).length);

  async function starter() {
    if ((await ask({ title: "Nạp lịch mẫu 4 tuần?", body: "GoAn tạo bản nháp cho đủ 12 bài trong 4 tuần, bắt đầu từ thứ hai tới, mỗi tuần 3 bài. Bài đã có và giờ đã có bài thì bỏ qua. Không ai ngoài công ty thấy bản nháp, và bản nháp không tự đăng. Bạn đọc, sửa rồi hẹn giờ từng bài.", confirm: "Nạp bản nháp" })) === null) return;
    await send(async () => {
      await api.post(`${BASE}/posts/starter`);
      setWeek(addDays(here, 7));
    });
  }
  function saved(post: Post) {
    setEditing(null);
    const t = moment(post);
    const to = t ? monday(wall(t).slice(0, 10)) : week;
    if (to === week) void reload();
    else setWeek(to);
  }

  return (
    <div className="mk-p">
      <Head note={posts ? headline(posts, week === here) : error ? "Chưa tải được lịch đăng" : "Đang tải lịch đăng…"}>
        <Button disabled={busy} onClick={() => void starter()}>Nạp lịch mẫu 4 tuần</Button>
        <Button onClick={() => setMaking(true)}>Làm ảnh, tờ rơi</Button>
        <Button kind="primary" onClick={() => setEditing("new")}><Icon name="plus" />Soạn bài</Button>
      </Head>
      <ErrorText>{failed || error || channelError}</ErrorText>
      {channels && !selfPosting("facebook", channels) ? <p className="mk-p-note">Facebook {channels.some((c) => c.key === "facebook" && c.error) ? "mất kết nối" : "chưa nối"} nên GoAn chưa tự đăng bài được. <Link to="?tab=channels">Nối Facebook ở phần Kênh</Link>, hoặc tới giờ thì đăng tay.</p> : null}

      {waiting.length ? (
        <Card title={`${waiting.length} bài đang chờ bạn`}>
          <ul className="mk-p-wait">
            {waiting.map(({ post, why }) => (
              <li key={post.id}>
                <div>
                  <button type="button" className="link" onClick={() => setViewing(post.id)}>{post.title}</button>
                  <p className="small muted">{PROFILES[post.channel]}{post.publish_at ? `, hẹn ${when(post.publish_at)}` : ""}</p>
                  <p>{why}</p>
                </div>
                <PostActions brief post={post} channels={known} onEdit={() => setEditing(post)} onChanged={reload} />
              </li>
            ))}
          </ul>
        </Card>
      ) : null}

      {posts ? (
        <Card title={`Tuần ${short(week)} tới ${short(addDays(week, 6))}`} action={
          <div className="mk-p-turn">
            <Button onClick={() => setWeek(addDays(week, -7))}>Tuần trước</Button>
            <Button disabled={week === here} onClick={() => setWeek(here)}>Tuần này</Button>
            <Button onClick={() => setWeek(addDays(week, 7))}>Tuần sau</Button>
          </div>
        }>
          <ol className="cal">
            {days.map((d) => (
              <li key={d.date} className={on(d.date).length ? undefined : "none"} aria-current={d.date === today() ? "date" : undefined}>
                <h3>{d.name}<b>{Number(d.date.slice(8))}</b></h3>
                <Posts list={on(d.date)} onOpen={setViewing} />
              </li>
            ))}
          </ol>
          {empty ? <Empty>Tuần này chưa có bài. Nạp lịch mẫu là có sẵn 12 bản nháp cho 4 tuần, bạn chỉ việc đọc lại và sửa.<Button disabled={busy} onClick={() => void starter()}>Nạp lịch mẫu 4 tuần</Button></Empty> : null}
          {undated.length ? <section className="mk-p-undated"><h3>Chưa chọn ngày</h3><Posts list={undated} onOpen={setViewing} /></section> : null}
        </Card>
      ) : null}
      <ChannelBars />

      {view ? <PostView post={view} channels={known} onClose={() => setViewing(null)} onEdit={() => { setViewing(null); setEditing(view); }} onChanged={reload} /> : null}
      {editing ? <PostForm post={editing === "new" ? null : editing} channels={known} onClose={() => setEditing(null)} onSaved={saved} /> : null}
      {making ? <ImageMaker headline="Bạn và xe cùng về nhà" code="" onClose={() => setMaking(false)} /> : null}
    </div>
  );
}

function Posts({ list, onOpen }: { list: Post[]; onOpen: (id: string) => void }) {
  if (!list.length) return null;
  return (
    <ul>
      {list.map((p) => {
        const t = moment(p);
        const seen = [p.views === null ? "" : `${count(p.views)} lượt xem`, p.likes === null ? "" : `${count(p.likes)} lượt thích`, p.visits ? `${count(p.visits)} lượt mở link` : "", p.downloads ? `${count(p.downloads)} lượt tải app` : ""].filter(Boolean);
        const sky = t ? scene(wall(t)) : "day";
        return (
          <li key={p.id}>
            <button type="button" className="post" data-state={p.state} onClick={() => onOpen(p.id)}>
              <img className={p.photo ? "" : `sky-${sky}`} src={p.photo ? photoUrl(p.photo) : `/scene/${sky}.webp`} alt="" loading="lazy" />
              <span>
                <b>{p.title}</b>
                <small>{t ? `${wall(t).slice(11)}, ` : ""}{PROFILES[p.channel]}</small>
                <Badge kind={STATE[p.state].kind}>{STATE[p.state].label}</Badge>
                {seen.length ? <small>{seen.join(", ")}</small> : null}
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

function PostView({ post, channels, onClose, onEdit, onChanged }: { post: Post; channels: ChannelInfo[]; onClose: () => void; onEdit: () => void; onChanged: () => unknown }) {
  const why = reason(post, channels);
  const done = post.state === "publishing" || (post.state === "posted" && !!post.external_id);
  return (
    <Modal title={post.title} wide onClose={onClose}>
      <div className="mk-p">
        <div><Badge kind={STATE[post.state].kind}>{STATE[post.state].label}</Badge></div>
        {why ? <p className="mk-p-note">{why}</p> : null}
        <div className={post.photo ? "mk-p-two" : undefined}>
          <p className="mk-p-text">{post.text}</p>
          {post.photo ? <img className="mk-p-photo" src={photoUrl(post.photo)} alt={`Ảnh của bài ${post.title}`} /> : null}
        </div>
        <dl className="meta">
          <div><dt>Kênh</dt><dd>{PROFILES[post.channel]}</dd></div>
          <div><dt>{post.posted_at ? "Đã đăng lúc" : "Giờ đăng"}</dt><dd>{moment(post) ? when(moment(post)) : "Chưa chọn"}</dd></div>
          {post.promo_code ? <div><dt>Mã voucher</dt><dd className="mono">{post.promo_code}</dd></div> : null}
          {post.views === null ? null : <div><dt>Lượt xem</dt><dd>{count(post.views)}</dd></div>}
          {post.likes === null ? null : <div><dt>Lượt thích</dt><dd>{count(post.likes)}</dd></div>}
          <div><dt>Lượt mở link</dt><dd>{count(post.visits)}</dd></div>
          <div><dt>Bấm tải app</dt><dd>{count(post.downloads)}</dd></div>
        </dl>
        <label>Link đếm của bài, bấm vào mở {PAGES[post.page] ?? post.page}<input readOnly value={post.link} onFocus={(e) => e.target.select()} /></label>
        {post.note ? <p className="mk-p-tip"><b>Ghi chú</b>{post.note}</p> : null}
        {post.state === "publishing" ? <p className="hint">GoAn đang gửi bài lên Facebook. Đợi khoảng một phút.</p> : null}
        {done ? (
          <footer>{post.external_url ? <a className="btn" href={post.external_url} target="_blank" rel="noreferrer">Mở bài đã đăng</a> : null}<Button kind="primary" onClick={onClose}>Xong</Button></footer>
        ) : <PostActions post={post} channels={channels} onEdit={onEdit} onChanged={onChanged} />}
      </div>
    </Modal>
  );
}
