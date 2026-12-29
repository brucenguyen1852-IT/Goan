import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, request } from "@/api/client";
import { Modal, useAsk } from "@/components/Ask";
import { message } from "@/lib";
import { Badge, Button, Card, Empty, ErrorText, Table } from "@goan/ui";

interface Draft {
  name: string;
  address: string;
  lat: number;
  lng: number;
  dishes: string | null;
  sponsored: boolean;
  active: boolean;
  position: number;
  google_photo: number;
}
interface Venue extends Draft {
  id: string;
  photo_url: string | null;
  google: boolean;
}
interface Found { name: string; address: string; lat: number; lng: number }
interface GooglePhoto { url: string; credit: string }

const PHOTO_EDGE = 960;
const BLANK: Draft = { name: "", address: "", lat: 0, lng: 0, dishes: null, sponsored: false, active: true, position: 1, google_photo: 1 };
const draftOf = ({ name, address, lat, lng, dishes, sponsored, active, position, google_photo }: Venue): Draft => ({ name, address, lat, lng, dishes, sponsored, active, position, google_photo });

async function shrink(file: File): Promise<Blob> {
  const image = await createImageBitmap(file).catch(() => { throw new Error("Không đọc được ảnh này. Chọn ảnh JPG, PNG hoặc WEBP"); });
  const scale = Math.min(1, PHOTO_EDGE / Math.max(image.width, image.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(image.width * scale);
  canvas.height = Math.round(image.height * scale);
  const pen = canvas.getContext("2d")!;
  pen.fillStyle = "#fff";
  pen.fillRect(0, 0, canvas.width, canvas.height);
  pen.drawImage(image, 0, 0, canvas.width, canvas.height);
  image.close();
  return new Promise((done, fail) => canvas.toBlob((b) => (b ? done(b) : fail(new Error("Không nén được ảnh này"))), "image/jpeg", 0.85));
}

export function VenueBannersPage() {
  const ask = useAsk();
  const [items, setItems] = useState<Venue[] | null>(null);
  const [limit, setLimit] = useState(20);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState<{ id: string | null; draft: Draft; google: boolean } | null>(null);
  const [preview, setPreview] = useState<{ name: string; photo: GooglePhoto } | null>(null);

  const load = useCallback(async () => {
    const r = await api.get<{ limit: number; items: Venue[] }>("/ops/venue-banners");
    setItems(r.items);
    setLimit(r.limit);
  }, []);
  useEffect(() => { load().catch((e) => setError(message(e))); }, [load]);

  async function run(work: () => Promise<unknown>): Promise<string | null> {
    setBusy(true);
    setError(null);
    try {
      await work();
      await load();
      return null;
    } catch (e) {
      return message(e);
    } finally {
      setBusy(false);
    }
  }
  const act = async (work: () => Promise<unknown>) => setError(await run(work));

  const upload = (v: Venue, file: File) => act(async () => {
    const form = new FormData();
    form.append("file", await shrink(file), "anh.jpg");
    await request(`/ops/venue-banners/${v.id}/photo`, { method: "POST", body: form });
  });
  async function remove(v: Venue) {
    if ((await ask({ title: `Xoá banner "${v.name}"?`, body: "Quán biến khỏi app khách ngay. Muốn dùng lại thì phải nhập từ đầu; chỉ tạm nghỉ thì bấm Ẩn.", confirm: "Xoá", danger: true })) !== null) await act(() => api.delete(`/ops/venue-banners/${v.id}`));
  }
  async function dropPhoto(v: Venue) {
    if ((await ask({ title: `Bỏ ảnh của "${v.name}"?`, body: "Ảnh bạn đã tải lên bị xoá hẳn.", confirm: "Bỏ ảnh", danger: true })) !== null) await act(() => api.delete(`/ops/venue-banners/${v.id}/photo`));
  }

  const full = !!items && items.length >= limit;
  return (
    <div className="page" style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <ErrorText>{error}</ErrorText>
      <Card title={items ? `${items.length}/${limit} banner quán` : "Banner quán"} action={<Button kind="primary" disabled={!items || full} onClick={() => setEditing({ id: null, google: false, draft: { ...BLANK, position: Math.min(99, Math.max(0, ...(items ?? []).map((v) => v.position)) + 1) } })}>Thêm quán</Button>}>
        <p className="hint">Hiện ở trang chủ app khách, mục Quán nhậu hot tháng này. Khách bấm vào là đặt tài xế đón tại quán. Giới thiệu quán và món ăn, đừng quảng cáo rượu bia.{full ? ` Đã đủ ${limit} banner, xoá bớt một quán rồi thêm lại.` : ""}</p>
        {!items ? (error ? null : <Empty>Đang tải…</Empty>) : !items.length ? <Empty>Chưa có quán nào. App khách đang ẩn mục này.</Empty> : (
          <Table head={["Thứ tự", "Ảnh", "Quán", "Trạng thái", ""]}>
            {items.map((v) => (
              <tr key={v.id}>
                <td>{v.position}</td>
                <td>
                  {v.photo_url ? <img src={v.photo_url} alt={`Ảnh ${v.name}`} width={120} height={80} style={{ objectFit: "cover", borderRadius: 6, display: "block" }} />
                    : v.google ? <Button disabled={busy} onClick={() => void act(async () => setPreview({ name: v.name, photo: await api.get<GooglePhoto>(`/ops/venue-banners/${v.id}/photo`) }))}>Xem ảnh Google</Button>
                    : <span className="muted">Chưa có ảnh</span>}
                </td>
                <td><strong>{v.name}</strong><div className="small muted">{v.address}</div>{v.dishes ? <div className="small">{v.dishes}</div> : null}
                  <a className="small" href={`https://www.google.com/maps?q=${v.lat},${v.lng}`} target="_blank" rel="noreferrer">Kiểm tra vị trí</a></td>
                <td><Badge kind={v.active ? "ok" : "muted"}>{v.active ? "Đang hiện" : "Đang ẩn"}</Badge>{v.sponsored ? <Badge kind="warn">Quảng cáo</Badge> : null}</td>
                <td><div className="actions">
                  <label className="btn file">Đổi ảnh<input type="file" accept="image/jpeg,image/png,image/webp" disabled={busy} onChange={(e) => { const f = e.target.files?.[0]; if (f) void upload(v, f); e.target.value = ""; }} /></label>
                  {v.photo_url ? <Button disabled={busy} onClick={() => void dropPhoto(v)}>Bỏ ảnh</Button> : null}
                  <Button disabled={busy} onClick={() => { setError(null); setEditing({ id: v.id, google: v.google, draft: draftOf(v) }); }}>Sửa</Button>
                  <Button disabled={busy} onClick={() => void act(() => api.put(`/ops/venue-banners/${v.id}`, { ...draftOf(v), active: !v.active }))}>{v.active ? "Ẩn" : "Hiện"}</Button>
                  <Button kind="danger" disabled={busy} onClick={() => void remove(v)}>Xoá</Button>
                </div></td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
      {editing ? <VenueForm start={editing.draft} google={editing.google} isNew={!editing.id} busy={busy} onClose={() => setEditing(null)}
        onSave={async (draft) => {
          const failed = await run(() => (editing.id ? api.put(`/ops/venue-banners/${editing.id}`, draft) : api.post("/ops/venue-banners", draft)));
          if (!failed) setEditing(null);
          return failed;
        }} /> : null}
      {preview ? (
        <Modal title={preview.name} onClose={() => setPreview(null)}>
          <img src={preview.photo.url} alt={`Ảnh ${preview.name}`} style={{ width: "100%", borderRadius: 8 }} />
          <p className="hint">Ảnh: {preview.photo.credit}, Google Maps. Muốn ảnh khác thì bấm Đổi ảnh, hoặc bấm Sửa rồi đổi số ảnh Google.</p>
        </Modal>
      ) : null}
    </div>
  );
}

function VenueForm({ start, google, isNew, busy, onSave, onClose }: { start: Draft; google: boolean; isNew: boolean; busy: boolean; onSave: (d: Draft) => Promise<string | null>; onClose: () => void }) {
  const [d, setD] = useState(start);
  const [spot, setSpot] = useState(isNew ? "" : `${start.lat}, ${start.lng}`);
  const [q, setQ] = useState("");
  const [found, setFound] = useState<Found[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const set = (change: Partial<Draft>) => setD((old) => ({ ...old, ...change }));

  async function locate() {
    if (q.trim().length < 2) return;
    setError(null);
    try {
      setFound(await api.get<Found[]>(`/ops/venue-banners/locate?${new URLSearchParams({ q: q.trim() })}`));
    } catch (e) {
      setError(message(e));
    }
  }
  async function save(e: FormEvent) {
    e.preventDefault();
    const at = spot.match(/^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$/);
    if (!at) return setError("Toạ độ phải có dạng 16.0544, 108.2022");
    setError(await onSave({ ...d, dishes: d.dishes?.trim() || null, lat: Number(at[1]), lng: Number(at[2]) }));
  }

  return (
    <Modal title={isNew ? "Thêm quán" : `Sửa ${start.name}`} onClose={onClose} wide>
      <form style={{ display: "flex", flexDirection: "column", gap: 14 }} onSubmit={(e) => void save(e)}>
        <div className="form-row">
          <label style={{ flex: 1 }}>Tìm quán để điền sẵn địa chỉ và vị trí<input value={q} maxLength={120} placeholder="Tên quán hoặc số nhà, tên đường" onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); void locate(); } }} /></label>
          <Button onClick={() => void locate()}>Tìm</Button>
        </div>
        {found ? (found.length ? (
          <div className="actions">{found.slice(0, 5).map((f) => (
            <Button key={`${f.name}${f.lat}`} onClick={() => { set({ name: d.name || f.name.slice(0, 80), address: f.address || f.name }); setSpot(`${f.lat}, ${f.lng}`); setFound(null); }}>{[f.name, f.address].filter(Boolean).join(", ")}</Button>
          ))}</div>
        ) : <p className="hint">Không tìm thấy. Mở Google Maps, bấm chuột phải vào quán rồi chép dòng toạ độ dán xuống ô Toạ độ.</p>) : null}
        <label>Tên quán<input required minLength={2} maxLength={80} value={d.name} onChange={(e) => set({ name: e.target.value })} /></label>
        <label>Địa chỉ<input required minLength={3} maxLength={255} value={d.address} onChange={(e) => set({ address: e.target.value })} /></label>
        <label>Món nổi bật<input maxLength={120} placeholder="Ví dụ: Lẩu cá bớp, mực hấp" value={d.dishes ?? ""} onChange={(e) => set({ dishes: e.target.value })} /></label>
        <div className="form-row">
          <label style={{ flex: 1 }}>Toạ độ<input required value={spot} placeholder="16.0544, 108.2022" onChange={(e) => setSpot(e.target.value)} /></label>
          <label>Thứ tự<input required type="number" min={1} max={99} style={{ width: 90 }} value={d.position || ""} onChange={(e) => set({ position: Number(e.target.value) })} /></label>
          {google ? <label>Ảnh Google số<input required type="number" min={1} max={10} style={{ width: 110 }} value={d.google_photo || ""} onChange={(e) => set({ google_photo: Number(e.target.value) })} /></label> : null}
        </div>
        <label className="inline"><input type="checkbox" checked={d.sponsored} onChange={(e) => set({ sponsored: e.target.checked })} />Quán trả tiền để hiện ở đây (app ghi chữ Quảng cáo)</label>
        <label className="inline"><input type="checkbox" checked={d.active} onChange={(e) => set({ active: e.target.checked })} />Đang hiện trong app khách</label>
        <ErrorText>{error}</ErrorText>
        <div className="actions"><Button type="submit" kind="primary" disabled={busy}>{isNew ? "Thêm quán" : "Lưu"}</Button><Button onClick={onClose}>Bỏ</Button></div>
      </form>
    </Modal>
  );
}
