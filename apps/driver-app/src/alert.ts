import { tr } from "@goan/mobile";
import { Platform, Vibration } from "react-native";

let ctx: AudioContext | null = null;
let timer: ReturnType<typeof setInterval> | null = null;

function chime() {
  if (typeof window === "undefined") return;
  try {
    const AC = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!AC) return;
    ctx = ctx ?? new AC();
    if (ctx.state === "suspended") ctx.resume().catch(() => undefined);
    const now = ctx.currentTime;
    [659.25, 880].forEach((freq, i) => {
      const o = ctx!.createOscillator();
      const g = ctx!.createGain();
      o.type = "sine";
      o.frequency.value = freq;
      const t = now + i * 0.18;
      g.gain.setValueAtTime(0.0001, t);
      g.gain.exponentialRampToValueAtTime(0.35, t + 0.02);
      g.gain.exponentialRampToValueAtTime(0.0001, t + 0.32);
      o.connect(g).connect(ctx!.destination);
      o.start(t);
      o.stop(t + 0.34);
    });
    navigator.vibrate?.([200, 100, 200]);
  } catch {
  }
}

export function primeOfferAlerts() {
  if (Platform.OS !== "web" || typeof window === "undefined") return;
  try {
    const AC = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (AC) {
      ctx = ctx ?? new AC();
      ctx.resume().catch(() => undefined);
    }
    if ("Notification" in window && Notification.permission === "default") Notification.requestPermission().catch(() => undefined);
  } catch {
  }
}

export function startOfferAlert(text: string) {
  if (Platform.OS !== "web") {
    Vibration.vibrate([0, 500, 300, 500, 1200], true);
    return;
  }
  stopOfferAlert();
  chime();
  timer = setInterval(chime, 1600);
  try {
    if (typeof document !== "undefined" && document.hidden && "Notification" in window && Notification.permission === "granted") {
      const n = new Notification(tr("GoAn — Chuyến mới"), { body: text, icon: "/icon-192.png", tag: "goan-offer", requireInteraction: true });
      n.onclick = () => {
        window.focus();
        n.close();
      };
    }
  } catch {
  }
}

export function stopOfferAlert() {
  if (Platform.OS !== "web") Vibration.cancel();
  if (timer) clearInterval(timer);
  timer = null;
}

if (Platform.OS === "web" && typeof window !== "undefined") {
  window.addEventListener("pointerdown", primeOfferAlerts, { once: true });
}
