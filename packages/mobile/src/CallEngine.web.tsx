import { createElement, forwardRef, useEffect, useImperativeHandle, useRef } from "react";
import { CALL_PAGE, type EngineCommand, type EngineEvent } from "./callPage";

export const callSupported = (): boolean => typeof window !== "undefined" && !!window.RTCPeerConnection && !!navigator.mediaDevices;
export interface EngineHandle { send: (c: EngineCommand) => void }

export const CallEngine = forwardRef<EngineHandle, { onEvent: (e: EngineEvent) => void; show?: boolean }>(function CallEngine({ onEvent, show }, ref) {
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
  return createElement("iframe", { ref: frame, srcDoc: CALL_PAGE, allow: "microphone; camera; autoplay", title: "GoAn", style: { position: "absolute", border: 0, pointerEvents: "none", ...(show ? { inset: 0, width: "100%", height: "100%", zIndex: 49 } : { width: 1, height: 1, opacity: 0 }) } });
});
