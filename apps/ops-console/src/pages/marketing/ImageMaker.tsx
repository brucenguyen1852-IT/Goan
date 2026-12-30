import { useEffect, useRef, useState } from "react";
import { Button, ErrorText } from "@goan/ui";
import { Modal } from "@/components/Ask";
import { message } from "@/lib";
import { Pick, useData, useSend } from "../company";
import { draw, jpeg, LAYOUTS, loadArt, picture, SIZES, THINGS, type Art, type Layout, type Size, type Thing } from "./draw";
import { BASE } from "./shared";

interface Tracked { id: string; name: string; promo_code: string | null; closed_at: string | null; url: string; qr: string }
const labels = (sizes: Size[]) => Object.fromEntries(sizes.map((s) => [s, SIZES[s].label]));

export function ImageMaker({ headline, code, tall, onUse, onClose }: { headline: string; code: string; tall?: boolean; onUse?: (image: Blob) => Promise<void>; onClose: () => void }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [art, setArt] = useState<Art | null>(null);
  const [missing, setMissing] = useState("");
  const [qr, setQr] = useState<{ id: string; image: HTMLImageElement; host: string } | null>(null);
  const [f, setF] = useState({ size: (tall ? "story" : "square") as Size, layout: "night" as Layout, thing: "car" as Thing, headline: headline.slice(0, 80), line: "Tài xế tới tận nơi, lái chính xe của bạn.", code });
  const { busy, error, send } = useSend(() => undefined);
  const set = (change: Partial<typeof f>) => setF((old) => ({ ...old, ...change }));
  const { w, h } = SIZES[f.size];

  useEffect(() => { loadArt().then(setArt, (e: unknown) => setMissing(`Không tải được hình để ghép ảnh: ${message(e)}. Đóng rồi mở lại.`)); }, []);
  useEffect(() => {
    if (art && canvas.current) draw(canvas.current, art, { ...f, qr: qr?.image ?? null, host: qr?.host ?? "" });
  }, [art, f, qr]);

  const ready = art && f.headline.trim() && (f.size !== "a5" || qr);
  const image = () => jpeg(canvas.current!);
  async function download() {
    const url = URL.createObjectURL(await image());
    const a = document.createElement("a");
    a.href = url;
    a.download = `goan-${w}x${h}.jpg`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 60_000);
  }

  return (
    <Modal title={onUse ? "Làm ảnh cho bài" : "Làm ảnh, tờ rơi"} wide onClose={onClose}>
      <div className="mk-p">
        <div className="mk-p-two mk-p-maker">
          <div className="mk-p-fields">
            <Pick label="Khổ ảnh" value={f.size} options={labels(onUse ? ["square", "story"] : ["square", "story", "a5"])} onChange={(size) => set({ size: size as Size })} />
            {f.size === "a5" ? <LinkPick id={qr?.id ?? ""} onPick={(link, image) => { setQr({ id: link.id, image, host: new URL(link.url).host }); if (link.promo_code) set({ code: link.promo_code }); }} /> : null}
            <Pick label="Kiểu nền" value={f.layout} options={LAYOUTS} onChange={(layout) => set({ layout: layout as Layout })} />
            {f.layout === "paper" ? <Pick label="Hình minh hoạ" value={f.thing} options={THINGS} onChange={(thing) => set({ thing: thing as Thing })} /> : null}
            <label>Câu chính<textarea rows={2} maxLength={80} value={f.headline} onChange={(e) => set({ headline: e.target.value })} /><span className="hint">Chữ tự co cho vừa ảnh. Muốn ngắt dòng chỗ nào thì bấm Enter chỗ đó.</span></label>
            <label>Câu phụ<textarea rows={3} maxLength={140} value={f.line} onChange={(e) => set({ line: e.target.value })} /></label>
            <label>Mã voucher, nếu có<input autoComplete="off" maxLength={32} value={f.code} onChange={(e) => set({ code: e.target.value.toUpperCase() })} /></label>
            <p className="hint">Đừng gõ số tiền lên ảnh: đổi bảng giá là ảnh sai. Không dùng lời hay hình về uống rượu bia.</p>
          </div>
          <div className="mk-p-side">
            {art || missing ? null : <p className="hint">Đang tải hình…</p>}
            <canvas ref={canvas} hidden={!art} role="img" aria-label={`Ảnh ${SIZES[f.size].label}, ${LAYOUTS[f.layout]}, ghi: ${f.headline}. ${f.line}`} />
            {f.size === "a5" && !qr ? <p className="mk-p-note">Chọn link cho mã QR trước, rồi mới tải tờ rơi được.</p> : null}
            <p className="hint">{w} × {h} điểm ảnh{f.size === "a5" ? ", in khổ A5 (148 × 210 mm)" : ""}</p>
          </div>
        </div>
        <ErrorText>{missing || error}</ErrorText>
        <footer>
          <Button onClick={onClose}>Quay lại</Button>
          <Button kind={onUse ? "default" : "primary"} disabled={busy || !ready} onClick={() => void send(download)}>Tải về</Button>
          {onUse ? <Button kind="primary" disabled={busy || !ready} onClick={() => void send(async () => onUse(await image()))}>Dùng ảnh này</Button> : null}
        </footer>
      </div>
    </Modal>
  );
}

function LinkPick({ id, onPick }: { id: string; onPick: (link: Tracked, image: HTMLImageElement) => void }) {
  const { data, error } = useData<Tracked[]>(`${BASE}/links`);
  const [bad, setBad] = useState("");
  const links = data?.filter((l) => !l.closed_at) ?? [];
  async function pick(next: string) {
    setBad("");
    const link = links.find((l) => l.id === next);
    if (!link) return;
    try {
      onPick(link, await picture(link.qr));
    } catch {
      setBad("Không vẽ được mã QR của link này.");
    }
  }
  return (
    <label>
      Mã QR mở link nào
      <select required value={id} disabled={!links.length} onChange={(e) => void pick(e.target.value)}>
        <option value="" disabled>{data || error ? "Chọn một link" : "Đang tải…"}</option>
        {links.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
      </select>
      <span className="hint">{error || bad || (data && !links.length ? "Chưa có link nào. Tạo ở phần Link, QR và tin rồi quay lại đây." : "Mỗi chỗ phát tờ rơi nên có một link riêng để biết chỗ nào có người quét.")}</span>
    </label>
  );
}
