import { useState, type FormEvent } from "react";
import { api } from "@/api/client";
import { Modal, useAsk } from "@/components/Ask";
import { Head } from "@/components/Head";
import { Icon } from "@/components/Icon";
import { FormEnd, Pick, useData, useSend } from "@/pages/company";
import { Badge, Button, Card, Empty, ErrorText, Table } from "@goan/ui";
import { lighter } from "./draw";
import { photoUrl, sendPhoto } from "./posts";
import { BASE } from "./shared";

const ART_URL = import.meta.glob<string>("../../../../../packages/mobile/assets/icons/3d/{car,party,clock,calendar,home,gift,ticket,steering,charger,shield}.png", { eager: true, query: "?url", import: "default" });
const artUrl = (name: string) => Object.entries(ART_URL).find(([path]) => path.endsWith(`/${name}.png`))?.[1];
const ART: Record<string, string> = { car: "Ô tô", party: "Pháo tiệc", clock: "Đồng hồ", calendar: "Lịch hẹn", home: "Ngôi nhà", gift: "Hộp quà", ticket: "Vé ưu đãi", steering: "Vô lăng", charger: "Trụ sạc", shield: "Khiên an toàn" };
const THEME: Record<string, string> = { sea: "Xanh biển", night: "Đêm", sunset: "Hoàng hôn", mint: "Xanh bạc hà" };
const LOOK: Record<string, { bg: string; road: string; lane: string; ink: string; chip: string; chipInk: string }> = {
  sea: { bg: "#1465A6", road: "#0E4F86", lane: "#FFFFFF", ink: "#FFFFFF", chip: "#FFFFFF", chipInk: "#125A94" },
  night: { bg: "#0F2C4A", road: "#1E4A73", lane: "#FCD34D", ink: "#FFFFFF", chip: "#FCD34D", chipInk: "#10243A" },
  sunset: { bg: "#FFE9D6", road: "#FFBE8C", lane: "#FFFFFF", ink: "#4A1E05", chip: "#4A1E05", chipInk: "#FFFFFF" },
  mint: { bg: "#CDEFDD", road: "#2F9A66", lane: "#FFFFFF", ink: "#0C3B26", chip: "#0C3B26", chipInk: "#FFFFFF" },
};
const SCREEN: Record<string, string> = { search: "Đặt tài xế", hourly: "Thuê theo giờ", errand: "Đưa xe đi việc", party: "Xem gói tiệc", promotions: "Xem ưu đãi", membership: "Xem gói hội viên", referral: "Giới thiệu bạn bè" };
const TARGET: Record<string, string> = { ...SCREEN, link: "Dán link riêng" };
const PHOTO_BYTES = 300 * 1024;
const ROAD = "M196 176C214 128 268 132 290 96S330 22 392 8";

interface Draft { title: string; line: string | null; theme: string; art: string; photo: string | null; show_button: boolean; button: string | null; screen: string; link: string | null; active: boolean; position: number }
interface Row extends Draft { id: string }
const BLANK: Draft = { title: "", line: null, theme: "sea", art: "car", photo: null, show_button: true, button: null, screen: "search", link: null, active: true, position: 1 };
const draftOf = ({ id: _, ...draft }: Row): Draft => draft;

function Look({ b, width = 358 }: { b: Draft; width?: number }) {
  const look = LOOK[b.theme]!;
  const scale = width / 358;
  const button = b.show_button ? <span style={{ borderRadius: 99, padding: "7px 14px", background: look.chip, color: look.chipInk, fontWeight: 600, fontSize: 13, lineHeight: "18px", whiteSpace: "nowrap" }}>{b.button?.trim() || (b.link === null ? SCREEN[b.screen] : "Chữ trên nút")}</span> : null;
  return (
    <svg role="img" aria-label={b.title || "Banner"} viewBox="0 0 358 150" style={{ display: "block", width, maxWidth: "100%", borderRadius: 20 * scale, background: look.bg, fontFamily: "inherit" }}>
      {b.photo ? <image href={photoUrl(b.photo)} width={358} height={150} preserveAspectRatio="xMidYMid slice" /> : <>
      <path d={ROAD} stroke={look.road} strokeWidth={58} fill="none" />
      <path d={ROAD} stroke={look.lane} strokeWidth={3} strokeDasharray="13 11" strokeLinecap="round" opacity={0.85} fill="none" />
      <image href={artUrl(b.art)} x={241} y={31} width={115} height={115} />
      </>}
      <foreignObject x={18} y={15} width={200} height={120}>
        <div style={{ height: 120, display: "flex", flexDirection: "column", justifyContent: "space-between", alignItems: "flex-start", color: look.ink }}>
          <div style={b.photo ? { visibility: "hidden" } : undefined}>
            <div style={{ fontWeight: 700, fontSize: 20, lineHeight: "25px", letterSpacing: "-.02em", display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical", overflow: "hidden" }}>{b.title || "Tiêu đề banner"}</div>
            {b.line ? <div style={{ marginTop: 4, fontSize: 13, lineHeight: "18px", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis", maxWidth: 200 }}>{b.line}</div> : null}
          </div>
          {button}
        </div>
      </foreignObject>
    </svg>
  );
}

export function BannersTab() {
  const ask = useAsk();
  const { data, error, reload } = useData<{ limit: number; items: Row[] }>(`${BASE}/banners`);
  const act = useSend(reload);
  const [editing, setEditing] = useState<{ id: string | null; draft: Draft } | null>(null);
  const items = data?.items ?? [];
  const full = !!data && items.length >= data.limit;
  const add = () => setEditing({ id: null, draft: { ...BLANK, position: Math.min(99, Math.max(0, ...items.map((b) => b.position)) + 1) } });

  async function remove(b: Row) {
    if ((await ask({ title: `Xoá banner "${b.title}"?`, body: "Banner biến khỏi app khách. Chỉ tạm nghỉ thì bấm Ẩn.", confirm: "Xoá", danger: true })) !== null) await act.send(() => api.delete(`${BASE}/banners/${b.id}`));
  }

  return (
    <>
      <Head note={!data ? undefined : full ? `Đã đủ ${data.limit} banner, xoá bớt một banner rồi thêm lại` : `${items.length} trên ${data.limit} banner, hiện ở trang chủ app khách`}>
        <Button kind="primary" disabled={!data || full} onClick={add}><Icon name="plus" />Thêm banner</Button>
      </Head>
      <ErrorText>{error || act.error}</ErrorText>
      <Card title="Banner trang chủ">
        {!data ? (error ? null : <Empty>Đang tải…</Empty>) : !items.length ? <Empty>Chưa có banner nào nên app khách đang ẩn mục này.<Button onClick={add}>Thêm banner đầu tiên</Button></Empty> : (
          <Table head={["Banner", "Nút mở", "Thứ tự", "Trạng thái", ""]}>
            {items.map((b) => (
              <tr key={b.id}>
                <td><Look b={b} width={260} /></td>
                <td style={{ overflowWrap: "anywhere", maxWidth: 260 }}>{!b.show_button ? "Không có nút" : b.link ?? SCREEN[b.screen]}</td>
                <td className="num">{b.position}</td>
                <td><Badge kind={b.active ? "ok" : "muted"}>{b.active ? "Đang hiện" : "Đang ẩn"}</Badge></td>
                <td><div className="actions">
                  <Button disabled={act.busy} onClick={() => setEditing({ id: b.id, draft: draftOf(b) })}>Sửa</Button>
                  <Button disabled={act.busy} onClick={() => void act.send(() => api.put(`${BASE}/banners/${b.id}`, { ...draftOf(b), active: !b.active }))}>{b.active ? "Ẩn" : "Hiện"}</Button>
                  <Button kind="danger" disabled={act.busy} onClick={() => void remove(b)}>Xoá</Button>
                </div></td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
      {editing ? <BannerForm id={editing.id} start={editing.draft} onClose={() => setEditing(null)} onSaved={async () => { setEditing(null); await reload(); }} /> : null}
    </>
  );
}

function BannerForm({ id, start, onSaved, onClose }: { id: string | null; start: Draft; onSaved: () => unknown; onClose: () => void }) {
  const [d, setD] = useState(start);
  const save = useSend(onSaved);
  const photo = useSend(() => undefined);
  const set = (change: Partial<Draft>) => setD((old) => ({ ...old, ...change }));
  const pickFile = (file: File) => photo.send(async () => set({ photo: await sendPhoto(await lighter(file, PHOTO_BYTES, 1200)) }));
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const body = { ...d, title: d.title.trim(), line: d.line?.trim() || null, button: d.button?.trim() || null, link: d.show_button ? d.link?.trim() || null : null };
    void save.send(() => (id ? api.put(`${BASE}/banners/${id}`, body) : api.post(`${BASE}/banners`, body)));
  };
  return (
    <Modal title={id ? "Sửa banner" : "Thêm banner"} onClose={onClose} wide>
      <form onSubmit={submit}>
        <Look b={d} />
        <div className="form-2">
          <label>Tiêu đề<input required minLength={3} maxLength={40} value={d.title} onChange={(e) => set({ title: e.target.value })} />{d.photo ? <span className="hint">Không hiện trên ảnh, chỉ để máy đọc cho người khiếm thị.</span> : null}</label>
          <label>Dòng phụ<input maxLength={60} value={d.line ?? ""} onChange={(e) => set({ line: e.target.value })} /></label>
          {d.photo ? null : <Pick label="Màu nền" value={d.theme} options={THEME} onChange={(theme) => set({ theme })} />}
          {d.photo ? null : <Pick label="Hình" value={d.art} options={ART} onChange={(art) => set({ art })} />}
          <label>Thứ tự<input required type="number" min={1} max={99} value={d.position || ""} onChange={(e) => set({ position: Number(e.target.value) })} /></label>
        </div>
        <label className="inline"><input type="checkbox" checked={d.show_button} onChange={(e) => set({ show_button: e.target.checked })} />Hiện nút trên banner</label>
        {d.show_button ? (
          <div className="form-2">
            <Pick label="Bấm nút thì mở" value={d.link === null ? d.screen : "link"} options={TARGET} onChange={(to) => set(to === "link" ? { link: "" } : { screen: to, link: null })} />
            <label>Chữ trên nút<input required={d.link !== null} maxLength={24} value={d.button ?? ""} placeholder={d.link === null ? SCREEN[d.screen] : "Ví dụ: Xem bài viết"} onChange={(e) => set({ button: e.target.value })} /></label>
            {d.link === null ? null : <label>Link của nút<input required type="url" pattern="https://.+" title="Link bắt đầu bằng https://" maxLength={500} value={d.link} placeholder="https://" onChange={(e) => set({ link: e.target.value })} /></label>}
            {d.photo ? <Pick label="Màu nút" value={d.theme} options={THEME} onChange={(theme) => set({ theme })} /> : null}
          </div>
        ) : <p className="hint">Banner chỉ treo, khách chạm vào không mở gì.</p>}
        <div className="actions">
          <label className="btn file">{d.photo ? "Đổi ảnh khác" : "Dùng ảnh tự thiết kế"}<input type="file" accept="image/jpeg,image/png" disabled={photo.busy} onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) void pickFile(f); }} /></label>
          {d.photo ? <Button disabled={photo.busy} onClick={() => set({ photo: null })}>Bỏ ảnh</Button> : null}
        </div>
        <p className="hint">Ảnh nên rộng 1080, cao 450 điểm và có sẵn chữ; nút nằm góc dưới trái nên chừa chỗ đó. Đừng quảng cáo rượu bia.</p>
        <ErrorText>{photo.error}</ErrorText>
        <label className="inline"><input type="checkbox" checked={d.active} onChange={(e) => set({ active: e.target.checked })} />Đang hiện trong app khách</label>
        <FormEnd busy={save.busy || photo.busy} error={save.error} onClose={onClose} save={id ? "Lưu" : "Thêm banner"} />
      </form>
    </Modal>
  );
}
