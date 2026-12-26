/**
 * Trời đang thế nào ở chỗ người dùng: buổi (theo giờ mặt trời mọc, lặn thật của khu vực) và thời
 * tiết (máy chủ hỏi hộ, 15 phút một lần). Chưa có mạng thì vẽ theo giờ và coi như trời quang, nhưng
 * không ghi chữ "nắng" hay nhiệt độ: thà thiếu còn hơn nói sai.
 */
import { useEffect } from "react";
import { AppState } from "react-native";
import type { Api } from "./api";
import { tr } from "./i18n";
import { create } from "./store";
import type { WeatherNow } from "./types";

export type DayPart = "night" | "dawn" | "morning" | "noon" | "afternoon" | "dusk";
export type Condition = NonNullable<WeatherNow["condition"]>;

export interface Sky {
  part: DayPart;
  condition: Condition;
  /** Màu trời, phẳng. */
  bg: string;
  /** Chữ và biểu tượng đặt trên trời. */
  ink: string;
  /** Trời đậm: chữ thanh trạng thái phải trắng. */
  deep: boolean;
  /** Dãy nhà xa. */
  far: string;
  /** Thiếu sáng: nhà lên đèn, xe bật đèn pha. */
  lights: boolean;
}

const NAVY = "#273F36", WHITE = "#FFFFFF";
const CLEAR: Record<DayPart, [bg: string, far: string]> = {
  night: ["#24475A", "#35647A"],
  dawn: ["#FBDCC8", "#F0B79B"],
  morning: ["#CBE6F0", "#A5D0E0"],
  noon: ["#B5DFF0", "#8CC5D9"],
  afternoon: ["#FCE8B5", "#F0CB78"],
  dusk: ["#F7B79A", "#DE8B73"],
};
const DAY: Partial<Record<Condition, [string, string]>> = {
  cloudy: ["#C3CFDA", "#99AABB"],
  fog: ["#DADFE2", "#C1C9CE"],
  drizzle: ["#B0C0CE", "#8AA0B3"],
  rain: ["#9FB2C3", "#768DA3"],
  storm: ["#44566E", "#5A6E88"],
};
const NIGHT: Partial<Record<Condition, [string, string]>> = {
  cloudy: ["#2A4654", "#3C6071"],
  fog: ["#3C5270", "#4B6384"],
  drizzle: ["#233F4C", "#355867"],
  rain: ["#1D3742", "#2F505E"],
  storm: ["#182E38", "#284550"],
};

export function dayPart(now: Date, w: WeatherNow | null): DayPart {
  // Phút trong ngày theo giờ Việt Nam, để không lệch khi máy đặt múi giờ khác.
  const min = (ms: number) => Math.floor((ms / 60000 + 420) % 1440);
  const t = min(now.getTime());
  const rise = w?.sunrise ? min(w.sunrise * 1000) : 345;
  const set = w?.sunset ? min(w.sunset * 1000) : 1080;
  if (t < rise - 30 || t >= set + 30) return "night";
  if (t < rise + 40) return "dawn";
  if (t < 630) return "morning";
  if (t < 870) return "noon";
  if (t < set - 45) return "afternoon";
  return "dusk";
}

export function skyFor(part: DayPart, condition: Condition): Sky {
  const night = part === "night";
  const [bg, far] = (night ? NIGHT : DAY)[condition] ?? CLEAR[part];
  const deep = night || condition === "storm";
  return { part, condition, bg, far, deep, ink: deep ? WHITE : NAVY, lights: deep || part === "dusk" || condition === "fog" || condition === "rain" };
}

interface SkyStore { weather: WeatherNow | null; tick: number }
export const useWeather = create<SkyStore>(() => ({ weather: null, tick: 0 }));

let last = { at: 0, cell: "" };
/** Hỏi thời tiết quanh điểm này. Chỉ gửi toạ độ đã làm tròn (~11 km). */
export async function syncWeather(api: Api, at: { lat: number; lng: number }): Promise<void> {
  const cell = `lat=${at.lat.toFixed(1)}&lng=${at.lng.toFixed(1)}`;
  if (cell === last.cell && Date.now() - last.at < 10 * 60_000) return;
  last = { at: Date.now(), cell };
  try {
    useWeather.setState({ weather: await api.get<WeatherNow>(`/weather?${cell}`) });
  } catch {
    last.at = 0; // mất mạng: lần sau hỏi lại ngay
  }
}

export function useSky(): Sky {
  const { weather } = useWeather();
  useEffect(() => {
    // Mỗi phút xét lại một lần: đang mở app mà mặt trời lặn thì cảnh cũng phải tối.
    const bump = () => useWeather.setState((s) => ({ tick: s.tick + 1 }));
    const t = setInterval(bump, 60_000);
    const sub = AppState.addEventListener("change", (s) => { if (s === "active") bump(); });
    return () => { clearInterval(t); sub.remove(); };
  }, []);
  return skyFor(dayPart(new Date(), weather), weather?.condition ?? "clear");
}

/** Giữ thời tiết luôn mới quanh vị trí này khi màn hình đang mở. */
export function useWeatherAt(api: Api, at: { lat: number; lng: number } | null | undefined): void {
  const tick = useWeather((s) => s.tick);
  const lat = at?.lat.toFixed(1), lng = at?.lng.toFixed(1);
  useEffect(() => { if (at) syncWeather(api, at); }, [lat, lng, Math.floor(tick / 5)]); // eslint-disable-line react-hooks/exhaustive-deps
}

/** "Có mưa, 24°". Chưa có số liệu thật thì trả null. */
export function weatherLine(w: WeatherNow | null, part: DayPart): string | null {
  if (!w?.condition || w.temp_c == null) return null;
  const text: Record<Condition, string> = {
    clear: part === "morning" || part === "noon" || part === "afternoon" ? tr("Trời nắng") : tr("Trời quang"),
    partly: tr("Ít mây"),
    cloudy: tr("Nhiều mây"),
    fog: tr("Có sương mù"),
    drizzle: tr("Mưa phùn"),
    rain: tr("Có mưa"),
    storm: tr("Mưa dông"),
  };
  return `${text[w.condition]}, ${w.temp_c}°`;
}
