import { useEffect, useRef, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Button, ErrorText } from "@goan/ui";
import { useData } from "@/pages/company";

interface Company { name: string; tax_code: string; address: string; email: string; hotline: string; website: string }

const ONES = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"];
function group(n: number, full: boolean): string {
  const [h, t, u] = [Math.floor(n / 100), Math.floor(n / 10) % 10, n % 10];
  const out: string[] = [];
  if (h || full) out.push(`${ONES[h]} trăm`);
  if (t > 1) out.push(`${ONES[t]} mươi`);
  else if (t === 1) out.push("mười");
  else if (u && (h || full)) out.push("lẻ");
  if (u) out.push(t && u === 5 ? "lăm" : t > 1 && u === 1 ? "mốt" : t > 1 && u === 4 ? "tư" : ONES[u] ?? "");
  return out.join(" ");
}
export function inWords(value: string | number): string {
  let n = Math.round(Math.abs(Number(value)));
  if (!n) return "Không đồng";
  const parts: string[] = [];
  const names = ["", " nghìn", " triệu", " tỷ"];
  for (let i = 0; n > 0; i++) {
    const last = i === names.length - 1;
    const rest = last ? 0 : Math.floor(n / 1000);
    const part = last ? n : n % 1000;
    if (part) parts.unshift(`${part > 999 ? part.toLocaleString("vi-VN") : group(part, rest > 0)}${names[i]}`);
    n = rest;
  }
  const text = `${parts.join(" ")} đồng`;
  return Number(value) < 0 ? `Âm ${text}` : text.charAt(0).toUpperCase() + text.slice(1);
}

export const longDay = (iso: string) => { const [y, m, d] = iso.split("-"); return `Ngày ${d} tháng ${m} năm ${y}`; };

export function Signs({ roles }: { roles: string[] }) {
  return <div className="signs">{roles.map((r) => <div key={r}><b>{r}</b><i>(Ký, ghi rõ họ tên)</i></div>)}</div>;
}

export function PrintBox({ name, wide, onClose, children }: { name: string; wide?: boolean; onClose: () => void; children: ReactNode }) {
  const { data: c, error } = useData<Company>("/ops/company/profile");
  const box = useRef<HTMLDivElement>(null);
  const close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    const before = document.title;
    const from = document.activeElement as HTMLElement | null;
    const root = document.getElementById("root");
    document.title = name;
    if (root) root.inert = true;
    box.current?.focus();
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") close.current(); };
    window.addEventListener("keydown", key);
    return () => {
      document.title = before;
      if (root) root.inert = false;
      window.removeEventListener("keydown", key);
      from?.focus();
    };
  }, [name]);
  return createPortal(
    <div className="print-layer" role="dialog" aria-modal="true" aria-label={name} tabIndex={-1} ref={box}>
      <div className="print-bar">
        <span>Trong hộp thoại in, chọn Lưu thành PDF để giữ bản mềm.</span>
        <Button onClick={onClose}>Đóng</Button>
        <Button kind="primary" disabled={!c} onClick={() => window.print()}>In hoặc lưu PDF</Button>
      </div>
      <ErrorText>{error}</ErrorText>
      {c ? (
        <article className={wide ? "sheet wide-sheet" : "sheet"}>
          <header>
            <img src="/logo.svg" alt="GoAn" />
            <div>
              <b>{c.name}</b>
              {c.tax_code ? <span>Mã số thuế: {c.tax_code}</span> : null}
              {c.address ? <span>{c.address}</span> : null}
              <span>{[c.hotline, c.email, c.website.replace(/^https?:\/\//, "")].filter(Boolean).join(", ")}</span>
            </div>
          </header>
          {children}
        </article>
      ) : null}
    </div>,
    document.body,
  );
}
