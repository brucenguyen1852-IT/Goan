/** Chạy `callPage` trên trình duyệt, trong một iframe ẩn: cùng mã với bản điện thoại. */
import { createElement, forwardRef, useEffect, useImperativeHandle, useRef } from "react";
import { CALL_PAGE, type EngineCommand, type EngineEvent } from "./callPage";

export const callSupported = (): boolean => typeof window !== "undefined" && !!window.RTCPeerConnection && !!navigator.mediaDevices;
export interface EngineHandle { send: (c: EngineCommand) => void }

export const CallEngine = forwardRef<EngineHandle, { onEvent: (e: EngineEvent) => void }>(function CallEngine({ onEvent }, ref) {
  const frame = useRef<HTMLIFrameElement | null>(null);
  const cb = useRef(onEvent);
  cb.current = onEvent;
  useImperativeHandle(ref, () => ({ send: (c) => frame.current?.contentWindow?.postMessage({ goanCmd: c }, "*") }), []);
  useEffect(() => {
    const fn = (e: MessageEvent) => {
      const m = (e.data as { goanCall?: EngineEvent } | null)?.goanCall;
      if (m && e.source === frame.current?.contentWindow) cb.current(m);
    };
    window.addEventListener("message", fn);
    return () => window.removeEventListener("message", fn);
  }, []);
  return createElement("iframe", { ref: frame, srcDoc: CALL_PAGE, allow: "microphone; autoplay", title: "GoAn", style: { position: "absolute", width: 1, height: 1, opacity: 0, border: 0, pointerEvents: "none" } });
});
