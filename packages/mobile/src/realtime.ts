import { useEffect, useRef } from "react";
import { AppState } from "react-native";
import { RealtimeClient, type RealtimeMessage } from "@goan/realtime-client";
import { wsUrl } from "./api";
import { useSession } from "./session";

const PING_MS = 25_000;
const DEAD_MS = 60_000;
const PONG_MS = 5_000;

let client: RealtimeClient | null = null;
const listeners = new Set<(m: RealtimeMessage) => void>();
let watching: ReturnType<typeof setInterval> | undefined;
let heard = 0;
let pinged = 0;
let resyncAt = 0;

function ping(): void {
  pinged = Date.now();
  client?.send({ type: "ping" });
}

function restart(): void {
  client?.close();
  client?.connect();
}

function watch(): void {
  const state = client?.getState();
  const now = Date.now();
  const unanswered = state === "connecting" || (state === "open" && pinged > heard && now - pinged >= PONG_MS);
  if (unanswered && now - heard >= DEAD_MS) restart();
  else if (state === "open" && now - pinged >= PING_MS) ping();
}

AppState.addEventListener("change", (s) => {
  if (s !== "active" || !client) return;
  const asked = Date.now();
  resyncAt = asked;
  if (client.getState() === "closed") client.connect();
  if (client.getState() !== "open") return;
  ping();
  setTimeout(() => { if (client?.getState() === "open" && heard < asked) restart(); }, PONG_MS);
});

useSession.subscribe(() => { if (client && !useSession.getState().accessToken) closeRealtime(); });

export function pollDue(last: number, slowMs: number): boolean {
  return client?.getState() !== "open" || last <= resyncAt || Date.now() - last >= slowMs;
}

export function ensureRealtime(): RealtimeClient {
  if (!client) {
    client = new RealtimeClient({
      url: wsUrl,
      minBackoffMs: 3_000,
      onStateChange: (s) => {
        heard = Date.now();
        if (s === "open") resyncAt = pinged = heard;
      },
      onEvent: (m) => {
        heard = Date.now();
        listeners.forEach((fn) => fn(m));
      },
    });
    client.connect();
    watching = setInterval(watch, PONG_MS);
  }
  return client;
}

export function closeRealtime(): void {
  clearInterval(watching);
  client?.close();
  client = null;
}

export function sendRealtime(message: RealtimeMessage): void {
  ensureRealtime().send(message);
}

export function useRealtime(handler: (m: RealtimeMessage) => void): void {
  const ref = useRef(handler);
  ref.current = handler;
  const signedIn = useSession((s) => !!s.accessToken);
  useEffect(() => {
    if (!signedIn) return;
    ensureRealtime();
    const fn = (m: RealtimeMessage) => ref.current(m);
    listeners.add(fn);
    return () => {
      listeners.delete(fn);
    };
  }, [signedIn]);
}
