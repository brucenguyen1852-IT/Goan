import { createContext, useCallback, useContext, useEffect, useId, useLayoutEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Button } from "@goan/ui";

interface Question {
  title: string;
  body?: ReactNode;
  confirm?: string;
  danger?: boolean;
  field?: { label: string; min?: number; value?: string; placeholder?: string; type?: string; from?: string; quick?: string[] };
}

type Answer = string | null;
const AskContext = createContext<(q: Question) => Promise<Answer>>(async () => null);

const opened: HTMLDialogElement[] = [];

export function Modal({ title, onClose, wide, plain, children }: { title: string; onClose: () => void; wide?: boolean; plain?: boolean; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  const id = useId();
  const [open, setOpen] = useState(false);
  const ask = useContext(AskContext);
  const typed = useRef(false);
  const leave = useCallback(async () => {
    if (!plain && typed.current && (await ask({ title: "Bỏ những gì vừa nhập?", confirm: "Bỏ", danger: true })) === null) return;
    if (ref.current?.isConnected) onClose();
  }, [ask, onClose, plain]);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (!el.open) el.showModal();
    opened.push(el);
    setOpen(true);
    return () => {
      opened.splice(opened.indexOf(el), 1);
      el.close();
    };
  }, []);
  useEffect(() => {
    if (open && document.activeElement?.matches(".modal .x") && matchMedia("(pointer: fine)").matches) ref.current?.querySelector<HTMLElement>("form :is(input, select, textarea):not([type=radio], [type=checkbox], [type=file])")?.focus();
  }, [open]);
  useEffect(() => {
    function escape(e: KeyboardEvent) {
      if (e.key !== "Escape" || e.isComposing || e.defaultPrevented || opened[opened.length - 1] !== ref.current) return;
      e.preventDefault();
      void leave();
    }
    document.addEventListener("keydown", escape);
    return () => document.removeEventListener("keydown", escape);
  }, [leave]);
  return (
    <dialog ref={ref} className={wide ? "modal modal-wide" : "modal"} aria-labelledby={id} onCancel={(e) => { if (e.target !== ref.current) return; e.preventDefault(); void leave(); }} onInput={(e) => { if ((e.target as HTMLElement).closest("form")) typed.current = true; }} onMouseDown={(e) => { if (e.target === ref.current) void leave(); }}>
      <div className="modal-in">
        <header>
          <h2 id={id}>{title}</h2>
          <button type="button" className="x" aria-label="Đóng" onClick={() => void leave()}>×</button>
        </header>
        {open ? children : null}
      </div>
    </dialog>
  );
}

export function AskProvider({ children }: { children: ReactNode }) {
  const [q, setQ] = useState<Question | null>(null);
  const [text, setText] = useState("");
  const done = useRef<(a: Answer) => void>(() => undefined);

  const ask = useCallback((next: Question) => new Promise<Answer>((resolve) => {
    done.current(null);
    done.current = resolve;
    setText(next.field?.value ?? "");
    setQ(next);
  }), []);

  function finish(answer: Answer) {
    done.current(answer);
    done.current = () => undefined;
    setQ(null);
  }

  const field = q?.field;
  const ready = !field || (text.trim().length >= (field.min ?? 0) && text >= (field.from ?? ""));
  return (
    <AskContext.Provider value={ask}>
      {children}
      {q ? (
        <Modal plain title={q.title} onClose={() => finish(null)}>
          <form onSubmit={(e: FormEvent) => { e.preventDefault(); if (ready) finish(text.trim()); }}>
            {q.body ? <div className="modal-body">{q.body}</div> : null}
            {field ? (
              <label>
                {field.label}
                {field.type ? (
                  <input autoFocus type={field.type} min={field.from} value={text} placeholder={field.placeholder} onChange={(e) => setText(e.target.value)} />
                ) : (
                  <textarea autoFocus rows={3} value={text} placeholder={field.placeholder} onChange={(e) => setText(e.target.value)} />
                )}
              </label>
            ) : null}
            {field?.quick ? (
              <div className="chips">
                {field.quick.map((c) => <button key={c} type="button" onClick={() => setText((t) => (t.trim() ? `${t.trim()}. ${c}` : c))}>{c}</button>)}
              </div>
            ) : null}
            {field?.min && !ready ? <p className="hint">{field.type === "date" ? (field.from ? `Chọn một ngày từ ${field.from.split("-").reverse().join("/")} trở đi.` : "Chọn một ngày.") : `Cần ít nhất ${field.min} ký tự.`}</p> : null}
            <footer>
              <Button onClick={() => finish(null)}>Quay lại</Button>
              <Button type="submit" kind={q.danger ? "danger" : "primary"} disabled={!ready}>{q.confirm ?? "Đồng ý"}</Button>
            </footer>
          </form>
        </Modal>
      ) : null}
    </AskContext.Provider>
  );
}

export const useAsk = () => useContext(AskContext);
