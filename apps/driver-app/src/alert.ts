import { tr } from "@goan/mobile";
/**
 * Báo chuyến mới cho tài xế: chuông lặp + rung + thông báo hệ thống khi app đang ẩn.
 * Native: rung qua expo-haptics (đã có ở RealtimeBridge); web: Web Audio + Vibration + Notification API.
 */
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
    // Hai nốt đi lên (Mi – La), ngắn, dễ nhận ra giữa tiếng ồn quán nhậu.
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
    /* trình duyệt chặn âm thanh khi chưa chạm vào trang: bỏ qua */
  }
}

/** Gọi khi tài xế bật nhận chuyến (có thao tác chạm) để trình duyệt cho phép âm thanh và thông báo. */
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
    /* không hỗ trợ */
  }
}

export function startOfferAlert(text: string) {
  if (Platform.OS !== "web") {
    // Điện thoại: rung lặp đến khi tài xế nhận/bỏ qua (iOS chỉ rung một nhịp mỗi lần gọi).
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
    /* bỏ qua */
  }
}

export function stopOfferAlert() {
  if (Platform.OS !== "web") Vibration.cancel();
  if (timer) clearInterval(timer);
  timer = null;
}

// Mở lại app khi đang online (không bấm "Bật nhận chuyến"): lần chạm đầu tiên cũng mở khoá âm thanh.
if (Platform.OS === "web" && typeof window !== "undefined") {
  window.addEventListener("pointerdown", primeOfferAlerts, { once: true });
}
