import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Button, ErrorText } from "@goan/ui";
import { api } from "@/api/client";
import { message } from "@/lib";

export const DEPARTMENT: Record<string, string> = {
  management: "Điều hành",
  accounting: "Kế toán",
  people: "Nhân sự",
  legal: "Pháp chế, hành chính",
  sales: "Kinh doanh",
  marketing: "Marketing",
  call_center: "Tổng đài",
  tech: "Kỹ thuật",
};

export const today = () => new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Ho_Chi_Minh" });
export const day = (iso: string | null) => (iso ? iso.split("-").reverse().join("/") : "");
export const daysLeft = (iso: string) => Math.round((Date.parse(iso) - Date.parse(today())) / 86_400_000);
export const digits = (s: string) => s.replace(/\D/g, "");
export const orNull = (s: string) => s.trim() || null;

export function useData<T>(path: string) {
  const [state, setState] = useState<{ path: string; data: T } | null>(null);
  const [error, setError] = useState("");
  const turn = useRef(0);
  const reload = useCallback(async () => {
    const mine = ++turn.current;
    try {
      const data = await api.get<T>(path);
      if (mine !== turn.current) return;
      setState({ path, data });
      setError("");
    } catch (e) {
      if (mine === turn.current) setError(message(e, "Không tải được"));
    }
  }, [path]);
  useEffect(() => void reload(), [reload]);
  return { data: state?.path === path ? state.data : null, error, setError, reload };
}

export function useOnceKey(content: unknown) {
  const text = JSON.stringify(content);
  return useMemo(() => text && Array.from(crypto.getRandomValues(new Uint32Array(4)), (n) => n.toString(16)).join("-"), [text]);
}

export function useSend(onDone: () => unknown) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function send(run: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try {
      await run();
      await onDone();
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  return { busy, error, send };
}

export function MonthPick({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <label className="inline">
      Tháng
      <input type="month" required min="2020-01" max={today().slice(0, 7)} value={value} onChange={(e) => { if (/^20\d\d-\d\d$/.test(e.target.value)) onChange(e.target.value); }} />
    </label>
  );
}

export function Money({ label, value, onChange, required, hint }: { label: string; value: string; onChange: (v: string) => void; required?: boolean; hint?: string }) {
  return (
    <label>
      {label}
      <input inputMode="numeric" autoComplete="off" required={required} value={value ? Number(value).toLocaleString("vi-VN") : ""} onChange={(e) => onChange(digits(e.target.value).slice(0, 11))} />
      {hint ? <span className="hint">{hint}</span> : null}
    </label>
  );
}

export function FormEnd({ busy, error, onClose, save = "Lưu", extra }: { busy: boolean; error: string; onClose: () => void; save?: string; extra?: ReactNode }) {
  return (
    <>
      <ErrorText>{error}</ErrorText>
      <footer>
        {extra}
        <Button onClick={onClose}>Quay lại</Button>
        <Button type="submit" kind="primary" disabled={busy}>{save}</Button>
      </footer>
    </>
  );
}

export function Pick({ label, value, options, onChange }: { label: string; value: string; options: Record<string, string>; onChange: (v: string) => void }) {
  return (
    <label>
      {label}
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        {Object.entries(options).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
      </select>
    </label>
  );
}
